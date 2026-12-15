from uuid import UUID
from app.application.ports import ListingRepository


class DeleteListing:
    def __init__(self, repo: ListingRepository):
        self.repo = repo

    def execute(self, id: UUID) -> bool:
        return self.repo.delete(id)
