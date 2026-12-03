"""Application lifecycle management (startup and graceful shutdown)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.database.session import dispose_db, init_db


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    logger = configure_logging(settings.LOG_LEVEL, settings.logs_dir)
    logger.info("Starting %s v%s (%s)", settings.APP_NAME, settings.APP_VERSION, settings.APP_ENV)
    init_db()
    logger.info("Database initialised at %s", settings.resolved_database_path)
    try:
        yield
    finally:
        logger.info("Shutting down %s", settings.APP_NAME)
        dispose_db()
