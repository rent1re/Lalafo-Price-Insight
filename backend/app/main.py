import logging
import secrets
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from app.config import Settings
from app.application.dto import DataSource, ListingSource
from app.application.ports import (
    AvatarTooLarge,
    EmailNotVerified,
    EmailTaken,
    EstimateUnavailable,
    InvalidAvatarType,
    InvalidPhoto,
    InvalidVerificationCode,
    MarketDataRepository,
    TooManyCodeRequests,
    VerificationBlocked,
)
from app.application.use_cases.auth import (
    GetCurrentUser,
    InvalidCredentials,
    InvalidRegistration,
    LoginUser,
    RegisterUser,
    TooManyAttempts,
    Unauthorized,
)
from app.application.use_cases.create_listing import CreateListing
from app.application.use_cases.delete_listing import DeleteListing
from app.application.use_cases.list_listings import ListListings
from app.application.use_cases.estimate_price import (
    EstimatePrice,
    Market,
    UnknownCategory,
)
from app.application.use_cases.get_categories import GetCategories
from app.application.use_cases.avatar import ManageAvatar
from app.application.use_cases.notifications import ManageNotifications
from app.application.use_cases.upload_photo import UploadPhoto
from app.application.use_cases.get_listing import GetListing
from app.application.use_cases.verify_email import SendVerificationCode, VerifyEmail
from app.domain.services import PriceLabeler
from app.infrastructure.auth.attempts import InMemoryLoginAttempts
from app.infrastructure.auth.passwords import ScryptPasswordHasher
from app.infrastructure.auth.tokens import JwtTokenService
from app.infrastructure.db.memory import InMemoryListingRepository
from app.infrastructure.db.push import InMemoryPushSubscriptionRepository
from app.infrastructure.db.seed import StaticCategories
from app.infrastructure.db.verification import InMemoryVerificationCodeRepository
from app.infrastructure.email.sender import (
    LogEmailSender,
    ResendEmailSender,
    SmtpEmailSender,
)
from app.infrastructure.ml.baseline_estimator import read_csv
from app.infrastructure.ml.similar import RowsSimilarListings
from app.infrastructure.db.users import InMemoryUserRepository
from app.infrastructure.ml.stub_estimator import StubEstimator
from app.infrastructure.push.webpush import WebPushNotifier
from app.infrastructure.storage.avatars import LocalAvatarStorage, S3AvatarStorage
from app.presentation.dependencies import UseCases
from app.presentation.routers import (
    auth,
    categories,
    estimate,
    health,
    listings,
    photos as photos_router,
    push,
    users as users_router,
)

log = logging.getLogger("uvicorn.error")


MIN_REAL_ROWS = 50


def csv_source(path) -> DataSource:
    # Real samples always carry source_url (ml/validate_dataset.py); demo.csv does not.
    with open(path, encoding="utf-8-sig") as f:
        return DataSource.REAL if "source_url" in f.readline().split(",") else DataSource.DEMO


def market_rows(
    settings: Settings, market: MarketDataRepository | None
) -> list[tuple[list[dict], DataSource]]:
    """Rows to learn from, best first.

    With a database: seeded lalafo rows when there are at least MIN_REAL_ROWS, then
    synthetic rows as the fallback for items the real sample cannot price (another
    category, a rare model). User listings are never market data. Without a database:
    the DATASET CSV.
    """
    if market is not None:
        layers = []
        if market.count(ListingSource.LALAFO) >= MIN_REAL_ROWS:
            layers.append((market.rows(ListingSource.LALAFO), DataSource.REAL))
        synthetic = market.rows(ListingSource.SYNTHETIC)
        if synthetic:
            layers.append((synthetic, DataSource.DEMO))
        if layers:
            return layers
    return [(read_csv(settings.dataset_path), csv_source(settings.dataset_path))]


