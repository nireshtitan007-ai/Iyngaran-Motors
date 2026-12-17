from functools import lru_cache
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "Iyngaran Motors API"
    app_env: Literal["development", "staging", "production", "test"] = "development"
    api_v1_prefix: str = "/api/v1"
    cors_origins: str = "http://localhost:5173"

    # MongoDB Atlas
    mongodb_uri: str = "mongodb://localhost:27017"
    mongodb_db_name: str = "iyngaran_motors"

    # JWT Secrets (defaults exist only for local dev/test; overridden in prod)
    jwt_access_secret: str = Field(
        default="dev-only-insecure-access-secret-change-in-production-32bytes",
        min_length=32,
    )
    jwt_refresh_secret: str = Field(
        default="dev-only-insecure-refresh-secret-change-in-production-32bytes",
        min_length=32,
    )
    access_token_expire_minutes: int = 15
    refresh_token_expire_days: int = 30

    # Storage
    storage_provider: str = "supabase"
    supabase_url: str = ""
    supabase_service_role_key: str = ""
    supabase_storage_bucket: str = "iyngaran-private-media"
    signed_url_expire_seconds: int = 300

    # Security & Rate Limits
    rate_limit_login: str = "10/minute"
    rate_limit_register: str = "5/minute"
    rate_limit_public_enquiry: str = "5/minute"
    max_upload_size_mb: int = 5

    # Bootstrap
    bootstrap_superadmin_email: str = ""
    bootstrap_superadmin_password: str = ""

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @field_validator("jwt_access_secret", "jwt_refresh_secret")
    @classmethod
    def warn_or_validate_secrets(cls, v: str) -> str:
        if len(v) < 32:
            raise ValueError("JWT secrets must be at least 32 characters long")
        return v


@lru_cache
def get_settings() -> Settings:
    return Settings()
