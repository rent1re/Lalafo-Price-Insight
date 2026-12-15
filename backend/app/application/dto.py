from dataclasses import dataclass
from app.domain.entities import Listing
from app.domain.value_objects import Condition, PriceLabel, PriceEstimate


@dataclass(frozen=True, kw_only=True)
class EstimatePriceDTO:
    category: str
    brand: str
    condition: Condition
    title: str = ""
    description: str = ""


@dataclass(frozen=True, kw_only=True)
class CreateListingDTO(EstimatePriceDTO):
    title: str
    price: int


@dataclass(frozen=True)
class ListingView:
    listing: Listing
    market_price: int
    label: PriceLabel


__all__ = [
    "Condition",
    "PriceLabel",
    "PriceEstimate",
    "EstimatePriceDTO",
    "CreateListingDTO",
    "ListingView",
]
