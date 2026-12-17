import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit


@dataclass(frozen=True)
class Settings:
    database_url: str = ""
    estimator: str = "baseline"
    ml_dir: Path = Path(__file__).resolve().parents[2] / "ml"
    dataset: str = "demo.csv"
    frontend_url: str = ""
    jwt_secret: str = ""
    # "development" allows a random per-process JWT secret; any other value requires JWT_SECRET.
    app_env: str = "development"
    live_market_tracking: bool = False
    live_sync_interval_minutes: int = 30

    @property
    def dataset_path(self) -> Path:
        return self.ml_dir / "data" / self.dataset

    @property
    def cors_origins(self) -> list[str]:
        """Browser origins from FRONTEND_URL, comma separated.

        An origin is only scheme://host[:port], so forgiving the usual paste mistakes:
        a missing https://, a trailing slash or path, upper case, spaces.
        """
        origins = []
        for raw in self.frontend_url.split(","):
            value = raw.strip()
            if not value:
                continue
            if "://" not in value:
                value = "https://" + value
            parts = urlsplit(value)
            origin = f"{parts.scheme}://{parts.netloc}".lower()
            if parts.netloc and origin not in origins:
                origins.append(origin)
        return origins

    @property
    def is_development(self) -> bool:
        return self.app_env == "development"

    @classmethod
    def from_env(cls):
        return cls(
            database_url=os.getenv("DATABASE_URL", ""),
            estimator=os.getenv("ESTIMATOR", cls.estimator),
            ml_dir=Path(os.getenv("ML_DIR", cls.ml_dir)),
            dataset=os.getenv("DATASET", cls.dataset),
            frontend_url=os.getenv("FRONTEND_URL", ""),
            jwt_secret=os.getenv("JWT_SECRET", ""),
            app_env=os.getenv("APP_ENV", cls.app_env),
            live_market_tracking=os.getenv("LIVE_MARKET_TRACKING", "").lower()
            in ("1", "true", "yes"),
            live_sync_interval_minutes=max(
                5, int(os.getenv("LIVE_SYNC_INTERVAL_MINUTES", "30"))
            ),
        )
