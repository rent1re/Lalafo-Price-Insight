from dataclasses import dataclass
from typing import Annotated
from fastapi import Request, Depends
from app.application.use_cases.create_listing import CreateListing
from app.application.use_cases.delete_listing import DeleteListing
from app.application.use_cases.list_listings import ListListings
from app.application.use_cases.estimate_price import EstimatePrice
from app.application.use_cases.get_categories import GetCategories


@dataclass(frozen=True)
class UseCases:
    create: CreateListing
    delete: DeleteListing
    listings: ListListings
    estimate: EstimatePrice
    categories: GetCategories


def get_cases(request: Request) -> UseCases:
    return request.app.state.cases


Cases = Annotated[UseCases, Depends(get_cases)]
