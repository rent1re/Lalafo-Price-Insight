from app.application.dto import (
    DataSource,
    EstimatePriceDTO,
    EstimateView,
    ListingView,
    PriceEstimate,
)
from app.application.ports import CategoryRepository, PriceEstimator, SimilarListings
from app.domain.services import PriceLabeler
from app.domain.entities import Listing


SIMILAR_LIMIT = 5


class UnknownCategory(Exception):
    pass


class EstimatePrice:
    def __init__(
        self,
        estimator: PriceEstimator,
        categories: CategoryRepository,
        labeler: PriceLabeler,
        data_source: DataSource = DataSource.DEMO,
        similar: SimilarListings | None = None,
    ):
        self.estimator, self.categories, self.labeler = estimator, categories, labeler
        self.data_source, self.similar = data_source, similar

    def execute(self, data: EstimatePriceDTO | Listing) -> PriceEstimate:
        if data.category not in self.categories.list():
            raise UnknownCategory(data.category)
        return self.estimator.estimate(
            data.category,
            data.brand,
            data.condition.value,
            data.title,
            data.description,
        )

    def quote(self, data: EstimatePriceDTO) -> EstimateView:
        """Estimate for the form; with the seller's price, also the domain label."""
        estimate = self.execute(data)
        label = (
            None
            if data.price is None
            else self.labeler.label(data.price, estimate.market_price)
        )
        similar = ()
        if self.similar is not None:
            similar = tuple(
                self.similar.find(
                    data.category,
                    data.brand,
                    data.condition.value,
                    estimate.market_price,
                    SIMILAR_LIMIT,
                )
            )
        return EstimateView(estimate, label, self.data_source, similar)

    def view(self, listing: Listing) -> ListingView:
        market = self.execute(listing).market_price
        return ListingView(listing, market, self.labeler.label(listing.price, market))
