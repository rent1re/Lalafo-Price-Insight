from dataclasses import asdict
from uuid import UUID
from app.application.dto import CreateListingDTO, ListingView
from app.application.ports import EmailNotVerified, ListingRepository
from app.domain.entities import Listing
from .estimate_price import EstimatePrice


class CreateListing:
    def __init__(
        self,
        repo: ListingRepository,
        pricing: EstimatePrice,
        require_email_verification: bool = False,
    ):
        self.repo = repo
        self.pricing = pricing
        self.require_email_verification = require_email_verification

    def execute(
        self,
        data: CreateListingDTO,
        owner_id: UUID,
        email_verified: bool = True,
        owner_avatar_url: str = "",
    ) -> ListingView:
        if self.require_email_verification and not email_verified:
            raise EmailNotVerified("Подтвердите почту")
        listing = Listing(
            **asdict(data),
            owner_id=owner_id,
            owner_avatar_url=owner_avatar_url,
        )
        view = self.pricing.view(listing)
        self.repo.add(listing)
        return view
