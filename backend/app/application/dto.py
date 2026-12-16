from dataclasses import dataclass
from uuid import UUID
from enum import StrEnum
from app.domain.entities import (
    EmailVerificationCode,
    Listing,
    NotificationPreferences,
    PushSubscription,
    User,
)
from app.domain.value_objects import Condition, ListingSource, PriceLabel, PriceEstimate


class DataSource(StrEnum):
    """What the estimator learned from: real collected listings or the synthetic demo set."""

    REAL = "real"
    DEMO = "demo"


@dataclass(frozen=True)
class StoredPhoto:
    id: UUID
    owner_id: UUID
    media_type: str
    content: bytes


class NotificationType(StrEnum):
    BELOW_MARKET = "below_market"
    OVERPRICED = "overpriced"
    EMAIL_VERIFIED = "email_verified"


@dataclass(frozen=True, kw_only=True)
class EstimatePriceDTO:
    category: str
    brand: str
    condition: Condition
    title: str = ""
    description: str = ""
    price: int | None = None


@dataclass(frozen=True, kw_only=True)
class CreateListingDTO(EstimatePriceDTO):
    title: str
    price: int
    photo_url: str = ""


@dataclass(frozen=True)
class SimilarListing:
    title: str
    price: int
    source_url: str  # empty for synthetic demo rows


@dataclass(frozen=True)
class EstimateView:
    estimate: PriceEstimate
    label: PriceLabel | None
    data_source: DataSource
    similar: tuple[SimilarListing, ...] = ()


@dataclass(frozen=True)
class ListingView:
    listing: Listing
    market_price: int
    label: PriceLabel


__all__ = [
    "Condition",
    "DataSource",
    "EmailVerificationCode",
    "ListingSource",
    "NotificationPreferences",
    "NotificationType",
    "PushSubscription",
    "SimilarListing",
    "StoredPhoto",
    "PriceLabel",
    "PriceEstimate",
    "EstimatePriceDTO",
    "CreateListingDTO",
    "ListingView",
    "User",
    "EstimateView",
]
