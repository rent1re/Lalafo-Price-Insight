from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from app.config import Settings
from app.application.ports import EstimateUnavailable, PriceEstimator
from app.application.use_cases.create_listing import CreateListing
from app.application.use_cases.delete_listing import DeleteListing
from app.application.use_cases.list_listings import ListListings
from app.application.use_cases.estimate_price import EstimatePrice, UnknownCategory
from app.application.use_cases.get_categories import GetCategories
from app.domain.services import PriceLabeler
from app.infrastructure.db.memory import InMemoryListingRepository
from app.infrastructure.db.seed import StaticCategories
from app.infrastructure.ml.stub_estimator import StubEstimator
from app.presentation.dependencies import UseCases
from app.presentation.routers import listings, categories, estimate, health


def build_estimator(settings: Settings) -> PriceEstimator:
    if settings.estimator == "stub":
        return StubEstimator()
    if settings.estimator == "baseline":
        from app.infrastructure.ml.baseline_estimator import BaselineEstimator

        return BaselineEstimator(settings.dataset_path)
    if settings.estimator == "lgbm":
        from app.infrastructure.ml.lgbm_estimator import LgbmEstimator

        return LgbmEstimator(
            settings.ml_dir / "artifacts/model.joblib", settings.dataset_path
        )
    raise ValueError("ESTIMATOR must be stub, baseline or lgbm")


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings or Settings.from_env()

    @asynccontextmanager
    async def lifespan(app):
        cats = StaticCategories()
        pricing = EstimatePrice(build_estimator(config), cats, PriceLabeler())
        engine = None
        if config.database_url:
            from app.infrastructure.db.session import open_database
            from app.infrastructure.db.repositories import SQLListingRepository

            engine, sessions = open_database(config.database_url)
            repo = SQLListingRepository(sessions)
        else:
            repo = InMemoryListingRepository()
        try:
            app.state.cases = UseCases(
                CreateListing(repo, pricing),
                DeleteListing(repo),
                ListListings(repo, pricing),
                pricing,
                GetCategories(cats),
            )
            yield
        finally:
            if engine is not None:
                engine.dispose()

    api = FastAPI(title="Lalafo Price Insight", lifespan=lifespan)
    if config.cors_origins:
        # Without FRONTEND_URL CORS stays off: in development Vite proxies /api.
        api.add_middleware(
            CORSMiddleware,
            allow_origins=config.cors_origins,
            allow_methods=["GET", "POST", "DELETE"],
            allow_headers=["Content-Type"],
        )
    for router in [listings.router, categories.router, estimate.router, health.router]:
        api.include_router(router, prefix="/api")

    @api.exception_handler(UnknownCategory)
    async def unknown(request, exc):
        return JSONResponse({"detail": "Неизвестная категория"}, 422)

    @api.exception_handler(EstimateUnavailable)
    async def unavailable(request, exc):
        return JSONResponse({"detail": "Нет данных для оценки"}, 503)

    return api


app = create_app()
