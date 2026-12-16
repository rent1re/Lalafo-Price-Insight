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


class SimilarOutput(BaseModel):
    title: str
    price: int
    source_url: str


class EstimateOutput(BaseModel):
    market_price: int
    range_min: int
    range_max: int
    sample_size: int
    confidence: str
    quick_sale_price: int
    data_source: DataSource
    similar: list[SimilarOutput]
    label: PriceLabel | None = None

    @classmethod
    def from_view(cls, view):
        return cls(
            **vars(view.estimate),
            quick_sale_price=view.estimate.quick_sale_price,
            data_source=view.data_source,
            similar=[SimilarOutput(**vars(s)) for s in view.similar],
            label=view.label,
        )


class ListingInput(EstimateInput):
    title: str = Field(min_length=1, max_length=160)
    price: int = Field(gt=0, le=10**12, strict=True)
    photo_url: str = Field(
        default="",
        max_length=512,
        pattern=r"^$|^/api/photos/[0-9a-f-]{36}\.(jpg|png|webp)$",
    )


class ListingOutput(ListingInput):
    id: UUID
    owner_id: UUID | None
    owner_avatar_url: str = ""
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


class ListingDetailOutput(ListingOutput):
    """GET /listings/{id}: the feed fields plus the estimate range, similar and is_owner."""

    range_min: int
    range_max: int
    sample_size: int
    confidence: str
    quick_sale_price: int
    data_source: DataSource
    similar: list[SimilarOutput]
    is_owner: bool

    @classmethod
    def from_detail(cls, detail):
        e = detail.estimate
        return cls(
            **vars(detail.view.listing),
            market_price=detail.view.market_price,
            label=detail.view.label,
            range_min=e.estimate.range_min,
            range_max=e.estimate.range_max,
            sample_size=e.estimate.sample_size,
            confidence=e.estimate.confidence,
            quick_sale_price=e.estimate.quick_sale_price,
            data_source=e.data_source,
            similar=[SimilarOutput(**vars(s)) for s in e.similar],
            is_owner=detail.is_owner,
        )


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)


class VerifyEmailInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")


class UserOutput(BaseModel):
    id: UUID
    email: str
    avatar_url: str = ""
    email_verified: bool = False

    @classmethod
    def from_user(cls, user):
        return cls(
            id=user.id,
            email=user.email,
            avatar_url=user.avatar_url,
            email_verified=user.email_verified,
        )


class TokenOutput(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOutput


class PhotoOutput(BaseModel):
    photo_url: str


class PushKeysInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    p256dh: str = Field(min_length=1, max_length=256)
    auth: str = Field(min_length=1, max_length=256)


class PushSubscribeInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    endpoint: str = Field(min_length=8, max_length=1024, pattern=r"^https?://")
    keys: PushKeysInput


class PushUnsubscribeInput(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    endpoint: str = Field(min_length=8, max_length=1024)


class NotificationPreferencesSchema(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    notify_below_market: bool = True
    notify_overpriced: bool = True
    notify_email_verified: bool = True
    saved_category: str = Field(default="", max_length=80)
