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

    @property
    def dataset_path(self) -> Path:
        return self.ml_dir / "data" / self.dataset

    @property
    def cors_origins(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.frontend_url.split(",") if o.strip()]

    @classmethod
    def from_env(cls):
        return cls(
            os.getenv("DATABASE_URL", ""),
            os.getenv("ESTIMATOR", cls.estimator),
            Path(os.getenv("ML_DIR", cls.ml_dir)),
            os.getenv("DATASET", cls.dataset),
            os.getenv("FRONTEND_URL", ""),
        )
