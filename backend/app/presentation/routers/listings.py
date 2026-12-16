from uuid import UUID
from fastapi import APIRouter, Query, HTTPException
from app.application.dto import CreateListingDTO, PriceLabel
from ..dependencies import Cases
from ..schemas import ListingInput, ListingOutput

router = APIRouter(prefix="/listings")


@router.post("", status_code=201)
def create(data: ListingInput, cases: Cases) -> ListingOutput:
    return ListingOutput.from_view(
        cases.create.execute(CreateListingDTO(**data.model_dump()))
    )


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


@router.delete("/{id}", status_code=204)
def delete(id: UUID, cases: Cases):
    if not cases.delete.execute(id):
        raise HTTPException(404, "Объявление не найдено")
