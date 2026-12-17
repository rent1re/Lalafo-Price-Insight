from dataclasses import dataclass
from typing import Annotated
from fastapi import Request, Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from app.application.dto import Features, User
from app.application.use_cases.auth import GetCurrentUser, LoginUser, RegisterUser
from app.application.use_cases.create_listing import CreateListing
from app.application.use_cases.delete_listing import DeleteListing
from app.application.use_cases.list_listings import ListListings
from app.application.use_cases.estimate_price import EstimatePrice
from app.application.use_cases.get_categories import GetCategories
from app.application.use_cases.upload_photo import UploadPhoto
from app.application.use_cases.get_listing import GetListing
from app.application.use_cases.auth import Unauthorized
from app.application.use_cases.sellers import GetSellerProfile, UpdateProfile
from app.application.use_cases.verify_email import SendVerification, VerifyEmail
from app.application.use_cases.search_by_photo import SearchByPhoto


@dataclass(frozen=True)
class UseCases:
    create: CreateListing
    delete: DeleteListing
    listings: ListListings
    estimate: EstimatePrice
    categories: GetCategories
    register: RegisterUser
    login: LoginUser
    current_user: GetCurrentUser
    photos: UploadPhoto
    listing: GetListing
    seller: GetSellerProfile
    update_profile: UpdateProfile
    send_verification: SendVerification
    verify_email: VerifyEmail
    features: Features
    search_by_photo: SearchByPhoto | None = None  # None: PHOTO_SEARCH_ENABLED is off


def get_cases(request: Request) -> UseCases:
    return request.app.state.cases


Cases = Annotated[UseCases, Depends(get_cases)]

bearer = HTTPBearer(auto_error=False)


def get_current_user(
    cases: Cases,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> User:
    # GetCurrentUser raises Unauthorized (401) when the token is missing or invalid.
    return cases.current_user.execute(credentials.credentials if credentials else None)


CurrentUser = Annotated[User, Depends(get_current_user)]


def get_optional_user(
    cases: Cases,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
) -> User | None:
    """The viewer if the token is valid; a public page still opens without one or with a stale one."""
    if credentials is None:
        return None
    try:
        return cases.current_user.execute(credentials.credentials)
    except Unauthorized:
        return None


OptionalUser = Annotated[User | None, Depends(get_optional_user)]
