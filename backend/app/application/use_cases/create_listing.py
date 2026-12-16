from dataclasses import asdict
from uuid import UUID
from app.application.dto import CreateListingDTO, ListingView
from app.application.ports import ListingRepository
from app.domain.entities import Listing
from .estimate_price import EstimatePrice


class CreateListing:
    def __init__(self, repo: ListingRepository, pricing: EstimatePrice):
        self.repo, self.pricing = repo, pricing

    def execute(self, data: CreateListingDTO, owner_id: UUID) -> ListingView:
        listing = Listing(**asdict(data), owner_id=owner_id)
        view = self.pricing.view(listing)
        self.repo.add(listing)
        return view
