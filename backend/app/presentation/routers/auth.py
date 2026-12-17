from fastapi import APIRouter
from ..dependencies import Cases, CurrentUser
from ..schemas import (
    Credentials,
    RegisterInput,
    TokenOutput,
    UserOutput,
    VerifyEmailInput,
)

router = APIRouter(prefix="/auth")


@router.post("/register", status_code=201)
def register(data: RegisterInput, cases: Cases) -> UserOutput:
    # The confirmation email goes out inside RegisterUser (SendVerification).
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


@router.post("/verify-email")
def verify_email(data: VerifyEmailInput, cases: Cases) -> TokenOutput:
    """The link from the email: confirms the address and signs the user in."""
    session = cases.verify_email.execute(data.token)
    return TokenOutput(
        access_token=session.token, user=UserOutput.from_user(session.user)
    )


@router.post("/resend-verification", status_code=202)
def resend_verification(cases: Cases, user: CurrentUser) -> dict[str, bool]:
    cases.send_verification.execute(user)
    return {"sent": True}
