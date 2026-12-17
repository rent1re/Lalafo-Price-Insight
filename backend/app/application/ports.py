from abc import ABC, abstractmethod
from uuid import UUID
from app.domain.entities import Listing, User
from app.domain.value_objects import ListingSource, PriceEstimate
from app.application.dto import SimilarListing, StoredPhoto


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

    def upsert_rows(self, rows: list[dict]) -> int:
        return 0


class LiveMarketTracker(ABC):
    """Tracks live device prices across external sites in real time."""

    @abstractmethod
    def search(
        self, category: str, brand: str, title: str, limit: int = 8
    ) -> list[dict]: ...

    @abstractmethod
    def sync_catalog(self, delay: float = 0.35, max_pages: int = 50) -> list[dict]: ...


class SimilarListings(ABC):
    """Market listings to compare with, closest in price to the estimate first."""

    @abstractmethod
    def find(
        self,
        category: str,
        brand: str,
        condition: str,
        near: int,
        limit: int,
        title: str = "",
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
