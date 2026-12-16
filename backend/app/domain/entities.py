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
class User:
    email: str
    password_hash: str
    id: UUID = field(default_factory=uuid4)

    def __post_init__(self):
        if normalize_email(self.email) != self.email or not self.password_hash:
            raise ValueError("Invalid user")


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
