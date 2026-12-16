from uuid import UUID
from fastapi import APIRouter, HTTPException
from ..dependencies import Cases, CurrentUser
from ..schemas import MyProfileOutput, ProfileInput, SellerOutput

router = APIRouter()


@router.get("/sellers/{id}")
def seller(id: UUID, cases: Cases) -> SellerOutput:
    profile = cases.seller.execute(id)
    if profile is None:
        raise HTTPException(404, "Продавец не найден")
    return SellerOutput.from_profile(profile)


@router.get("/users/me")
def my_profile(user: CurrentUser) -> MyProfileOutput:
    return MyProfileOutput.from_user(user)


@router.patch("/users/me")
def update_profile(
    data: ProfileInput, cases: Cases, user: CurrentUser
) -> MyProfileOutput:
    # Always the user from the token: there is no way to name another profile here.
    return MyProfileOutput.from_user(
        cases.update_profile.execute(user, **data.model_dump())
    )
