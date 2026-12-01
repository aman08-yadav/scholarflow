"""ScholarFlow core configuration loaded from environment variables."""

from __future__ import annotations

from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings populated from .env / environment variables."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── App ────────────────────────────────────────────────────────────
    app_name: str = Field(default="ScholarFlow", description="Application display name")
    app_version: str = Field(default="0.1.0")
    environment: Literal["development", "staging", "production"] = Field(default="development")
    debug: bool = Field(default=False)
    log_level: str = Field(default="INFO")
    secret_key: str = Field(..., min_length=32, description="Master secret for HMAC / CSRF")
    allowed_hosts: list[str] = Field(default=["*"])

    # ── CORS ───────────────────────────────────────────────────────────
    cors_origins: list[str] = Field(default=["http://localhost:3000"])
    cors_allow_credentials: bool = Field(default=True)
    cors_allow_methods: list[str] = Field(default=["*"])
    cors_allow_headers: list[str] = Field(default=["*"])

    # ── Database ───────────────────────────────────────────────────────
    database_url: str = Field(
        ...,
        description="Async Postgres DSN, e.g. postgresql+asyncpg://user:pass@host/db",
    )
    database_url_sync: str = Field(
        default="",
        description="Sync Postgres DSN for Alembic migrations",
    )
    database_pool_size: int = Field(default=20, ge=1)
    database_max_overflow: int = Field(default=10, ge=0)
    database_pool_timeout: int = Field(default=30, ge=5)
    database_echo: bool = Field(default=False)

    # ── Redis (Upstash free rate-limit/cache; optional) ────────────────
    redis_url: str = Field(default="")
    upstash_redis_url: str = Field(default="")
    redis_password: str = Field(default="")

    # ── JWT / Auth ─────────────────────────────────────────────────────
    jwt_secret_key: str = Field(..., min_length=32)
    jwt_algorithm: str = Field(default="HS256")
    jwt_access_token_expire_minutes: int = Field(default=30, ge=1)
    jwt_refresh_token_expire_minutes: int = Field(default=10080, ge=1)  # 7 days

    # ── Encryption ─────────────────────────────────────────────────────
    fernet_key: str = Field(..., min_length=32, description="Fernet encryption key (base64)")
    aadhaar_hmac_salt: str = Field(..., min_length=16, description="Salt for Aadhaar HMAC hashing")

    # ── S3 / Supabase Object Storage ───────────────────────────────────
    s3_endpoint_url: str = Field(default="")
    s3_access_key_id: str = Field(default="")
    s3_secret_access_key: str = Field(default="")
    s3_bucket_name: str = Field(default="scholarflow-documents")
    s3_region: str = Field(default="ap-south-1")
    s3_presigned_url_expiry: int = Field(default=300, description="Signed URL expiry in seconds")
    supabase_url: str = Field(default="")
    supabase_service_role_key: str = Field(default="")

    # ── File Upload & Fair-Use Quotas ──────────────────────────────────
    max_upload_size_bytes: int = Field(default=5 * 1024 * 1024, description="5 MB free-tier cap")
    max_pdf_pages: int = Field(default=10, description="Max pages per PDF")
    daily_upload_limit: int = Field(default=15, description="Max uploads per user per day")
    user_storage_quota_bytes: int = Field(default=50 * 1024 * 1024, description="50 MB per user")
    retention_days: int = Field(default=30, description="Auto-delete documents after N days")
    ocr_job_timeout_seconds: int = Field(default=120, description="Per-job OCR timeout")
    allowed_mime_types: list[str] = Field(
        default=[
            "application/pdf",
            "image/jpeg",
            "image/png",
            "image/tiff",
            "image/webp",
        ]
    )

    # ── Turnstile Bot Protection ───────────────────────────────────────
    turnstile_site_key: str = Field(default="")
    turnstile_secret_key: str = Field(default="")

    # ── Virus Scan (ClamAV) ────────────────────────────────────────────
    clamav_host: str = Field(default="localhost")
    clamav_port: int = Field(default=3310)
    clamav_enabled: bool = Field(default=False)

    # ── Celery (deprecated, kept optional for compatibility) ───────────
    celery_broker_url: str = Field(default="")
    celery_result_backend: str = Field(default="")

    # ── Sentry ─────────────────────────────────────────────────────────
    sentry_dsn: str = Field(default="")
    sentry_traces_sample_rate: float = Field(default=0.1, ge=0.0, le=1.0)

    # ── Rate Limiting ──────────────────────────────────────────────────
    rate_limit_per_minute: int = Field(default=60, ge=1)

    # ── OTP & Email (Brevo / Resend) ───────────────────────────────────
    otp_issuer: str = Field(default="ScholarFlow")
    brevo_api_key: str = Field(default="")
    resend_api_key: str = Field(default="")
    email_from: str = Field(default="amanyadav109597@gmail.com")
    frontend_url: str = Field(default="https://frontend-ruddy-beta-31.vercel.app")
    smtp_host: str = Field(default="localhost")
    smtp_port: int = Field(default=587)
    smtp_user: str = Field(default="")
    smtp_password: str = Field(default="")
    smtp_from_email: str = Field(default="noreply@scholarflow.in")
    smtp_tls: bool = Field(default=True)

    # ── Derived / validators ───────────────────────────────────────────
    @field_validator("database_url", mode="before")
    @classmethod
    def _normalize_async_url(cls, v: str) -> str:  # noqa: N805
        if v.startswith("postgres://"):
            v = v.replace("postgres://", "postgresql+asyncpg://", 1)
        elif v.startswith("postgresql://"):
            v = v.replace("postgresql://", "postgresql+asyncpg://", 1)
        # asyncpg uses `ssl=require` instead of `sslmode=require` / `channel_binding=require`
        if "+asyncpg" in v:
            v = v.replace("sslmode=require", "ssl=require").replace("&channel_binding=require", "").replace("?channel_binding=require&", "?")
        return v

    @field_validator("database_url_sync", mode="before")
    @classmethod
    def _derive_sync_url(cls, v: str, info) -> str:  # noqa: N805
        if v:
            return v
        async_url: str = info.data.get("database_url", "")
        return async_url.replace("+asyncpg", "").replace("+aiopg", "")


# Singleton accessor
_settings: Settings | None = None


def get_settings() -> Settings:
    """Return cached settings singleton."""
    global _settings  # noqa: PLW0603
    if _settings is None:
        _settings = Settings()  # type: ignore[call-arg]
    return _settings
