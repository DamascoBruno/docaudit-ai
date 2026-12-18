import json
from functools import lru_cache
from typing import Literal

from pydantic import field_validator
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

    # Business rules
    confidence_threshold: float = 0.85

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
