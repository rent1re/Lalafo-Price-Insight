from dataclasses import dataclass
from statistics import median, quantiles
import threading
from app.application.dto import (
    DataSource,
    EstimatePriceDTO,
    EstimateView,
    ListingView,
    PriceEstimate,
    SimilarListing,
)
from app.application.ports import (
    CategoryRepository,
    EstimateUnavailable,
    LiveMarketTracker,
    PriceEstimator,
    SimilarListings,
)
from app.domain.services import PriceLabeler
from app.domain.entities import Listing

CONDITION_FACTOR = {
    "new": 1.25,
    "like_new": 1.12,
    "used": 1.00,
    "broken": 0.30,
}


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
        tracker: LiveMarketTracker | None = None,
        on_live_rows=None,
    ):
        self.markets = (Market(estimator, data_source, similar), *fallbacks)
        self.categories, self.labeler = categories, labeler
        self.tracker = tracker
        self.on_live_rows = on_live_rows
        self._lock = threading.Lock()

    def replace_markets(self, markets: tuple[Market, ...]) -> None:
        with self._lock:
            self.markets = markets

    @property
    def data_source(self) -> DataSource:
        """The preferred data: what the service reports in /api/health."""
        with self._lock:
            return self.markets[0].data_source

    def _price(self, data: EstimatePriceDTO | Listing) -> tuple[PriceEstimate, Market]:
        if data.category not in self.categories.list():
            raise UnknownCategory(data.category)
        with self._lock:
            markets = self.markets
        for market in markets:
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
                if market is markets[-1]:
                    raise
        raise AssertionError("unreachable")

    def execute(self, data: EstimatePriceDTO | Listing) -> PriceEstimate:
        return self._price(data)[0]

    def quote(self, data: EstimatePriceDTO) -> EstimateView:
        """Estimate for the form; with optional real-time tracking across Bishkek sites."""
        estimate, market = self._price(data)
        data_source = market.data_source
        live_similar: list[SimilarListing] = []
        if self.tracker is not None and (data.title or data.brand):
            live_rows = self.tracker.search(data.category, data.brand, data.title, SIMILAR_LIMIT * 2)
            if live_rows:
                if self.on_live_rows is not None:
                    self.on_live_rows(live_rows)
                target_factor = CONDITION_FACTOR.get(data.condition.value, 1.0)
                scaled = []
                for r in live_rows:
                    src_factor = CONDITION_FACTOR.get(r["condition"], 1.25)
                    scaled.append(max(1, int(round((r["price"] * target_factor / src_factor) / 10) * 10)))
                    live_similar.append(SimilarListing(r["title"], int(r["price"]), r["source_url"]))
                if len(scaled) >= 2:
                    low, _, high = quantiles(scaled, n=4, method="inclusive")
                    n = len(scaled)
                    estimate = PriceEstimate(
                        int(median(scaled)),
                        int(round(low / 10) * 10),
                        int(round(high / 10) * 10),
                        n,
                        "high" if n >= 50 else "medium" if n >= 10 else "low",
                    )
                    data_source = DataSource.REAL
        label = (
            None
            if data.price is None
            else self.labeler.label(data.price, estimate.market_price)
        )
        db_similar: list[SimilarListing] = []
        if market.similar is not None:
            db_similar = list(
                market.similar.find(
                    data.category,
                    data.brand,
                    data.condition.value,
                    estimate.market_price,
                    SIMILAR_LIMIT,
                    title=data.title,
                )
            )
        merged: list[SimilarListing] = []
        seen_urls: set[str] = set()
        for item in (*live_similar, *db_similar):
            if item.source_url and item.source_url in seen_urls:
                continue
            if item.source_url:
                seen_urls.add(item.source_url)
            merged.append(item)
            if len(merged) >= SIMILAR_LIMIT:
                break
        return EstimateView(estimate, label, data_source, tuple(merged))

    def view(self, listing: Listing) -> ListingView:
        market = self.execute(listing).market_price
        return ListingView(listing, market, self.labeler.label(listing.price, market))