def build_markets(
    settings: Settings, market: MarketDataRepository | None = None
) -> list[Market]:
    """Estimators to try in order, each with its data source and similar listings.

    baseline learns from market_rows(); lgbm always uses its CSV.
    """
    if settings.estimator == "stub":
        return [Market(StubEstimator(), DataSource.DEMO, RowsSimilarListings([]))]
    if settings.estimator == "baseline":
        from app.infrastructure.ml.baseline_estimator import BaselineEstimator

        return [
            Market(BaselineEstimator(rows), source, RowsSimilarListings(rows))
            for rows, source in market_rows(settings, market)
        ]
    if settings.estimator == "lgbm":
        from app.infrastructure.ml.lgbm_estimator import LgbmEstimator

        path = settings.dataset_path
        model = LgbmEstimator(settings.ml_dir / "artifacts/model.joblib", path)
        return [Market(model, csv_source(path), RowsSimilarListings(read_csv(path)))]
    raise ValueError("ESTIMATOR must be stub, baseline or lgbm")


def jwt_secret(settings: Settings) -> str:
    if settings.jwt_secret:
        return settings.jwt_secret
    if settings.is_development:
        # Tokens stop working after a restart; acceptable only for local development.
        return secrets.token_urlsafe(32)
    raise RuntimeError("JWT_SECRET must be set outside development (APP_ENV)")


def build_tokens(settings: Settings) -> JwtTokenService:
    try:
        return JwtTokenService(jwt_secret(settings))
    except ValueError as exc:
        raise RuntimeError(f"JWT_SECRET is too short: {exc}") from None


def build_avatar_storage(settings: Settings):
    if settings.s3_bucket and settings.s3_access_key_id and settings.s3_secret_access_key:
        return S3AvatarStorage(
            bucket=settings.s3_bucket,
            endpoint_url=settings.s3_endpoint_url,
            access_key_id=settings.s3_access_key_id,
            secret_access_key=settings.s3_secret_access_key,
            public_url=settings.s3_public_url,
        )
    return LocalAvatarStorage(settings.upload_dir)


