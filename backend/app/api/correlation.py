import uuid
from collections.abc import Awaitable, Callable

from fastapi import Request, Response

from app.infrastructure.logging.context import correlation_id_var

CORRELATION_ID_HEADER = "X-Correlation-Id"


async def correlation_id_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Assign a correlation ID to every request and echo it back in the response.

    A client-supplied X-Correlation-Id is honored so a single ID can be traced
    across frontend, backend and worker logs (10-coding-standards.md SS20).
    """
    correlation_id = request.headers.get(CORRELATION_ID_HEADER) or str(uuid.uuid4())
    token = correlation_id_var.set(correlation_id)
    try:
        response = await call_next(request)
    finally:
        correlation_id_var.reset(token)
    response.headers[CORRELATION_ID_HEADER] = correlation_id
    return response
