from app.application.dto import EstimatePriceDTO, ListingView, PriceEstimate
from app.application.ports import CategoryRepository, PriceEstimator
from app.domain.services import PriceLabeler
from app.domain.entities import Listing


class UnknownCategory(Exception):
    pass


class EstimatePrice:
    def __init__(
        self,
        estimator: PriceEstimator,
        categories: CategoryRepository,
        labeler: PriceLabeler,
    ):
        self.estimator, self.categories, self.labeler = estimator, categories, labeler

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

    def view(self, listing: Listing) -> ListingView:
        market = self.execute(listing).market_price
        return ListingView(listing, market, self.labeler.label(listing.price, market))
