from uuid import UUID
from app.application.dto import FeedFilter, ListingView, PriceLabel
from app.application.ports import ListingRepository, UserRepository
from .estimate_price import EstimatePrice
from .sellers import with_sellers

BATCH = 100


class ListListings:
    def __init__(
        self, repo: ListingRepository, pricing: EstimatePrice, users: UserRepository
    ):
        self.repo, self.pricing, self.users = repo, pricing, users

    def execute(
        self,
        category: str | None = None,
        q: str = "",
        limit: int = 30,
        offset: int = 0,
        label: PriceLabel | None = None,
        owner_id: UUID | None = None,
        feed: FeedFilter | None = None,
    ) -> list[ListingView]:
        return with_sellers(
            self._page(category, q, limit, offset, label, owner_id, feed), self.users
        )

    def _page(self, category, q, limit, offset, label, owner_id, feed):
        if label is None:
            return [
                self.pricing.view(item)
                for item in self.repo.list(category, q, limit, offset, owner_id, feed)
            ]
        # The label depends on the current estimate, so filter before paging.
        matches, start = [], 0
        while len(matches) < offset + limit:
            page = self.repo.list(category, q, BATCH, start, owner_id, feed)
            matches += [v for v in map(self.pricing.view, page) if v.label == label]
            if len(page) < BATCH:
                break
            start += BATCH
        return matches[offset : offset + limit]
