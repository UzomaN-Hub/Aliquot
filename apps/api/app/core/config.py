"""Application settings, read from environment variables (or apps/api/.env).

Every setting without a default is required: the app refuses to start if one
is missing (CONVENTIONS.md §8). Never hard-code the platform name or domain.
"""

from functools import lru_cache
from typing import Literal

from cryptography.fernet import Fernet
from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_DRIVER = "postgresql+psycopg://"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    environment: Literal["local", "test", "staging", "production"]
    platform_name: str
    platform_domain: str
    tenant_mode: Literal["path", "subdomain"]

    # The running API connects as `aliquot_app`: a role that can never bypass
    # row-level security (decision 012).
    database_url: str
    # The console connects as `aliquot_platform`: tenant records only, no staff reads,
    # nothing clinical (decision 015).
    platform_database_url: str
    # The owner role. Used only by Alembic migrations and dev scripts, never by the API.
    migration_database_url: str | None = None

    # Where people open the web app; used to build invite and reset links, and the
    # only origin allowed to open the live stream (decision 036).
    public_web_url: str
    # Where browsers reach this API directly, for the live stream only (everything else
    # goes through the web's proxy). Unset locally: the request's own address is used.
    public_api_url: str | None = None
    # Encrypts super-admin 2FA secrets at rest (a Fernet key: 44 url-safe base64 chars).
    totp_encryption_key: SecretStr

    # Signs access tokens. At least 32 random characters; different per environment.
    jwt_secret: SecretStr
    access_token_minutes: int = 15
    refresh_token_days: int = 7
    # Shared lab computers: 5 quiet minutes and you're signed out (decision 070; was 15).
    session_idle_minutes: int = 5

    # Sign-in rate limits (decision 026). Without Redis, the limits are counted in the
    # database instead, so they never switch off.
    redis_url: str | None = None
    # Shared with the web proxy: the API trusts the visitor IP the proxy forwards only
    # when this matches. Unset locally and in CI (the direct connection is used).
    proxy_secret: SecretStr | None = None
    # Error tracking (decision 063). Off unless a DSN is set; never sends personal data.
    sentry_dsn: SecretStr | None = None
    sentry_traces_rate: float = Field(default=0.1, ge=0.0, le=1.0)

    # Where PDFs and pictures are kept (decisions 041, 069). Locally a folder on disk;
    # deployed, a private bucket on any S3-compatible store: Supabase Storage for the
    # showcase, Cloudflare R2 once funded. Only the endpoint and region differ.
    storage_backend: Literal["local", "s3"] = "local"
    storage_dir: str = ".storage"
    s3_endpoint_url: str | None = None  # e.g. https://<ref>.storage.supabase.co/storage/v1/s3
    s3_region: str = "auto"  # Supabase: the project's region; R2: auto
    s3_bucket: str | None = None
    s3_access_key_id: SecretStr | None = None
    s3_secret_access_key: SecretStr | None = None

    # Set by Render on every deploy; /health reports it so the deploy workflow can
    # tell when the new version is live. The repo is public, so this reveals nothing.
    git_commit: str | None = Field(default=None, validation_alias="RENDER_GIT_COMMIT")

    @field_validator("public_web_url")
    @classmethod
    def _no_trailing_slash(cls, value: str) -> str:
        if not value.startswith(("http://", "https://")):
            raise ValueError("must start with http:// or https://")
        return value.rstrip("/")

    @field_validator("totp_encryption_key")
    @classmethod
    def _fernet_key(cls, value: SecretStr) -> SecretStr:
        try:
            Fernet(value.get_secret_value().encode())
        except (ValueError, TypeError) as error:
            raise ValueError("must be a Fernet key (see .env.example)") from error
        return value

    @field_validator("database_url", "platform_database_url", "migration_database_url")
    @classmethod
    def _uses_psycopg(cls, value: str | None) -> str | None:
        if value is not None and not value.startswith(_DRIVER):
            raise ValueError(f"must start with {_DRIVER} (decision 011)")
        return value

    @model_validator(mode="after")
    def _storage_complete(self) -> "Settings":
        # A server's own disk is wiped on every deploy: production files must be in S3.
        if self.environment == "production" and self.storage_backend != "s3":
            raise ValueError("Production needs STORAGE_BACKEND=s3 (decision 069)")
        if self.storage_backend == "s3":
            if not all(
                (
                    self.s3_endpoint_url,
                    self.s3_bucket,
                    self.s3_access_key_id,
                    self.s3_secret_access_key,
                )
            ):
                raise ValueError(
                    "STORAGE_BACKEND=s3 needs S3_ENDPOINT_URL, S3_BUCKET, S3_ACCESS_KEY_ID "
                    "and S3_SECRET_ACCESS_KEY"
                )
            if not (self.s3_endpoint_url or "").startswith("https://"):
                raise ValueError("S3_ENDPOINT_URL must start with https://")
        return self

    @field_validator("jwt_secret")
    @classmethod
    def _long_enough(cls, value: SecretStr) -> SecretStr:
        if len(value.get_secret_value()) < 32:
            raise ValueError("must be at least 32 characters")
        return value


@lru_cache
def get_settings() -> Settings:
    """Load settings once and reuse them (also a FastAPI dependency)."""
    return Settings()
