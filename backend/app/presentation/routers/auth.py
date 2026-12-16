from fastapi import APIRouter, BackgroundTasks
from ..dependencies import Cases, CurrentUser
from ..schemas import Credentials, TokenOutput, UserOutput, VerifyEmailInput

router = APIRouter(prefix="/auth")


@router.post("/register", status_code=201)
def register(
    data: Credentials, cases: Cases, background: BackgroundTasks
) -> UserOutput:
    user = cases.register.execute(data.email, data.password)
    background.add_task(cases.send_code.send, user, False)
    return UserOutput.from_user(user)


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
def verify_email(
    data: VerifyEmailInput,
    cases: Cases,
    user: CurrentUser,
    background: BackgroundTasks,
) -> UserOutput:
    updated = cases.verify_email.execute(user, data.code)
    background.add_task(cases.notifications.notify_email_verified, updated)
    return UserOutput.from_user(updated)


@router.post("/resend-code")
def resend_code(cases: Cases, user: CurrentUser) -> dict[str, str]:
    cases.send_code.send(user, enforce_rate_limit=True)
    return {"status": "sent"}
