from datetime import datetime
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
    match: str
    quick_sale_price: int
    data_source: DataSource
    similar: list[SimilarOutput]
    label: PriceLabel | None = None
    fair_min: int  # prices from fair_min to fair_max (som, inclusive) are «в рынке»
    fair_max: int

    @classmethod
    def from_view(cls, view):
        return cls(
            **vars(view.estimate),
            quick_sale_price=view.estimate.quick_sale_price,
            data_source=view.data_source,
            similar=[SimilarOutput(**vars(s)) for s in view.similar],
            label=view.label,
            fair_min=view.fair_min,
            fair_max=view.fair_max,
        )


class ListingInput(EstimateInput):
    title: str = Field(min_length=1, max_length=160)
    price: int = Field(gt=0, le=10**12, strict=True)
    photo_url: str = Field(
        default="",
        max_length=512,
        pattern=r"^$|^/api/photos/[0-9a-f-]{36}\.(jpg|png|webp)$",
    )


class SellerBrief(BaseModel):
    """The seller on a listing: public name and city only."""

    id: UUID
    display_name: str
    city: str
    avatar_url: str


def _seller(view) -> SellerBrief | None:
    return SellerBrief(**vars(view.seller)) if view.seller else None


class ListingOutput(ListingInput):
    id: UUID
    owner_id: UUID | None
    seller: SellerBrief | None
    model: str
    storage_gb: str
    source: ListingSource
    source_url: str
    market_price: int | None  # None with label None: too few similar listings («нет данных»)
    label: PriceLabel | None

    @classmethod
    def from_view(cls, view):
        return cls(
            **vars(view.listing),
            seller=_seller(view),
            market_price=view.market_price,
            label=view.label,
        )


class ListingDetailOutput(ListingOutput):
    """GET /listings/{id}: the feed fields plus the estimate range, similar and is_owner."""

    # All None (similar empty) when there is too little data to estimate the listing.
    range_min: int | None
    range_max: int | None
    sample_size: int | None
    confidence: str | None
    match: str | None
    quick_sale_price: int | None
    data_source: DataSource | None
    similar: list[SimilarOutput]
    fair_min: int | None
    fair_max: int | None
    is_owner: bool

    @classmethod
    def from_detail(cls, detail):
        e = detail.estimate
        estimate = (
            dict(
                range_min=e.estimate.range_min,
                range_max=e.estimate.range_max,
                sample_size=e.estimate.sample_size,
                confidence=e.estimate.confidence,
                match=e.estimate.match,
                quick_sale_price=e.estimate.quick_sale_price,
                data_source=e.data_source,
                similar=[SimilarOutput(**vars(s)) for s in e.similar],
                fair_min=e.fair_min,
                fair_max=e.fair_max,
            )
            if e
            else dict.fromkeys(
                ("range_min", "range_max", "sample_size", "confidence", "match",
                 "quick_sale_price", "data_source", "fair_min", "fair_max")
            )
            | dict(similar=[])
        )
        return cls(
            **vars(detail.view.listing),
            seller=_seller(detail.view),
            market_price=detail.view.market_price,
            label=detail.view.label,
            **estimate,
            is_owner=detail.is_owner,
        )


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)


class RegisterInput(Credentials):
    # Optional for older clients: without it the public name is «Продавец», never the email.
    display_name: str | None = Field(default=None, min_length=2, max_length=50)


class UserOutput(BaseModel):
    """The signed-in user about themselves: the only response with the email."""

    id: UUID
    email: str
    display_name: str
    avatar_url: str
    email_verified: bool

    @classmethod
    def from_user(cls, user):
        return cls(
            id=user.id,
            email=user.email,
            display_name=user.display_name,
            avatar_url=user.avatar_url,
            email_verified=user.email_verified,
        )


class MyProfileOutput(UserOutput):
    city: str
    about: str
    created_at: datetime

    @classmethod
    def from_user(cls, user):
        return cls(
            id=user.id,
            email=user.email,
            display_name=user.display_name,
            avatar_url=user.avatar_url,
            email_verified=user.email_verified,
            city=user.city,
            about=user.about,
            created_at=user.created_at,
        )


class ProfileInput(BaseModel):
    """PATCH /users/me: fields that are left out stay as they are."""

    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    display_name: str | None = Field(default=None, min_length=2, max_length=50)
    city: str | None = Field(default=None, max_length=50)
    about: str | None = Field(default=None, max_length=300)
    # An empty string removes the avatar.
    avatar_url: str | None = Field(
        default=None,
        max_length=80,
        pattern=r"^$|^/api/photos/[0-9a-f-]{36}\.(jpg|png|webp)$",
    )


class SellerOutput(BaseModel):
    """GET /sellers/{id}: public, so no email and nothing the seller did not fill in."""

    id: UUID
    display_name: str
    avatar_url: str
    city: str
    about: str
    created_at: datetime
    listings_count: int

    @classmethod
    def from_profile(cls, profile):
        u = profile.user
        return cls(
            id=u.id,
            display_name=u.display_name,
            avatar_url=u.avatar_url,
            city=u.city,
            about=u.about,
            created_at=u.created_at,
            listings_count=profile.listings_count,
        )


class VerifyEmailInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    token: str = Field(min_length=1, max_length=200)


class TokenOutput(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOutput


class PhotoOutput(BaseModel):
    photo_url: str


class PhotoMatchOutput(ListingOutput):
    """A listing found by photo; similarity from 0 to 1, higher is closer."""

    similarity: float

    @classmethod
    def from_match(cls, view, similarity):
        return cls(**ListingOutput.from_view(view).model_dump(), similarity=similarity)
