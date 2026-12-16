from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field
from app.application.dto import Condition, DataSource, ListingSource, PriceLabel


class EstimateInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    category: str = Field(min_length=1, max_length=80)
    brand: str = Field(min_length=1, max_length=80)
    condition: Condition
    title: str = Field(default="", max_length=160)
    description: str = Field(default="", max_length=4000)
    price: int | None = Field(default=None, gt=0, le=10**12, strict=True)


class EstimateOutput(BaseModel):
    market_price: int
    range_min: int
    range_max: int
    sample_size: int
    confidence: str
    data_source: DataSource
    label: PriceLabel | None = None

    @classmethod
    def from_view(cls, view):
        return cls(**vars(view.estimate), data_source=view.data_source, label=view.label)


class ListingInput(EstimateInput):
    title: str = Field(min_length=1, max_length=160)
    price: int = Field(gt=0, le=10**12, strict=True)


class ListingOutput(ListingInput):
    id: UUID
    owner_id: UUID | None
    model: str
    storage_gb: str
    source: ListingSource
    source_url: str
    market_price: int
    label: PriceLabel

    @classmethod
    def from_view(cls, view):
        return cls(
            **vars(view.listing), market_price=view.market_price, label=view.label
        )


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)


class UserOutput(BaseModel):
    id: UUID
    email: str

    @classmethod
    def from_user(cls, user):
        return cls(id=user.id, email=user.email)


class TokenOutput(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOutput
