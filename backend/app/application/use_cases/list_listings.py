from app.application.dto import ListingView
from app.application.ports import ListingRepository
from .estimate_price import EstimatePrice


class ListListings:
    def __init__(self, repo: ListingRepository, pricing: EstimatePrice):
        self.repo, self.pricing = repo, pricing

    def execute(
        self, category: str | None = None, q: str = "", limit: int = 30, offset: int = 0
    ) -> list[ListingView]:
        return [
            self.pricing.view(item)
            for item in self.repo.list(category, q, limit, offset)
        ]
