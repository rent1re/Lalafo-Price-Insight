from uuid import UUID
from app.application.ports import ListingRepository


class DeleteListing:
    def __init__(self, repo: ListingRepository):
        self.repo = repo

    def execute(self, id: UUID, user_id: UUID) -> bool:
        """Delete only the caller's own listing. Missing and foreign look the same."""
        listing = self.repo.get(id)
        if listing is None or not listing.is_owned_by(user_id):
            return False
        return self.repo.delete(id)
