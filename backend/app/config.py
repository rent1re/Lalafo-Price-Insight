import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Settings:
    database_url: str = ""
    estimator: str = "baseline"
    ml_dir: Path = Path(__file__).resolve().parents[2] / "ml"

    @classmethod
    def from_env(cls):
        return cls(
            os.getenv("DATABASE_URL", ""),
            os.getenv("ESTIMATOR", cls.estimator),
            Path(os.getenv("ML_DIR", cls.ml_dir)),
        )
