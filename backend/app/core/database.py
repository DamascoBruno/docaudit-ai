import os
import ssl
from collections.abc import AsyncGenerator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase
from sqlalchemy.pool import NullPool

from app.core.config import get_settings


class Base(DeclarativeBase):
    pass


settings = get_settings()

_is_sqlite = settings.database_url.startswith("sqlite")
if _is_sqlite:
    connect_args: dict = {"check_same_thread": False}
    engine_kwargs: dict = {"echo": False, "connect_args": connect_args}
else:
    connect_args = {"statement_cache_size": 0, "timeout": 15}
    if settings.database_ssl_required:
        connect_args["ssl"] = ssl.create_default_context()
    engine_kwargs = {"echo": False, "connect_args": connect_args}
    if os.environ.get("VERCEL") == "1":
        engine_kwargs["poolclass"] = NullPool

engine = create_async_engine(settings.database_url, **engine_kwargs)
AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

_db_initialized = False
_db_init_error: str | None = None


def get_db_status() -> tuple[bool, str | None]:
    return _db_initialized, _db_init_error


async def init_db() -> None:
    global _db_initialized, _db_init_error
    # Import models so SQLAlchemy registers metadata before create_all
    from app.models import document  # noqa: F401

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
        if _is_sqlite:
            res = await conn.execute(text("PRAGMA table_info(documents)"))
            columns = {row[1] for row in res.fetchall()}
            if "file_data" not in columns:
                await conn.execute(text("ALTER TABLE documents ADD COLUMN file_data BLOB"))
            if "organization_id" not in columns:
                await conn.execute(
                    text("ALTER TABLE documents ADD COLUMN organization_id VARCHAR(36)")
                )
            if "client_name" not in columns:
                await conn.execute(
                    text("ALTER TABLE documents ADD COLUMN client_name VARCHAR(120)")
                )
        else:
            await conn.execute(
                text("ALTER TABLE documents ADD COLUMN IF NOT EXISTS file_data BYTEA")
            )
            await conn.execute(
                text("ALTER TABLE documents ADD COLUMN IF NOT EXISTS organization_id VARCHAR(36)")
            )
            await conn.execute(
                text("ALTER TABLE documents ADD COLUMN IF NOT EXISTS client_name VARCHAR(120)")
            )

    _db_initialized = True
    _db_init_error = None


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    if not _db_initialized:
        await init_db()
    async with AsyncSessionLocal() as session:
        yield session
