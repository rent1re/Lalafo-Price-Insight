import os
from dataclasses import dataclass
from pathlib import Path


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

    @property
    def dataset_path(self) -> Path:
        return self.ml_dir / "data" / self.dataset

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.frontend_url.split(",") if o.strip()]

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
        )
