"""Application configuration, read from environment variables or a `.env` file.

Secrets have no defaults on purpose: `python manage.py setup` generates them for local
development, and production deployments must provide their own.
"""

from functools import lru_cache
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(BACKEND_DIR.parent / ".env", BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "ResumeRanker"
    environment: Literal["development", "test", "production"] = "development"
    api_prefix: str = "/api/v1"
    public_app_url: str = "http://localhost:5173"
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Required. No defaults.
    database_url: str
    secret_key: str = Field(min_length=32)
    # Fernet key that encrypts uploaded documents on disk. Required in production.
    file_encryption_key: str | None = None

    access_token_minutes: int = 15
    refresh_token_days: int = 7
    password_reset_minutes: int = 30
    email_verification_hours: int = 48
    require_email_verification: bool = False

    storage_dir: Path = BACKEND_DIR / "var" / "storage"
    outbox_dir: Path = BACKEND_DIR / "var" / "outbox"
    models_dir: Path = BACKEND_DIR / ".models"

    max_upload_mb: int = 10
    max_files_per_upload: int = 50
    max_pdf_pages: int = 25
    processing_workers: int = 2
    # A file that takes longer than this to read is given up on. Long scans need about a minute.
    extraction_timeout_seconds: float = 180

    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    ocr_language: str = "eng"

    smtp_host: str | None = None
    smtp_port: int = 587
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_use_tls: bool = True
    mail_from: str = "ResumeRanker <no-reply@resumeranker.local>"

    # The interactive API documentation at /api/docs. On by default, except in production.
    api_docs: bool | None = None
    rate_limit_enabled: bool = True
    # Only enable behind a proxy that overwrites X-Forwarded-For.
    trust_proxy_headers: bool = False

    ai_provider: Literal["none", "anthropic", "openai_compatible"] = "none"
    ai_model: str = "claude-opus-5-6"
    ai_api_key: str | None = None
    ai_base_url: str | None = None
    ai_timeout_seconds: float = 60.0

    first_admin_email: str | None = None
    first_admin_password: str | None = None
    demo_password: str | None = None

    @field_validator("api_docs", mode="before")
    @classmethod
    def _blank_is_default(cls, value):
        return None if value == "" else value

    @field_validator("database_url")
    @classmethod
    def _use_psycopg3(cls, value: str) -> str:
        for prefix in ("postgresql://", "postgres://"):
            if value.startswith(prefix):
                return "postgresql+psycopg://" + value[len(prefix):]
        return value

    @field_validator(
        "file_encryption_key", "smtp_host", "smtp_username", "smtp_password",
        "ai_api_key", "ai_base_url", "first_admin_email", "first_admin_password",
        "demo_password",
        mode="before",
    )
    @classmethod
    def _blank_is_none(cls, value):
        return value or None

    @model_validator(mode="after")
    def _production_checks(self):
        if self.environment == "production":
            address = urlsplit(self.public_app_url)
            if address.scheme != "https" and address.hostname not in ("localhost", "127.0.0.1", "::1"):
                raise ValueError("PUBLIC_APP_URL must use https in production")
            if not self.file_encryption_key:
                raise ValueError("FILE_ENCRYPTION_KEY is required in production")
        if "*" in self.cors_origins:
            raise ValueError("CORS_ORIGINS must list addresses; * would let any website act for a signed-in user")
        if self.ai_provider == "openai_compatible" and not self.ai_base_url:
            raise ValueError("AI_BASE_URL is required when AI_PROVIDER=openai_compatible")
        return self

    @property
    def show_api_docs(self) -> bool:
        return self.environment != "production" if self.api_docs is None else self.api_docs

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def secure_cookies(self) -> bool:
        return self.public_app_url.startswith("https://")


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
