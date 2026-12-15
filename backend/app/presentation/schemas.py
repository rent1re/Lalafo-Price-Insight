from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field
from app.application.dto import Condition, PriceLabel


class EstimateInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    category: str = Field(min_length=1, max_length=80)
    brand: str = Field(min_length=1, max_length=80)
    condition: Condition
    title: str = Field(default="", max_length=160)
    description: str = Field(default="", max_length=4000)


class ListingInput(EstimateInput):
    title: str = Field(min_length=1, max_length=160)
    price: int = Field(gt=0, le=10**12, strict=True)


class ListingOutput(ListingInput):
    id: UUID
    market_price: int
    label: PriceLabel

    @classmethod
    def from_view(cls, view):
        return cls(
            **vars(view.listing), market_price=view.market_price, label=view.label
        )
