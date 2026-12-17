import logging
import secrets
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from app.config import Settings
from app.application.dto import DataSource, Features, ListingSource
from app.application.ports import (
    EmailDeliveryFailed,
    EmailTaken,
    EstimateUnavailable,
    InvalidPhoto,
    MarketDataRepository,
    PriceEstimator,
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
from app.application.use_cases.upload_photo import UploadPhoto
from app.application.use_cases.photo_vectors import IndexPhoto
from app.application.use_cases.search_by_photo import SearchByPhoto, TooManySearches
from app.application.use_cases.get_listing import GetListing
from app.application.use_cases.sellers import (
    GetSellerProfile,
    InvalidProfile,
    UpdateProfile,
)
from app.application.use_cases.verify_email import (
    AlreadyVerified,
    EmailNotVerified,
    SendVerification,
    TooManyEmails,
    VerificationFailed,
    VerifyEmail,
)
from app.domain.services import PriceLabeler
from app.infrastructure.auth.attempts import InMemoryLoginAttempts
from app.infrastructure.auth.passwords import ScryptPasswordHasher
from app.infrastructure.auth.tokens import JwtTokenService
from app.infrastructure.db.memory import InMemoryListingRepository
from app.infrastructure.db.seed import StaticCategories
from app.infrastructure.ml.baseline_estimator import read_csv
from app.infrastructure.ml.similar import RowsSimilarListings
from app.infrastructure.db.users import InMemoryUserRepository
from app.infrastructure.ml.stub_estimator import StubEstimator
from app.presentation.dependencies import UseCases
from app.presentation.routers import (
    auth,
    listings,
    categories,
    estimate,
    health,
    photos,
    search,
    sellers,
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


def build_email_sender(settings: Settings):
    """Brevo when EMAIL_PROVIDER=brevo; otherwise the log (development, tests, no key yet).

    EMAIL_PROVIDER=console also writes to the log but turns the confirmation UI on: for local checks.
    """
    from app.infrastructure.email.senders import BrevoEmailSender, ConsoleEmailSender

    if settings.email_provider == "brevo":
        return BrevoEmailSender(
            settings.brevo_api_key, settings.email_from, settings.email_from_name
        )
    if settings.email_provider not in ("", "console"):
        raise ValueError("EMAIL_PROVIDER must be brevo, console or empty")
    return ConsoleEmailSender(
        show_text=settings.email_provider == "console" or settings.app_env == "development"
    )


def build_embedder(settings: Settings):
    """The photo search model when PHOTO_SEARCH_ENABLED is set and the model file exists."""
    if not settings.photo_search_enabled:
        return None
    from app.infrastructure.vision.onnx_embedder import OnnxImageEmbedder

    embedder = OnnxImageEmbedder(settings.photo_model_path)
    if not embedder.ready():
        log.warning("PHOTO_SEARCH_ENABLED but no model at %s: photo search stays off", settings.photo_model_path)
        return None
    return embedder


def create_app(
    settings: Settings | None = None, email_sender=None, embedder=None
) -> FastAPI:
    config = settings or Settings.from_env()
    tokens = build_tokens(config)
    sender = email_sender or build_email_sender(config)
    embedder = embedder or build_embedder(config)
    features = Features(
        email_verification=bool(config.email_provider) or email_sender is not None,
        email_verification_required=config.email_verification_required,
        photo_search=embedder is not None,
    )
    if features.email_verification_required and not features.email_verification:
        log.warning("EMAIL_VERIFICATION_REQUIRED without EMAIL_PROVIDER: links go to the log only")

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

            engine, sessions = open_database(config.database_url)
            repo = SQLListingRepository(sessions)
            users = SQLUserRepository(sessions)
            market = SQLMarketData(sessions)
            photos = SQLPhotoStorage(sessions)
            from app.infrastructure.db.photos import SQLPhotoVectors

            vectors = SQLPhotoVectors(sessions)
            from app.infrastructure.db.verification import SQLVerificationStore

            verifications = SQLVerificationStore(sessions)
        else:
            from app.infrastructure.db.verification import InMemoryVerificationStore

            verifications = InMemoryVerificationStore()
            from app.infrastructure.db.photos import InMemoryPhotoStorage

            repo = InMemoryListingRepository()
            users = InMemoryUserRepository()
            photos = InMemoryPhotoStorage()
            from app.infrastructure.db.photos import InMemoryPhotoVectors

            vectors = InMemoryPhotoVectors(photos)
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
        index = IndexPhoto(photos, vectors, embedder) if embedder else None
        app.state.photo_vectors = vectors
        send_verification = SendVerification(verifications, sender, config.app_url)
        try:
            app.state.cases = UseCases(
                CreateListing(
                    repo, pricing, users, config.email_verification_required
                ),
                DeleteListing(repo, photos, users),
                ListListings(repo, pricing, users),
                pricing,
                GetCategories(cats),
                RegisterUser(users, hasher, send_verification.after_registration),
                LoginUser(users, hasher, tokens, InMemoryLoginAttempts()),
                GetCurrentUser(users, tokens),
                UploadPhoto(photos, index),
                GetListing(repo, pricing, users),
                GetSellerProfile(users, repo),
                UpdateProfile(users, photos),
                send_verification,
                VerifyEmail(verifications, users, tokens),
                features,
                SearchByPhoto(
                    embedder,
                    vectors,
                    repo,
                    pricing,
                    users,
                    # Every search runs the model: 10 a minute per client address.
                    InMemoryLoginAttempts(limit=10, window=60),
                )
                if embedder
                else None,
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
            allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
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
        photos.router,
        search.router,
        sellers.router,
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
        InvalidProfile,
        lambda request, exc: JSONResponse({"detail": str(exc)}, 422),
    )
    api.add_exception_handler(
        InvalidCredentials,
        error(401, "Неверный email или пароль", {"WWW-Authenticate": "Bearer"}),
    )
    api.add_exception_handler(
        TooManySearches,
        lambda request, exc: JSONResponse(
            {
                "detail": "Слишком много поисков по фото. Попробуйте через минуту",
                "code": "too_many_searches",
            },
            429,
            {"Retry-After": str(exc.retry_after)},
        ),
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
        EmailNotVerified,
        lambda request, exc: JSONResponse(
            {
                "detail": "Подтвердите почту, чтобы размещать объявления",
                "code": "email_not_verified",
            },
            403,
        ),
    )
    verification_errors = {
        "token_invalid": (400, "Ссылка недействительна. Запросите новое письмо"),
        "token_expired": (410, "Ссылка устарела. Запросите новое письмо"),
        "token_used": (409, "Ссылка уже использована. Если почта подтверждена, просто войдите"),
    }
    api.add_exception_handler(
        VerificationFailed,
        lambda request, exc: JSONResponse(
            {"detail": verification_errors[exc.code][1], "code": exc.code},
            verification_errors[exc.code][0],
        ),
    )
    api.add_exception_handler(
        EmailDeliveryFailed,
        error(502, "Не удалось отправить письмо. Попробуйте через минуту"),
    )
    api.add_exception_handler(
        AlreadyVerified,
        lambda request, exc: JSONResponse(
            {"detail": "Почта уже подтверждена", "code": "already_verified"}, 409
        ),
    )
    api.add_exception_handler(
        TooManyEmails,
        lambda request, exc: JSONResponse(
            {
                "detail": "Письмо уже отправлено. Повторить можно чуть позже",
                "code": "too_many_emails",
            },
            429,
            {"Retry-After": str(exc.retry_after)},
        ),
    )
    return api


app = create_app()
