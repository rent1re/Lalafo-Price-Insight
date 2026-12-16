from uuid import UUID
from fastapi import APIRouter, BackgroundTasks, HTTPException, Query
from app.application.dto import CreateListingDTO, PriceLabel
from ..dependencies import Cases, CurrentUser, OptionalUser
from ..schemas import ListingDetailOutput, ListingInput, ListingOutput

router = APIRouter(prefix="/listings")


@router.post("", status_code=201)
def create(
    data: ListingInput,
    cases: Cases,
    user: CurrentUser,
    background: BackgroundTasks,
) -> ListingOutput:
    # The owner always comes from the token, never from the request body.
    view = cases.create.execute(
        CreateListingDTO(**data.model_dump()),
        user.id,
        email_verified=user.email_verified,
        owner_avatar_url=user.avatar_url,
    )
    if view.label == PriceLabel.BELOW_MARKET:
        background.add_task(
            cases.notifications.notify_below_market, view.listing, view.market_price
        )
    return ListingOutput.from_view(view)


@router.get("")
def listings(
    cases: Cases,
    category: str | None = None,
    q: str = "",
    limit: int = Query(30, ge=1, le=100),
    offset: int = Query(0, ge=0),
    label: PriceLabel | None = None,
) -> list[ListingOutput]:
    return [
        ListingOutput.from_view(v)
        for v in cases.listings.execute(category, q.strip(), limit, offset, label)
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
