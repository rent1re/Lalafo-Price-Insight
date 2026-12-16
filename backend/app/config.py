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
    upload_dir: Path = Path(__file__).resolve().parents[2] / "uploads"
    s3_bucket: str = ""
    s3_endpoint_url: str = ""
    s3_access_key_id: str = ""
    s3_secret_access_key: str = ""
    s3_public_url: str = ""
    require_email_verification: bool = False
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    email_from: str = "noreply@lalafo-insight.local"
    resend_api_key: str = ""
    vapid_private_key: str = ""
    vapid_public_key: str = ""
    vapid_claims_sub: str = "mailto:admin@lalafo-insight.local"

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
            upload_dir=Path(os.getenv("UPLOAD_DIR", cls.upload_dir)),
            s3_bucket=os.getenv("S3_BUCKET", ""),
            s3_endpoint_url=os.getenv("S3_ENDPOINT_URL", ""),
            s3_access_key_id=os.getenv("S3_ACCESS_KEY_ID", ""),
            s3_secret_access_key=os.getenv("S3_SECRET_ACCESS_KEY", ""),
            s3_public_url=os.getenv("S3_PUBLIC_URL", ""),
            require_email_verification=os.getenv("REQUIRE_EMAIL_VERIFICATION", "").lower()
            in ("1", "true", "yes"),
            smtp_host=os.getenv("SMTP_HOST", ""),
            smtp_port=int(os.getenv("SMTP_PORT", "587")),
            smtp_user=os.getenv("SMTP_USER", ""),
            smtp_password=os.getenv("SMTP_PASSWORD", ""),
            email_from=os.getenv("EMAIL_FROM", cls.email_from),
            resend_api_key=os.getenv("RESEND_API_KEY", ""),
            vapid_private_key=os.getenv("VAPID_PRIVATE_KEY", ""),
            vapid_public_key=os.getenv("VAPID_PUBLIC_KEY", ""),
            vapid_claims_sub=os.getenv("VAPID_CLAIMS_SUB", cls.vapid_claims_sub),
        )
