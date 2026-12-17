import logging
import secrets
import threading
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from app.config import Settings
from app.application.dto import DataSource, ListingSource
from app.application.ports import (
    EmailTaken,
    EstimateUnavailable,
    InvalidPhoto,
    MarketDataRepository,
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
from app.application.use_cases.get_listing import GetListing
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
from app.presentation.routers import auth, listings, categories, estimate, health, photos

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

            engine, sessions = open_database(config.database_url)
            repo = SQLListingRepository(sessions)
            users = SQLUserRepository(sessions)
            market = SQLMarketData(sessions)
            photos = SQLPhotoStorage(sessions)
        else:
            from app.infrastructure.db.photos import InMemoryPhotoStorage

            repo = InMemoryListingRepository()
            users = InMemoryUserRepository()
            photos = InMemoryPhotoStorage()
        tracker = None
        stop_sync = threading.Event()
        sync_thread = None
        if config.live_market_tracking and config.estimator != "stub":
            from app.infrastructure.ml.live_tracker import SiteLiveMarketTracker

            tracker = SiteLiveMarketTracker()

        def persist_live_rows(rows: list[dict]) -> None:
            if market is None or not rows:
                return

            def _save():
                try:
                    changed = market.upsert_rows(rows)
                    if changed:
                        pricing.replace_markets(tuple(build_markets(config, market)))
                except Exception as exc:
                    log.debug("Live market upsert skipped: %s", exc)

            threading.Thread(target=_save, daemon=True).start()

        first, *rest = build_markets(config, market)
        pricing = EstimatePrice(
            first.estimator,
            cats,
            PriceLabeler(),
            first.data_source,
            first.similar,
            tuple(rest),
            tracker=tracker,
            on_live_rows=persist_live_rows if market is not None else None,
        )
        if tracker is not None and market is not None:

            def _periodic_sync():
                interval = config.live_sync_interval_minutes * 60
                while not stop_sync.wait(interval):
                    try:
                        rows = tracker.sync_catalog()
                        changed = market.upsert_rows(rows)
                        if changed:
                            pricing.replace_markets(tuple(build_markets(config, market)))
                            log.info("Live market sync updated %d rows", changed)
                    except Exception as exc:
                        log.warning("Live market sync failed: %s", exc)

            sync_thread = threading.Thread(target=_periodic_sync, daemon=True)
            sync_thread.start()
        hasher = ScryptPasswordHasher()
        try:
            app.state.cases = UseCases(
                CreateListing(repo, pricing),
                DeleteListing(repo),
                ListListings(repo, pricing),
                pricing,
                GetCategories(cats),
                RegisterUser(users, hasher),
                LoginUser(users, hasher, tokens, InMemoryLoginAttempts()),
                GetCurrentUser(users, tokens),
                UploadPhoto(photos),
                GetListing(repo, pricing),
            )
            yield
        finally:
            stop_sync.set()
            if sync_thread is not None:
                sync_thread.join(timeout=1.0)
            if engine is not None:
                engine.dispose()

    api = FastAPI(title="Lalafo Price Insight", lifespan=lifespan)
    if config.cors_origins:
        # Without FRONTEND_URL CORS stays off: in development Vite proxies /api.
        log.info("CORS allows %s", ", ".join(config.cors_origins))
        api.add_middleware(
            CORSMiddleware,
            allow_origins=config.cors_origins,
            allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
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
    return api


app = create_app()
