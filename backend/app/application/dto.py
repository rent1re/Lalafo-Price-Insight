from dataclasses import dataclass
from uuid import UUID
from enum import StrEnum
from app.domain.entities import Listing, User
from app.domain.value_objects import Condition, ListingSource, PriceLabel, PriceEstimate


class DataSource(StrEnum):
    """What the estimator learned from: real collected listings or the synthetic demo set."""

    REAL = "real"
    DEMO = "demo"


class FeedSort(StrEnum):
    NEW = "new"  # newest first
    CHEAP = "cheap"  # lowest price first
    EXPENSIVE = "expensive"  # highest price first


@dataclass(frozen=True, kw_only=True)
class FeedFilter:
    """What narrows and orders the feed besides the search text and the category."""

    condition: Condition | None = None
    price_min: int | None = None
    price_max: int | None = None
    sort: FeedSort = FeedSort.NEW


@dataclass(frozen=True)
class StoredPhoto:
    id: UUID
    owner_id: UUID
    media_type: str
    content: bytes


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
    fair_min: int = 0  # prices from fair_min to fair_max in som count as «в рынке»
    fair_max: int = 0


@dataclass(frozen=True)
class SellerView:
    """What a listing shows about its seller: only what the seller filled in to be public."""

    id: UUID
    display_name: str
    city: str
    avatar_url: str = ""


@dataclass(frozen=True)
class ListingView:
    listing: Listing
    market_price: int | None  # None: too few similar listings to estimate («нет данных»)
    label: PriceLabel | None
    seller: SellerView | None = None  # None for market data and for a deleted account


@dataclass(frozen=True)
class SellerProfile:
    user: User
    listings_count: int



@dataclass(frozen=True)
class Features:
    """Switches from the environment that the UI needs to know about (GET /api/health)."""

    # Confirmation emails really go out (a provider is set), so the UI may ask for them.
    email_verification: bool = False
    # Publishing waits for a confirmed address (EMAIL_VERIFICATION_REQUIRED).
    email_verification_required: bool = False
    photo_search: bool = False


__all__ = [
    "Condition",
    "DataSource",
    "ListingSource",
    "SimilarListing",
    "PriceLabel",
    "PriceEstimate",
    "EstimatePriceDTO",
    "CreateListingDTO",
    "ListingView",
    "SellerView",
    "SellerProfile",
    "User",
    "Features",
    "EstimateView",
    "FeedFilter",
    "FeedSort",
]