def build_email_sender(settings: Settings):
    if settings.resend_api_key:
        return ResendEmailSender(api_key=settings.resend_api_key, sender=settings.email_from)
    if settings.smtp_host:
        return SmtpEmailSender(
            host=settings.smtp_host,
            port=settings.smtp_port,
            username=settings.smtp_user,
            password=settings.smtp_password,
            sender=settings.email_from,
        )
    return LogEmailSender(settings.is_development)


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings or Settings.from_env()
    tokens = build_tokens(config)

    @asynccontextmanager
    async def lifespan(app):
        cats = StaticCategories()
        engine, market = None, None
        if config.database_url:
            from app.infrastructure.db.session import open_database
            from app.infrastructure.db.repositories import (
                SQLListingRepository,
                SQLMarketData,
            )
            from app.infrastructure.db.users import SQLUserRepository
            from app.infrastructure.db.photos import SQLPhotoStorage
            from app.infrastructure.db.verification import SQLVerificationCodeRepository
            from app.infrastructure.db.push import SQLPushSubscriptionRepository

            engine, sessions = open_database(config.database_url)
            repo = SQLListingRepository(sessions)
            users = SQLUserRepository(sessions)
            code_repo = SQLVerificationCodeRepository(sessions)
            push_repo = SQLPushSubscriptionRepository(sessions)
            market = SQLMarketData(sessions)
            photos = SQLPhotoStorage(sessions)
        else:
            from app.infrastructure.db.photos import InMemoryPhotoStorage

            users = InMemoryUserRepository()
            repo = InMemoryListingRepository(users)
            code_repo = InMemoryVerificationCodeRepository()
            push_repo = InMemoryPushSubscriptionRepository()
            photos = InMemoryPhotoStorage()
        first, *rest = build_markets(config, market)
        pricing = EstimatePrice(
            first.estimator,
            cats,
            PriceLabeler(),
            first.data_source,
            first.similar,
            tuple(rest),
        )
        hasher = ScryptPasswordHasher()
        list_uc = ListListings(repo, pricing)
        avatar_storage = build_avatar_storage(config)
        email_sender = build_email_sender(config)
        notifier = WebPushNotifier(
            push_repo, config.vapid_private_key, config.vapid_claims_sub
        )
        try:
            app.state.cases = UseCases(
                create=CreateListing(
                    repo,
                    pricing,
                    require_email_verification=config.require_email_verification,
                ),
                delete=DeleteListing(repo),
                listings=list_uc,
                estimate=pricing,
                categories=GetCategories(cats),
                register=RegisterUser(users, hasher),
                login=LoginUser(users, hasher, tokens, InMemoryLoginAttempts()),
                current_user=GetCurrentUser(users, tokens),
                photos=UploadPhoto(photos),
                listing=GetListing(repo, pricing),
                avatar=ManageAvatar(users, avatar_storage),
                send_code=SendVerificationCode(code_repo, email_sender, tokens.secret),
                verify_email=VerifyEmail(users, code_repo, tokens.secret),
                notifications=ManageNotifications(users, push_repo, notifier),
                vapid_public_key=config.vapid_public_key,
            )
            yield
        finally:
            if engine is not None:
                engine.dispose()

    api = FastAPI(title="Lalafo Price Insight", lifespan=lifespan)
    if config.cors_origins:
        # Without FRONTEND_URL CORS stays off: in development Vite proxies /api.
        log.info("CORS allows %s", ", ".join(config.cors_origins))
        api.add_middleware(
            CORSMiddleware,
            allow_origins=config.cors_origins,
            allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
            allow_headers=["Content-Type", "Authorization"],
        )
    elif not config.is_development:
        log.warning("FRONTEND_URL is empty: browsers on another domain cannot call this API")
    for router in [
        listings.router,
        categories.router,
        estimate.router,
        health.router,
        auth.router,
        photos_router.router,
        users_router.router,
        push.router,
    ]:
        api.include_router(router, prefix="/api")

    def error(status, detail, headers=None):
        return lambda request, exc: JSONResponse({"detail": detail}, status, headers)

    api.add_exception_handler(UnknownCategory, error(422, "Неизвестная категория"))
    api.add_exception_handler(
        InvalidPhoto,
        lambda request, exc: JSONResponse({"detail": str(exc)}, 422),
    )
    api.add_exception_handler(EstimateUnavailable, error(503, "Нет данных для оценки"))
    api.add_exception_handler(
        EmailTaken, error(409, "Пользователь с таким email уже зарегистрирован")
    )
    api.add_exception_handler(
        InvalidRegistration,
        lambda request, exc: JSONResponse({"detail": str(exc)}, 422),
    )
    api.add_exception_handler(
        InvalidCredentials,
        error(401, "Неверный email или пароль", {"WWW-Authenticate": "Bearer"}),
    )
    api.add_exception_handler(
        TooManyAttempts,
        error(429, "Слишком много попыток входа. Попробуйте через 15 минут"),
    )
    api.add_exception_handler(
        Unauthorized,
        error(401, "Войдите, чтобы продолжить", {"WWW-Authenticate": "Bearer"}),
    )
    api.add_exception_handler(
        InvalidAvatarType,
        lambda request, exc: JSONResponse({"detail": str(exc)}, 415),
    )
    api.add_exception_handler(
        AvatarTooLarge,
        lambda request, exc: JSONResponse({"detail": str(exc)}, 413),
    )
    api.add_exception_handler(
        InvalidVerificationCode,
        lambda request, exc: JSONResponse({"detail": str(exc)}, 422),
    )
    api.add_exception_handler(
        VerificationBlocked,
        lambda request, exc: JSONResponse({"detail": str(exc)}, 429),
    )
    api.add_exception_handler(
        TooManyCodeRequests,
        lambda request, exc: JSONResponse({"detail": str(exc)}, 429),
    )
    api.add_exception_handler(EmailNotVerified, error(403, "Подтвердите почту"))
    return api


app = create_app()
