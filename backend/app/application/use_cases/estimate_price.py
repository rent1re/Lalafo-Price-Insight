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
    """Estimates from the first market that can price the item.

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
        for market in self.markets:
            try:
                estimate = market.estimator.estimate(
                    data.category,
                    data.brand,
                    data.condition.value,
                    data.title,
                    data.description,
                )
                return estimate, market
            except EstimateUnavailable:
                if market is self.markets[-1]:
                    raise
        raise AssertionError("unreachable")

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
        similar = ()
        if market.similar is not None:
            similar = tuple(
                market.similar.find(
                    data.category,
                    data.brand,
                    data.condition.value,
                    estimate.market_price,
                    SIMILAR_LIMIT,
                    title=data.title,
                )
            )
        return EstimateView(estimate, label, market.data_source, similar)

    def view(self, listing: Listing) -> ListingView:
        market = self.execute(listing).market_price
        return ListingView(listing, market, self.labeler.label(listing.price, market))
