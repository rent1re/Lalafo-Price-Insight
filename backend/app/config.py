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
    # Email confirmation (docs/email.md). Without EMAIL_PROVIDER the link goes to the log.
    email_provider: str = ""
    brevo_api_key: str = ""
    email_from: str = ""
    email_from_name: str = "Lalafo Price Insight"
    app_url: str = "http://localhost:5173"
    # Off by default: publishing does not wait for a confirmed address until it is switched on.
    email_verification_required: bool = False
    # Photo search (docs/photo-search.md). Off by default: the model is not even loaded.
    photo_search_enabled: bool = False
    photo_model: str = ""  # empty: ml/models/mobilenetv2-emb.onnx

    @property
    def photo_model_path(self) -> Path:
        return Path(self.photo_model) if self.photo_model else self.ml_dir / "models" / "mobilenetv2-emb.onnx"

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
            email_provider=os.getenv("EMAIL_PROVIDER", "").strip().lower(),
            brevo_api_key=os.getenv("BREVO_API_KEY", ""),
            email_from=os.getenv("EMAIL_FROM", ""),
            email_from_name=os.getenv("EMAIL_FROM_NAME", cls.email_from_name),
            app_url=os.getenv("APP_URL", "") or _first_origin(os.getenv("FRONTEND_URL", ""))
            or cls.app_url,
            email_verification_required=_flag(os.getenv("EMAIL_VERIFICATION_REQUIRED", "")),
            photo_search_enabled=_flag(os.getenv("PHOTO_SEARCH_ENABLED", "")),
            photo_model=os.getenv("PHOTO_MODEL", ""),
        )


def _flag(value: str) -> bool:
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _first_origin(value: str) -> str:
    """The site address for links in emails when APP_URL is not set: the first FRONTEND_URL."""
    return Settings(frontend_url=value).cors_origins[0] if value.strip() else ""
