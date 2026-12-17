from uuid import UUID
from fastapi import APIRouter, Query, HTTPException
from app.application.dto import Condition, CreateListingDTO, FeedFilter, FeedSort, PriceLabel
from ..dependencies import Cases, CurrentUser, OptionalUser
from ..schemas import ListingDetailOutput, ListingInput, ListingOutput

router = APIRouter(prefix="/listings")


@router.post("", status_code=201)
def create(data: ListingInput, cases: Cases, user: CurrentUser) -> ListingOutput:
    # The owner always comes from the token, never from the request body.
    return ListingOutput.from_view(
        cases.create.execute(CreateListingDTO(**data.model_dump()), user.id)
    )


@router.get("")
def listings(
    cases: Cases,
    category: str | None = None,
    q: str = "",
    limit: int = Query(30, ge=1, le=100),
    offset: int = Query(0, ge=0),
    label: PriceLabel | None = None,
    owner_id: UUID | None = None,
    condition: Condition | None = None,
    price_min: int | None = Query(None, ge=0, le=10**12),
    price_max: int | None = Query(None, ge=0, le=10**12),
    sort: FeedSort = FeedSort.NEW,
) -> list[ListingOutput]:
    if price_min is not None and price_max is not None and price_min > price_max:
        raise HTTPException(422, "Цена «от» больше цены «до»")
    feed = FeedFilter(
        condition=condition, price_min=price_min, price_max=price_max, sort=sort
    )
    return [
        ListingOutput.from_view(v)
        for v in cases.listings.execute(
            category, q.strip(), limit, offset, label, owner_id, feed
        )
    ]


@router.get("/{id}")
def listing(id: UUID, cases: Cases, viewer: OptionalUser) -> ListingDetailOutput:
    """Any listing by id, also seeded ones; is_owner only for the author's valid token."""
    detail = cases.listing.execute(id, viewer.id if viewer else None)
    if detail is None:
        raise HTTPException(404, "Объявление не найдено")
    return ListingDetailOutput.from_detail(detail)


@router.delete("/{id}", status_code=204)
def delete(id: UUID, cases: Cases, user: CurrentUser):
    # 404 for both a missing and someone else's listing: ids of others are not confirmed.
    if not cases.delete.execute(id, user.id):
        raise HTTPException(404, "Объявление не найдено")
