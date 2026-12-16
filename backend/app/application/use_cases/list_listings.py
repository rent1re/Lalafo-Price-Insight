from app.application.dto import ListingView, PriceLabel
from app.application.ports import ListingRepository
from .estimate_price import EstimatePrice

BATCH = 100


class ListListings:
    def __init__(self, repo: ListingRepository, pricing: EstimatePrice):
        self.repo, self.pricing = repo, pricing

    def execute(
        self,
        category: str | None = None,
        q: str = "",
        limit: int = 30,
        offset: int = 0,
        label: PriceLabel | None = None,
    ) -> list[ListingView]:
        if label is None:
            return [
                self.pricing.view(item)
                for item in self.repo.list(category, q, limit, offset)
            ]
        # The label depends on the current estimate, so filter before paging.
        matches, start = [], 0
        while len(matches) < offset + limit:
            page = self.repo.list(category, q, BATCH, start)
            matches += [v for v in map(self.pricing.view, page) if v.label == label]
            if len(page) < BATCH:
                break
            start += BATCH
        return matches[offset : offset + limit]
