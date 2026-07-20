from datetime import datetime, timedelta


class FakeClock:
    """Controllable clock for time-dependent tests (08-testes.md SS41) —
    advance it explicitly instead of sleeping or patching `datetime`."""

    def __init__(self, now: datetime) -> None:
        self._now = now

    def now(self) -> datetime:
        return self._now

    def advance(self, delta: timedelta) -> None:
        self._now += delta
