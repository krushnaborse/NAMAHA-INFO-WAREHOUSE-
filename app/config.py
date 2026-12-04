"""Application configuration loaded from environment variables."""

from functools import lru_cache
import secrets
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Application settings sourced from environment and optional .env file."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "NAMAHA Smart Order Scanner"
    environment: Literal["development", "staging", "production"] = "development"
    debug: bool = False

    secret_key: str = Field(default="")
    database_url: str = Field(default=f"sqlite:///{(BASE_DIR / 'smart_order_scanner.db').as_posix()}")

    seller_username: str = "seller"
    seller_email: str = "seller@example.com"
    seller_password: str = "ChangeMe123!"
    seller_store_name: str = "NAMAHA Seller Store"

    session_max_age_seconds: int = 43200  # 12 hours
    cookie_secure: bool = False
    max_image_upload_mb: int = 8
    app_timezone: str = "Asia/Kolkata"

    @field_validator("database_url", mode="before")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        """Convert legacy postgres:// URIs to postgresql+psycopg2:// for SQLAlchemy 2."""
        if isinstance(value, str) and value.startswith("postgres://"):
            return value.replace("postgres://", "postgresql+psycopg2://", 1)
        if isinstance(value, str) and value.startswith("postgresql://") and "+psycopg2" not in value:
            return value.replace("postgresql://", "postgresql+psycopg2://", 1)
        return value

    @field_validator("secret_key", mode="after")
    @classmethod
    def ensure_secret_key(cls, value: str, info) -> str:
        """Ensure a strong secret key is present."""
        env = info.data.get("environment", "development")
        placeholder = "change-this-to-a-strong-random-secret-key"
        if not value or value == placeholder:
            if env == "production":
                raise ValueError("SECRET_KEY must be set to a strong random value in production.")
            # Ephemeral development secret if .env is not configured yet.
            return secrets.token_urlsafe(32)
        return value

    @property
    def is_production(self) -> bool:
        return self.environment == "production"

    @property
    def max_image_upload_bytes(self) -> int:
        return self.max_image_upload_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    """Return cached application settings instance."""
    return Settings()
