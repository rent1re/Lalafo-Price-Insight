import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from uuid import UUID, uuid4
from .value_objects import Condition, ListingSource

EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MIN_PASSWORD_LENGTH = 8
# Public seller profile. The default name never comes from the email: it would show part of it.
DEFAULT_DISPLAY_NAME = "Продавец"
DISPLAY_NAME_LENGTH = (2, 50)
MAX_CITY_LENGTH = 50
MAX_ABOUT_LENGTH = 300
# An avatar is one of the user's own uploaded photos, by its public path.
AVATAR_URL = re.compile(r"^$|^/api/photos/[0-9a-f-]{36}\.(jpg|png|webp)$")


def normalize_email(email: str) -> str:
    """Return the canonical form of an email, or raise ValueError if it is not one."""
    email = email.strip().lower()
    if len(email) > 254 or not EMAIL.match(email):
        raise ValueError("Invalid email")
    return email


def mask_email(email: str) -> str:
    """i***@gmail.com: enough to tell addresses apart in logs, not enough to read one."""
    local, at, domain = email.partition("@")
    return (local[:1] or "*") + "***" + at + domain if at else "***"


def clean_profile(display_name: str, city: str, about: str) -> tuple[str, str, str]:
    """Trimmed profile fields, or ValueError naming the field that breaks the rules."""
    display_name, city, about = display_name.strip(), city.strip(), about.strip()
    low, high = DISPLAY_NAME_LENGTH
    if not low <= len(display_name) <= high:
        raise ValueError(f"Имя должно быть от {low} до {high} символов")
    if len(city) > MAX_CITY_LENGTH:
        raise ValueError(f"Город — не длиннее {MAX_CITY_LENGTH} символов")
    if len(about) > MAX_ABOUT_LENGTH:
        raise ValueError(f"«О себе» — не длиннее {MAX_ABOUT_LENGTH} символов")
    return display_name, city, about


def _now() -> datetime:
    return datetime.now(timezone.utc)


VIA_EMAIL = "email"
VIA_MIGRATION = "migration"


@dataclass(frozen=True)
class User:
    email: str
    password_hash: str
    id: UUID = field(default_factory=uuid4)
    display_name: str = DEFAULT_DISPLAY_NAME
    city: str = ""
    about: str = ""
    created_at: datetime = field(default_factory=_now)
    avatar_url: str = ""
    # None until the user opens the link from the confirmation email.
    email_verified_at: datetime | None = None
    # How it was confirmed: VIA_EMAIL (the link), VIA_MIGRATION (accounts older than
    # confirmation, marked by migration 0006) or "" while not confirmed.
    email_verified_via: str = ""

    @property
    def email_verified(self) -> bool:
        return self.email_verified_at is not None

    def __post_init__(self):
        if normalize_email(self.email) != self.email or not self.password_hash:
            raise ValueError("Invalid user")
        if clean_profile(self.display_name, self.city, self.about) != (
            self.display_name,
            self.city,
            self.about,
        ):
            raise ValueError("Invalid profile")
        if not AVATAR_URL.match(self.avatar_url):
            raise ValueError("Invalid avatar")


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
