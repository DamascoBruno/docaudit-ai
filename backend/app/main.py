import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router as api_router
from app.core import database
from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    try:
        await database.init_db()
    except Exception as exc:
        logger.exception("Database initialization failed during lifespan startup")
        database._db_init_error = f"{type(exc).__name__}: {exc}"
    yield


app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    description="Plataforma de Extracao e Auditoria de Documentos com IA e Human-in-the-Loop",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router)
