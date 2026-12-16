from dataclasses import replace
from uuid import UUID
from app.application.dto import ListingView, SellerProfile, SellerView
from app.application.ports import ListingRepository, PhotoStorage, UserRepository
from app.domain.entities import AVATAR_URL, User, clean_profile


class InvalidProfile(Exception):
    pass


def with_sellers(views: list[ListingView], users: UserRepository) -> list[ListingView]:
    """Attach the public seller card to listings that have an owner, one query per page."""
    ids = {v.listing.owner_id for v in views if v.listing.owner_id is not None}
    found = users.get_many(ids) if ids else {}
    return [
        replace(v, seller=SellerView(u.id, u.display_name, u.city, u.avatar_url))
        if (u := found.get(v.listing.owner_id))
        else v
        for v in views
    ]


class GetSellerProfile:
    """Public profile: no email, only what the seller chose to show."""

    def __init__(self, users: UserRepository, listings: ListingRepository):
        self.users, self.listings = users, listings

    def execute(self, id: UUID) -> SellerProfile | None:
        user = self.users.get(id)
        if user is None:
            return None
        return SellerProfile(user, self.listings.count_by_owner(id))


class UpdateProfile:
    def __init__(self, users: UserRepository, photos: PhotoStorage):
        self.users, self.photos = users, photos

    def _avatar(self, user: User, url: str) -> str:
        """An empty string removes the avatar; otherwise it must be the user's own uploaded photo."""
        if url == "":
            return url
        match = AVATAR_URL.match(url)
        try:
            photo = self.photos.get(UUID(url.rsplit("/", 1)[1].split(".")[0])) if match else None
        except ValueError:
            photo = None
        if photo is None or photo.owner_id != user.id:
            raise InvalidProfile("Фото для аватара не найдено: загрузите его ещё раз")
        return url

    def execute(
        self,
        user: User,
        display_name: str | None = None,
        city: str | None = None,
        about: str | None = None,
        avatar_url: str | None = None,
    ) -> User:
        """Change only the fields that were sent; the user always edits their own profile."""
        try:
            name, city, about = clean_profile(
                user.display_name if display_name is None else display_name,
                user.city if city is None else city,
                user.about if about is None else about,
            )
        except ValueError as exc:
            raise InvalidProfile(str(exc)) from None
        avatar = user.avatar_url if avatar_url is None else self._avatar(user, avatar_url)
        return self.users.update_profile(
            replace(user, display_name=name, city=city, about=about, avatar_url=avatar)
        )
