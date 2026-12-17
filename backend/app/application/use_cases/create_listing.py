from dataclasses import asdict
from uuid import UUID
from app.application.dto import CreateListingDTO, ListingView
from app.application.ports import ListingRepository, UserRepository
from app.domain.entities import Listing
from .estimate_price import EstimatePrice
from .sellers import with_sellers
from .verify_email import require_verified


class CreateListing:
    def __init__(
        self,
        repo: ListingRepository,
        pricing: EstimatePrice,
        users: UserRepository,
        verification_required: bool = False,
    ):
        self.repo, self.pricing, self.users = repo, pricing, users
        self.verification_required = verification_required

    def execute(self, data: CreateListingDTO, owner_id: UUID) -> ListingView:
        require_verified(self.users, owner_id, self.verification_required)
        listing = Listing(**asdict(data), owner_id=owner_id)
        view = self.pricing.view(listing)
        self.repo.add(listing)
        # The same shape as in the feed, seller included.
        [view] = with_sellers([view], self.users)
        return view
