from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID
from app.domain.entities import Listing, User
from app.domain.value_objects import ListingSource, PriceEstimate
from app.application.dto import FeedFilter, SimilarListing, StoredPhoto


class PriceEstimator(ABC):
    @abstractmethod
    def estimate(
        self,
        category: str,
        brand: str,
        condition: str,
        title: str = "",
        description: str = "",
    ) -> PriceEstimate: ...


class ListingRepository(ABC):
    @abstractmethod
    def add(self, listing: Listing) -> Listing: ...
    @abstractmethod
    def get(self, id: UUID) -> Listing | None: ...
    @abstractmethod
    def list(
        self,
        category: str | None,
        q: str,
        limit: int,
        offset: int,
        owner_id: UUID | None = None,
        feed: FeedFilter | None = None,
    ) -> list[Listing]:
        """The feed: listings published by users, newest first unless feed.sort says otherwise;
        owner_id narrows it to one seller, feed by condition and price (both bounds inclusive).
        Ties keep a stable order (newest, then id), so pages never repeat or skip a listing.

        Market data (seeded lalafo and synthetic rows) only feeds the estimator and
        the similar listings; it never shows up here.
        """
    @abstractmethod
    def count_by_owner(self, owner_id: UUID) -> int: ...
    @abstractmethod
    def delete(self, id: UUID) -> bool: ...
    @abstractmethod
    def with_photos(self, photo_urls: "list[str]") -> "list[Listing]":  # list: the method above
        """Published listings whose photo is one of these (photo search)."""


class MarketDataRepository(ABC):
    """Listings that feed the estimator: seed data only, never listings published by users."""

    @abstractmethod
    def count(self, source: ListingSource) -> int: ...
    @abstractmethod
    def rows(self, source: ListingSource) -> list[dict]:
        """Rows with category, brand, model, storage_gb, condition, title, description, price."""


class SimilarListings(ABC):
    """Market listings to compare with: the same model first, then closest in price."""

    @abstractmethod
    def find(
        self,
        category: str,
        brand: str,
        condition: str,
        near: int,
        limit: int,
        title: str = "",
        description: str = "",
        same_model_only: bool = False,
    ) -> list[SimilarListing]:
        """With same_model_only, only listings of the model named in title or description;
        none if it names no model these listings have."""


class CategoryRepository(ABC):
    @abstractmethod
    def list(self) -> list[str]: ...


class UserRepository(ABC):
    @abstractmethod
    def add(self, user: User) -> User:
        """Store a new user. Raise EmailTaken if the email already exists."""

    @abstractmethod
    def by_email(self, email: str) -> User | None: ...
    @abstractmethod
    def get(self, id: UUID) -> User | None: ...
    @abstractmethod
    def get_many(self, ids: set[UUID]) -> dict[UUID, User]:
        """Users by id in one query, for the sellers of a feed page. Unknown ids are left out."""
    @abstractmethod
    def mark_verified(self, id: UUID, at: datetime) -> User | None:
        """Confirmed by the email link: set email_verified_at once (an earlier date is kept)
        and record the way as VIA_EMAIL."""
        raise NotImplementedError

    @abstractmethod
    def verified_by_migration(self) -> "list[User]":
        """Accounts confirmed automatically by migration 0006, not by a link."""

    @abstractmethod
    def set_verification(self, id: UUID, at: datetime | None, via: str) -> None:
        """Overwrite the confirmation state (reset to None/"" or restore after a failure)."""


    @abstractmethod
    def update_profile(self, user: User) -> User:
        """Save display_name, city and about. Email, password and created_at do not change."""


class PasswordHasher(ABC):
    @abstractmethod
    def hash(self, password: str) -> str: ...
    @abstractmethod
    def verify(self, password: str, password_hash: str) -> bool: ...


class TokenService(ABC):
    @abstractmethod
    def issue(self, user_id: UUID) -> str: ...
    @abstractmethod
    def verify(self, token: str) -> UUID | None:
        """Return the user id of a valid, unexpired token, otherwise None."""


class LoginAttempts(ABC):
    """Counts failed logins per key (email) to slow down password guessing."""

    @abstractmethod
    def blocked(self, key: str) -> bool: ...
    @abstractmethod
    def failed(self, key: str) -> None: ...
    @abstractmethod
    def reset(self, key: str) -> None: ...


class EstimateUnavailable(Exception):
    pass


class EmailTaken(Exception):
    pass


class InvalidPhoto(Exception):
    pass


class PhotoStorage(ABC):
    """Keeps checked listing photos. In the database, so they survive restarts and deploys."""

    @abstractmethod
    def add(self, photo: StoredPhoto) -> None: ...
    @abstractmethod
    def get(self, id: UUID) -> StoredPhoto | None: ...
    @abstractmethod
    def count(self, owner_id: UUID) -> int: ...
    @abstractmethod
    def delete(self, id: UUID) -> None: ...


class EmbeddingFailed(Exception):
    """The image could not be read or the model failed. Never fatal for an upload."""


class ImageEmbedder(ABC):
    """Turns a photo into a fixed-size vector; similar photos get close vectors (photo search)."""

    @abstractmethod
    def embed(self, content: bytes) -> bytes: ...
    @abstractmethod
    def nearest(
        self, query: bytes, vectors: dict[UUID, bytes], top: int
    ) -> list[tuple[UUID, float]]:
        """The closest vectors to query, best first, with a similarity from 0 to 1."""


class PhotoVectorStore(ABC):
    """Vectors of stored photos, kept next to the photos."""

    @abstractmethod
    def set(self, photo_id: UUID, vector: bytes) -> None: ...
    @abstractmethod
    def all(self) -> dict[UUID, bytes]: ...
    @abstractmethod
    def without_vector(self, limit: int) -> list[UUID]:
        """Photos stored before photo search was on (for the backfill)."""


class EmailDeliveryFailed(Exception):
    """The provider did not accept the message. The text never contains the address."""


class EmailSender(ABC):
    """Sends one message. Implementations: an HTTP API provider, or the log for development."""

    @abstractmethod
    def send(self, to: str, subject: str, text: str, html: str) -> None: ...


@dataclass(frozen=True)
class VerificationRecord:
    token_hash: str
    user_id: UUID
    created_at: datetime
    expires_at: datetime
    used_at: datetime | None = None


class VerificationStore(ABC):
    """Email confirmation tokens, kept only as hashes. Rows also count sends for rate limits."""

    @abstractmethod
    def add(self, record: VerificationRecord) -> None: ...
    @abstractmethod
    def get(self, token_hash: str) -> VerificationRecord | None: ...
    @abstractmethod
    def use(self, token_hash: str, at: datetime) -> bool:
        """Mark the token used; False if it was used already (one use even under a race)."""
    @abstractmethod
    def sent_since(self, user_id: UUID, since: datetime) -> int: ...


class MailDomains(ABC):
    """Whether a mail domain can receive email at all (it has MX records)."""

    @abstractmethod
    def accepts_mail(self, domain: str) -> bool | None:
        """True or False; None when it could not be checked (treated as «do not send»)."""
