from datetime import UTC, datetime
from typing import Any

from sqlalchemy import DateTime
from sqlalchemy.engine import Dialect
from sqlalchemy.types import TypeDecorator


class UTCDateTime(TypeDecorator[datetime]):
    """A DateTime that is always timezone-aware UTC on the Python side.

    SQLite has no real timezone-aware storage: a naive datetime comes back
    from a fresh read even when a timezone-aware UTC value was written,
    because each read opens a new connection/session with no memory of what
    was written earlier in the process. This type re-attaches UTC on load so
    every value read from the database is safe to compare or subtract
    against `datetime.now(UTC)` (05-modelo-dados.md SS6).
    """

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("UTCDateTime requires timezone-aware datetimes; got a naive value.")
        return value.astimezone(UTC).replace(tzinfo=None)

    def process_result_value(self, value: Any, dialect: Dialect) -> datetime | None:
        if value is None:
            return None
        assert isinstance(value, datetime)
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)
