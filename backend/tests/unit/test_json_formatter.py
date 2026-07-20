import json
import logging

import pytest

from app.infrastructure.logging.context import correlation_id_var, migration_id_var
from app.infrastructure.logging.formatter import JSONFormatter

pytestmark = pytest.mark.unit


def _make_record(exc_info: object = None, **kwargs: object) -> logging.LogRecord:
    return logging.LogRecord(
        name="app.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="something happened",
        args=(),
        exc_info=exc_info,  # type: ignore[arg-type]
        **kwargs,  # type: ignore[arg-type]
    )


def test_formats_required_fields_as_json() -> None:
    payload = json.loads(JSONFormatter().format(_make_record()))

    assert payload["level"] == "INFO"
    assert payload["logger"] == "app.test"
    assert payload["message"] == "something happened"
    assert "timestamp" in payload


def test_includes_correlation_and_migration_id_when_set() -> None:
    correlation_token = correlation_id_var.set("corr-123")
    migration_token = migration_id_var.set("mig-456")
    try:
        payload = json.loads(JSONFormatter().format(_make_record()))
    finally:
        correlation_id_var.reset(correlation_token)
        migration_id_var.reset(migration_token)

    assert payload["correlation_id"] == "corr-123"
    assert payload["migration_id"] == "mig-456"


def test_correlation_and_migration_id_are_null_by_default() -> None:
    payload = json.loads(JSONFormatter().format(_make_record()))

    assert payload["correlation_id"] is None
    assert payload["migration_id"] is None


def test_includes_extra_fields_without_duplicating_reserved_ones() -> None:
    record = _make_record()
    record.error_code = "SOMETHING_FAILED"

    payload = json.loads(JSONFormatter().format(record))

    assert payload["error_code"] == "SOMETHING_FAILED"


def test_includes_exception_traceback_when_present() -> None:
    try:
        raise ValueError("boom")
    except ValueError:
        import sys

        record = _make_record(exc_info=sys.exc_info())

    payload = json.loads(JSONFormatter().format(record))

    assert "ValueError: boom" in payload["exception"]


@pytest.mark.parametrize(
    "raw_message",
    [
        "token was ya29.a0AfH6SMBx1234567890abcdefg",
        "refresh token 1//0abcdefghijklmnop",
        "Authorization: Bearer abc123.def456-ghi789",
        "request failed for url?access_token=super-secret-value&other=1",
        "client_secret=GOCSPX-abc123def456 rejected",
    ],
)
def test_redacts_known_secret_shapes_from_the_message(raw_message: str) -> None:
    record = _make_record()
    record.msg = raw_message

    payload = json.loads(JSONFormatter().format(record))

    assert "[REDACTED]" in payload["message"]
    assert "ya29." not in payload["message"]
    assert "1//0abcdefghijklmnop" not in payload["message"]
    assert "abc123.def456-ghi789" not in payload["message"]
    assert "super-secret-value" not in payload["message"]
    assert "GOCSPX-abc123def456" not in payload["message"]


def test_redacts_secrets_embedded_in_the_exception_traceback() -> None:
    try:
        raise ValueError("failed calling https://example.com/x?access_token=super-secret-value")
    except ValueError:
        import sys

        record = _make_record(exc_info=sys.exc_info())

    payload = json.loads(JSONFormatter().format(record))

    assert "super-secret-value" not in payload["exception"]
    assert "[REDACTED]" in payload["exception"]


def test_redacts_secrets_in_extra_fields_too() -> None:
    record = _make_record()
    record.detail = "Authorization: Bearer abc123.def456"

    payload = json.loads(JSONFormatter().format(record))

    assert payload["detail"] == "Authorization: [REDACTED]"
