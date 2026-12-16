from datetime import datetime, timezone
import re
from dataclasses import dataclass, field
from uuid import UUID, uuid4
from .value_objects import Condition, ListingSource

EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MIN_PASSWORD_LENGTH = 8


def normalize_email(email: str) -> str:
    """Return the canonical form of an email, or raise ValueError if it is not one."""
    email = email.strip().lower()
    if len(email) > 254 or not EMAIL.match(email):
        raise ValueError("Invalid email")
    return email


@dataclass(frozen=True)
class NotificationPreferences:
    notify_below_market: bool = True
    notify_overpriced: bool = True
    notify_email_verified: bool = True
    saved_category: str = ""


@dataclass(frozen=True)
class PushSubscription:
    user_id: UUID
    endpoint: str
    p256dh: str
    auth: str
    id: UUID = field(default_factory=uuid4)


@dataclass(frozen=True)
class EmailVerificationCode:
    user_id: UUID
    code_hash: str
    expires_at: datetime
    created_at: datetime
    attempts: int = 0
    id: UUID = field(default_factory=uuid4)


@dataclass(frozen=True)
class User:
    email: str
    password_hash: str
    id: UUID = field(default_factory=uuid4)
    avatar_url: str = ""
    email_verified_at: datetime | None = None
    created_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    preferences: NotificationPreferences = field(default_factory=NotificationPreferences)

    def __post_init__(self):
        if normalize_email(self.email) != self.email or not self.password_hash:
            raise ValueError("Invalid user")

    @property
    def email_verified(self) -> bool:
        return self.email_verified_at is not None


@dataclass(frozen=True)
class Listing:
    category: str
    brand: str
    condition: Condition
    title: str
    price: int
    description: str = ""
    id: UUID = field(default_factory=uuid4)
    # None for listings that did not come from a user (seed data): nobody can delete them via the API.
    owner_id: UUID | None = None
    model: str = ""
    storage_gb: str = ""
    source: ListingSource = ListingSource.USER
    source_url: str = ""
    photo_url: str = ""
    owner_avatar_url: str = ""

    def __post_init__(self):
        if self.source == ListingSource.USER and self.owner_id is None:
            raise ValueError("A user listing needs an owner")
        if self.source != ListingSource.USER and self.owner_id is not None:
            raise ValueError("Market data has no owner")
        if self.price <= 0 or not all(
            s.strip() for s in (self.title, self.category, self.brand)
        ):
            raise ValueError("Invalid listing")

    def is_owned_by(self, user_id: UUID) -> bool:
        return self.owner_id is not None and self.owner_id == user_id
