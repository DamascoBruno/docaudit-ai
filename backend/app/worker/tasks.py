from typing import ClassVar

from arq.connections import RedisSettings, create_pool

from app.core.config import get_settings
from app.core.database import init_db
from app.services.processor import process_document_pipeline


async def process_document_job(ctx: dict, document_id: str) -> None:
    """ARQ background job executed by the Redis worker container."""
    await process_document_pipeline(document_id)


async def startup(ctx: dict) -> None:
    await init_db()


def get_redis_settings() -> RedisSettings:
    return RedisSettings.from_dsn(get_settings().redis_url)


async def enqueue_document_redis(document_id: str) -> None:
    pool = await create_pool(get_redis_settings())
    try:
        await pool.enqueue_job("process_document_job", document_id)
    finally:
        await pool.aclose()


class WorkerSettings:
    functions: ClassVar[list] = [process_document_job]
    on_startup = startup
    redis_settings = get_redis_settings()
    max_tries = 3
    job_timeout = 120
