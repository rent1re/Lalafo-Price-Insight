from dataclasses import dataclass
from uuid import UUID
from app.application.dto import EstimatePriceDTO, EstimateView, ListingView
from app.application.ports import ListingRepository, UserRepository
from app.application.use_cases.estimate_price import EstimatePrice
from app.application.use_cases.sellers import with_sellers


@dataclass(frozen=True)
class ListingDetail:
    view: ListingView
    estimate: EstimateView
    is_owner: bool


class GetListing:
    """One listing for its own page: the same label as in the feed, plus the range and similar."""

    def __init__(
        self, repo: ListingRepository, pricing: EstimatePrice, users: UserRepository
    ):
        self.repo, self.pricing, self.users = repo, pricing, users

    def execute(self, id: UUID, viewer_id: UUID | None) -> ListingDetail | None:
        listing = self.repo.get(id)
        if listing is None:
            return None
        quote = self.pricing.quote(
            EstimatePriceDTO(
                category=listing.category,
                brand=listing.brand,
                condition=listing.condition,
                title=listing.title,
                description=listing.description,
                price=listing.price,
            )
        )
        view = ListingView(listing, quote.estimate.market_price, quote.label)
        [view] = with_sellers([view], self.users)
        is_owner = viewer_id is not None and listing.is_owned_by(viewer_id)
        return ListingDetail(view, quote, is_owner)
