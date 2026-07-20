import logging
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.albums import router as albums_router
from app.api.auth import router as auth_router
from app.api.correlation import correlation_id_middleware
from app.api.dashboard import router as dashboard_router
from app.api.drive import router as drive_router
from app.api.health import router as health_router
from app.api.migrations import router as migrations_router
from app.infrastructure.config.settings import get_settings
from app.infrastructure.database.session import create_session_factory, create_sqlite_engine
from app.infrastructure.exceptions.handlers import register_exception_handlers
from app.infrastructure.logging.config import configure_logging
from app.infrastructure.security.token_encryption import TokenEncryptionService
from app.integrations.google.drive_adapter import GoogleDriveAdapter
from app.integrations.google.oauth_adapter import GoogleOAuthAdapter
from app.integrations.google.photos_adapter import GooglePhotosAdapter

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    settings = get_settings()
    configure_logging(settings)

    engine = create_sqlite_engine(settings)
    app.state.engine = engine
    app.state.session_factory = create_session_factory(engine)

    app.state.token_encryption = TokenEncryptionService(settings.token_encryption_key)

    # Distinct connect/read/write timeouts (09-google-api.md SS66): most
    # backend-side calls are quick listings, but keeping them consistent
    # with the worker's client avoids a second timeout policy to reason
    # about.
    timeout = httpx.Timeout(
        connect=settings.google_connect_timeout_seconds,
        read=settings.google_read_timeout_seconds,
        write=settings.google_upload_timeout_seconds,
        pool=settings.google_connect_timeout_seconds,
    )
    http_client = httpx.AsyncClient(timeout=timeout)
    app.state.google_http_client = http_client
    app.state.google_oauth_port = GoogleOAuthAdapter(
        client_id=settings.google_client_id,
        client_secret=settings.google_client_secret,
        http_client=http_client,
    )
    app.state.google_drive_port = GoogleDriveAdapter(http_client=http_client)
    app.state.google_photos_port = GooglePhotosAdapter(http_client=http_client)

    logger.info("backend_startup", extra={"app_env": settings.app_env})
    try:
        yield
    finally:
        logger.info("backend_shutdown")
        await http_client.aclose()
        engine.dispose()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(title=settings.app_name, lifespan=lifespan)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_url],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.middleware("http")(correlation_id_middleware)

    register_exception_handlers(app)
    app.include_router(health_router)
    app.include_router(auth_router)
    app.include_router(drive_router)
    app.include_router(migrations_router)
    app.include_router(albums_router)
    app.include_router(dashboard_router)

    return app


app = create_app()
