import logging
import uuid

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.domain.errors import ApplicationError
from app.infrastructure.logging.context import get_correlation_id

logger = logging.getLogger(__name__)


def _error_body(code: str, message: str) -> dict[str, dict[str, str]]:
    return {
        "error": {
            "code": code,
            "message": message,
            "correlationId": get_correlation_id() or str(uuid.uuid4()),
        }
    }


def register_exception_handlers(app: FastAPI) -> None:
    """Register handlers that convert exceptions into the response shape
    defined in 10-coding-standards.md SS8.6, and ensure nothing is swallowed
    silently (CLAUDE.md Error Handling rules)."""

    @app.exception_handler(ApplicationError)
    async def handle_application_error(request: Request, exc: ApplicationError) -> JSONResponse:
        logger.warning(
            "application_error",
            extra={"error_code": exc.code, "path": request.url.path},
        )
        return JSONResponse(status_code=exc.http_status, content=_error_body(exc.code, exc.message))

    @app.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        logger.error(
            "unhandled_exception",
            exc_info=exc,
            extra={"path": request.url.path},
        )
        return JSONResponse(
            status_code=500,
            content=_error_body("UNKNOWN_ERROR", "An unexpected error occurred."),
        )
