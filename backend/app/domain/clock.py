from datetime import UTC, datetime
from typing import Protocol


class Clock(Protocol):
    """Injectable time source so time-dependent rules (session expiry, etc.)
    can be tested by advancing a fake clock instead of sleeping or patching
    `datetime` globally (08-testes.md SS41)."""

    def now(self) -> datetime: ...


class SystemClock:
    """Production clock: real UTC time."""

    def now(self) -> datetime:
        return datetime.now(UTC)
