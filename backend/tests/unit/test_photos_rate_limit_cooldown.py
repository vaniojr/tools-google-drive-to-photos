import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from app.domain.errors import RateLimitError
from app.integrations.google.fake_photos_adapter import FakeGooglePhotosAdapter
from app.worker.photos_rate_limit_cooldown import (
    GOOGLE_RATE_LIMITED_ERROR_CODE,
    PhotosRateLimitCooldown,
)

pytestmark = pytest.mark.unit

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def test_google_rate_limited_error_code_matches_what_the_photos_adapter_actually_raises() -> None:
    """Regression guard: `RateLimitError`'s class-level `code = "RATE_LIMITED"`
    (domain/errors.py) is never what ends up on a `Job.last_error_code` in
    practice — every real raise site passes an explicit `code=` override
    (09-google-api.md SS64). `GOOGLE_RATE_LIMITED_ERROR_CODE` must track
    whatever the adapter actually raises with, not the class default."""
    adapter = FakeGooglePhotosAdapter()
    adapter.simulate_rate_limit = True

    async def _call() -> None:
        await adapter.create_album(access_token="token", title="Test Album")

    with pytest.raises(RateLimitError) as excinfo:
        asyncio.run(_call())

    assert excinfo.value.code == GOOGLE_RATE_LIMITED_ERROR_CODE
    assert excinfo.value.code != RateLimitError.code  # documents the surprising override


def test_is_active_false_before_any_trigger() -> None:
    cooldown = PhotosRateLimitCooldown()

    assert cooldown.is_active(NOW) is False


def test_trigger_makes_cooldown_active_for_the_configured_duration() -> None:
    cooldown = PhotosRateLimitCooldown()

    cooldown.trigger(now=NOW, cooldown_seconds=300)

    assert cooldown.is_active(NOW) is True
    assert cooldown.is_active(NOW + timedelta(seconds=299)) is True


def test_is_active_false_once_the_cooldown_window_has_elapsed() -> None:
    cooldown = PhotosRateLimitCooldown()
    cooldown.trigger(now=NOW, cooldown_seconds=300)

    assert cooldown.is_active(NOW + timedelta(seconds=300)) is False


def test_a_second_trigger_extends_the_cooldown_from_its_own_now() -> None:
    cooldown = PhotosRateLimitCooldown()
    cooldown.trigger(now=NOW, cooldown_seconds=300)
    later = NOW + timedelta(seconds=250)

    cooldown.trigger(now=later, cooldown_seconds=300)

    assert cooldown.is_active(later + timedelta(seconds=299)) is True
    assert cooldown.is_active(later + timedelta(seconds=300)) is False
