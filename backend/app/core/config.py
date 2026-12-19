import json
import os
from functools import lru_cache
from typing import Literal
from urllib.parse import parse_qsl, urlsplit, urlunsplit

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "DocAudit AI"
    environment: str = "development"
    cors_origins: str | list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]

    @field_validator("cors_origins", mode="before")
    @classmethod
    def parse_cors_origins(cls, v: object) -> list[str]:
        if isinstance(v, list):
            return [str(item).strip() for item in v if str(item).strip()]
        if isinstance(v, str):
            raw = v.strip()
            if not raw:
                return ["http://localhost:3000"]
            if raw.startswith("["):
                return [str(item).strip() for item in json.loads(raw)]
            return [item.strip() for item in raw.split(",") if item.strip()]
        return ["http://localhost:3000"]

    # Database
    database_url: str = "sqlite+aiosqlite:///./docaudit.db"
    database_ssl_required: bool = False

    # Queue (memory = FastAPI BackgroundTasks; redis = ARQ worker)
    queue_backend: Literal["memory", "redis"] = "memory"
    redis_url: str = "redis://localhost:6379/0"

    # Storage (local = disk; s3 = MinIO / AWS S3 / Cloudflare R2)
    storage_backend: Literal["local", "s3"] = "local"
    local_storage_dir: str = "./storage"
    s3_endpoint_url: str = "http://localhost:9000"
    s3_access_key: str = "minioadmin"
    s3_secret_key: str = "minioadmin"
    s3_bucket_name: str = "docaudit-files"

    # AI Provider
    ai_provider: Literal["auto", "gemini", "mock"] = "auto"
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_fallback_model: str = "gemini-3.8-flash"

    # Business rules
    confidence_threshold: float = 0.85
    cnpj_lookup_enabled: bool = True

    # Auth & Multi-tenancy (set AUTH_REQUIRED=true in production for client isolation)
    auth_required: bool = False
    auth_secret_key: str = "dev-docaudit-secret-change-in-production"
    auth_token_expire_hours: int = 168  # 7 days

    @model_validator(mode="after")
    def adapt_for_vercel_serverless(self) -> "Settings":
        """Normalize Postgres URLs for asyncpg and adapt SQLite/disk paths for Vercel /tmp."""
        if self.database_url == "sqlite+aiosqlite:///./docaudit.db":
            env_pg = os.environ.get("POSTGRES_URL") or os.environ.get("POSTGRES_PRISMA_URL")
            if env_pg and env_pg.strip():
                self.database_url = env_pg.strip()

        url = self.database_url.strip()
        if url.startswith(("postgres://", "postgresql://", "postgresql+asyncpg://")):
            parts = urlsplit(url)
            query_params = dict(parse_qsl(parts.query))
            sslmode = query_params.get("sslmode", "").lower()
            host = (parts.hostname or "").lower()
            if sslmode != "disable" and host not in ("localhost", "127.0.0.1", "postgres", ""):
                self.database_ssl_required = True
            # Strip libpq query params (sslmode, channel_binding, etc.) unsupported by asyncpg
            self.database_url = urlunsplit(("postgresql+asyncpg", parts.netloc, parts.path, "", ""))

        if os.environ.get("VERCEL") == "1":
            if self.database_url == "sqlite+aiosqlite:///./docaudit.db":
                self.database_url = "sqlite+aiosqlite:////tmp/docaudit.db"
            if self.local_storage_dir == "./storage":
                self.local_storage_dir = "/tmp/docaudit-storage"
        return self

    @property
    def effective_ai_provider(self) -> Literal["gemini", "mock"]:
        if self.ai_provider == "mock":
            return "mock"
        if self.ai_provider == "gemini" and self.gemini_api_key:
            return "gemini"
        if self.ai_provider == "auto" and self.gemini_api_key:
            return "gemini"
        return "mock"


@lru_cache
def get_settings() -> Settings:
    return Settings()
