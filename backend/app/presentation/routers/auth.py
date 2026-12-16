from fastapi import APIRouter
from ..dependencies import Cases, CurrentUser
from ..schemas import Credentials, RegisterInput, TokenOutput, UserOutput

router = APIRouter(prefix="/auth")


@router.post("/register", status_code=201)
def register(data: RegisterInput, cases: Cases) -> UserOutput:
    return UserOutput.from_user(
        cases.register.execute(data.email, data.password, data.display_name)
    )


@router.post("/login")
def login(data: Credentials, cases: Cases) -> TokenOutput:
    session = cases.login.execute(data.email, data.password)
    return TokenOutput(
        access_token=session.token, user=UserOutput.from_user(session.user)
    )


@router.get("/me")
def me(user: CurrentUser) -> UserOutput:
    return UserOutput.from_user(user)
