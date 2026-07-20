import json
import logging
import re
from datetime import UTC, datetime
from typing import Any

from app.infrastructure.logging.context import get_correlation_id, get_migration_id

_RESERVED_ATTRS = frozenset(logging.LogRecord("", 0, "", 0, "", (), None).__dict__.keys())

# Phase 10 hardening: callers are still responsible for never passing
# secrets into log calls (no call site does today — verified repo-wide),
# but a *future* code path could accidentally let one through, e.g. an
# httpx exception whose message embeds a request URL with a token query
# param. This is a defense-in-depth net over every log line, not a
# substitute for careful call sites, so it deliberately only pattern-matches
# well-known secret shapes rather than trying to guess arbitrary values.
_SENSITIVE_PATTERNS = [
    re.compile(r"ya29\.[\w\-.]+"),  # Google OAuth2 access token
    re.compile(r"1//[\w\-]+"),  # Google OAuth2 refresh token
    re.compile(r"(?i)\bbearer\s+[\w\-.]+"),  # Authorization: Bearer <token>
    re.compile(r"(?i)\b(access_token|refresh_token|client_secret|api_key|password)=[^&\s\"']+"),
]


def _redact(value: str) -> str:
    redacted = value
    for pattern in _SENSITIVE_PATTERNS:
        redacted = pattern.sub("[REDACTED]", redacted)
    return redacted


class JSONFormatter(logging.Formatter):
    """Structured JSON log formatter.

    Always emits timestamp, level and correlation_id/migration_id when
    available, per CLAUDE.md Logging Rules and 10-coding-standards.md SS19.
    Every string value (including the exception traceback) is passed
    through `_redact` as a defense-in-depth safety net — see the module
    docstring above `_SENSITIVE_PATTERNS`.
    """

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "correlation_id": get_correlation_id(),
            "migration_id": get_migration_id(),
        }

        for key, value in record.__dict__.items():
            if key not in _RESERVED_ATTRS and key not in payload:
                payload[key] = value

        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)

        for key, value in payload.items():
            if isinstance(value, str):
                payload[key] = _redact(value)

        return json.dumps(payload, default=str)
