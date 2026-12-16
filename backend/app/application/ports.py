from abc import ABC, abstractmethod
from datetime import datetime
from pathlib import Path
from uuid import UUID
from app.domain.entities import (
    EmailVerificationCode,
    Listing,
    NotificationPreferences,
    PushSubscription,
    User,
)
from app.domain.value_objects import ListingSource, PriceEstimate
from app.application.dto import NotificationType, SimilarListing, StoredPhoto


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
        self, category: str | None, q: str, limit: int, offset: int
    ) -> list[Listing]:
        """The feed: listings published by users, newest first.

        Market data (seeded lalafo and synthetic rows) only feeds the estimator and
        the similar listings; it never shows up here.
        """
    @abstractmethod
    def delete(self, id: UUID) -> bool: ...


class MarketDataRepository(ABC):
    """Listings that feed the estimator: seed data only, never listings published by users."""

    @abstractmethod
    def count(self, source: ListingSource) -> int: ...
    @abstractmethod
    def rows(self, source: ListingSource) -> list[dict]:
        """Rows with category, brand, model, storage_gb, condition, title, description, price."""


class SimilarListings(ABC):
    """Market listings to compare with, closest in price to the estimate first."""

    @abstractmethod
    def find(
        self, category: str, brand: str, condition: str, near: int, limit: int
    ) -> list[SimilarListing]: ...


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
    def update_avatar(self, user_id: UUID, avatar_url: str) -> User | None: ...
    @abstractmethod
    def mark_verified(self, user_id: UUID, verified_at: datetime) -> User | None: ...
    @abstractmethod
    def update_preferences(
        self, user_id: UUID, preferences: NotificationPreferences
    ) -> User | None: ...
    @abstractmethod
    def list_all(self) -> list[User]: ...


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


class AvatarStorage(ABC):
    """Stores user avatars in external storage (S3/R2) or local directory."""

    @abstractmethod
    def save(self, user_id: UUID, content: bytes) -> str:
        """Validate, resize/strip EXIF, store, and return public/relative avatar_url."""

    @abstractmethod
    def delete(self, avatar_url: str) -> None: ...

    def path(self, filename: str) -> Path | None:
        return None


class EmailSender(ABC):
    """Delivers verification emails (SMTP/Resend in prod, log in dev)."""

    @abstractmethod
    def send_verification_code(self, email: str, code: str) -> None: ...


class VerificationCodeRepository(ABC):
    """Stores hashed email verification codes."""

    @abstractmethod
    def add(self, code: EmailVerificationCode) -> EmailVerificationCode: ...

    @abstractmethod
    def latest_for_user(self, user_id: UUID) -> EmailVerificationCode | None: ...

    @abstractmethod
    def count_since(self, user_id: UUID, since: datetime) -> int: ...

    @abstractmethod
    def increment_attempts(self, code_id: UUID) -> int: ...

    @abstractmethod
    def delete_for_user(self, user_id: UUID) -> None: ...


class PushSubscriptionRepository(ABC):
    """Stores per-user Web Push subscriptions."""

    @abstractmethod
    def upsert(self, subscription: PushSubscription) -> PushSubscription: ...

    @abstractmethod
    def delete(self, user_id: UUID, endpoint: str) -> bool: ...

    @abstractmethod
    def delete_by_endpoint(self, endpoint: str) -> None: ...

    @abstractmethod
    def list_for_user(self, user_id: UUID) -> list[PushSubscription]: ...


class Notifier(ABC):
    """Sends Web Push notifications to subscribers."""

    @abstractmethod
    def send(
        self,
        subscription: PushSubscription,
        event: NotificationType,
        title: str,
        body: str,
        url: str = "/",
    ) -> None: ...


class InvalidAvatarType(Exception):
    pass


class AvatarTooLarge(Exception):
    pass


class InvalidVerificationCode(Exception):
    pass


class VerificationBlocked(Exception):
    pass


class TooManyCodeRequests(Exception):
    pass


class EmailNotVerified(Exception):
    pass
