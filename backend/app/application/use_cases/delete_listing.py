from uuid import UUID
from app.application.ports import ListingRepository, PhotoStorage, UserRepository
from .upload_photo import PHOTO_NAME

PAGE = 100


class DeleteListing:
    def __init__(
        self,
        repo: ListingRepository,
        photos: PhotoStorage | None = None,
        users: UserRepository | None = None,
    ):
        self.repo, self.photos, self.users = repo, photos, users

    def execute(self, id: UUID, user_id: UUID) -> bool:
        """Delete only the caller's own listing. Missing and foreign look the same."""
        listing = self.repo.get(id)
        if listing is None or not listing.is_owned_by(user_id):
            return False
        deleted = self.repo.delete(id)
        if deleted:
            self._drop_photo(listing.photo_url, user_id)
        return deleted

    def _drop_photo(self, url: str, user_id: UUID) -> None:
        """Free the photo with its listing, so it stops counting toward the per-user cap.

        Kept when it is not the owner's, is the owner's avatar or another listing uses it.
        """
        match = PHOTO_NAME.match(url.rsplit("/", 1)[-1]) if url else None
        if self.photos is None or match is None:
            return
        photo_id = UUID(match.group(1))
        photo = self.photos.get(photo_id)
        if photo is None or photo.owner_id != user_id:
            return
        owner = self.users.get(user_id) if self.users else None
        if owner is not None and owner.avatar_url == url:
            return
        offset = 0
        while batch := self.repo.list(None, "", PAGE, offset, owner_id=user_id):
            if any(other.photo_url == url for other in batch):
                return
            offset += PAGE
        self.photos.delete(photo_id)
