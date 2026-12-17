from dataclasses import dataclass
from app.application.dto import (
    DataSource,
    EstimatePriceDTO,
    EstimateView,
    ListingView,
    PriceEstimate,
)
from app.application.ports import (
    CategoryRepository,
    EstimateUnavailable,
    PriceEstimator,
    SimilarListings,
)
from app.domain.services import PriceLabeler
from app.domain.entities import Listing


SIMILAR_LIMIT = 5


class UnknownCategory(Exception):
    pass


@dataclass(frozen=True)
class Market:
    """One set of market data: an estimator learned from it, and where it came from."""

    estimator: PriceEstimator
    data_source: DataSource = DataSource.DEMO
    similar: SimilarListings | None = None


class EstimatePrice:
    """Estimates from the first market that knows the exact model, else the first that can price it.

    With real listings for only some categories, the rest falls back to demo data
    instead of failing; every answer says which data it used.
    """

    def __init__(
        self,
        estimator: PriceEstimator,
        categories: CategoryRepository,
        labeler: PriceLabeler,
        data_source: DataSource = DataSource.DEMO,
        similar: SimilarListings | None = None,
        fallbacks: tuple[Market, ...] = (),
    ):
        self.markets = (Market(estimator, data_source, similar), *fallbacks)
        self.categories, self.labeler = categories, labeler

    @property
    def data_source(self) -> DataSource:
        """The preferred data: what the service reports in /api/health."""
        return self.markets[0].data_source

    def _price(self, data: EstimatePriceDTO | Listing) -> tuple[PriceEstimate, Market]:
        if data.category not in self.categories.list():
            raise UnknownCategory(data.category)
        # Markets go best data first (real, then demo). A market that knows the exact model wins;
        # a fallback to the whole brand or category is used only when no market knows the model,
        # so a small real sample never hides an exact demo match behind a category average.
        fallback = None
        for market in self.markets:
            try:
                estimate = market.estimator.estimate(
                    data.category,
                    data.brand,
                    data.condition.value,
                    data.title,
                    data.description,
                )
            except EstimateUnavailable:
                continue
            if estimate.match == "model":
                return estimate, market
            if fallback is None:
                fallback = estimate, market
        if fallback is None:
            raise EstimateUnavailable(data.category)
        return fallback

    def execute(self, data: EstimatePriceDTO | Listing) -> PriceEstimate:
        return self._price(data)[0]

    def quote(self, data: EstimatePriceDTO) -> EstimateView:
        """Estimate for the form; with the seller's price, also the domain label."""
        estimate, market = self._price(data)
        label = (
            None
            if data.price is None
            else self.labeler.label(data.price, estimate.market_price)
        )
        similar = self._similar(data, estimate, market)
        fair_min, fair_max = self.labeler.fair_bounds(estimate.market_price)
        return EstimateView(estimate, label, market.data_source, similar, fair_min, fair_max)

    def _similar(self, data, estimate, market) -> tuple:
        """Listings of the same model from the best data that has them (real Lalafo listings
        with links first), even when the price came from another market; otherwise the
        pricing market's listings closest to the estimate."""
        args = (
            data.category,
            data.brand,
            data.condition.value,
            estimate.market_price,
            SIMILAR_LIMIT,
        )
        texts = dict(title=data.title, description=data.description)
        for other in self.markets:
            if other.similar is None:
                continue
            same = other.similar.find(*args, **texts, same_model_only=True)
            if same:
                return tuple(same)
        if market.similar is None:
            return ()
        return tuple(market.similar.find(*args, **texts))

    def view(self, listing: Listing) -> ListingView:
        """A listing with its market price and label; without them when there is too little
        data to estimate it, so one such listing never breaks the feed."""
        try:
            market = self.execute(listing).market_price
        except EstimateUnavailable:
            return ListingView(listing, None, None)
        return ListingView(listing, market, self.labeler.label(listing.price, market))
