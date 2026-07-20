import pytest

from app.domain.retry_policy import compute_backoff_seconds

pytestmark = pytest.mark.unit


def test_backoff_grows_exponentially_with_attempt_count() -> None:
    first = compute_backoff_seconds(0, jitter=0.0)
    second = compute_backoff_seconds(1, jitter=0.0)
    third = compute_backoff_seconds(2, jitter=0.0)

    assert first < second < third


def test_backoff_is_capped_at_max_seconds() -> None:
    delay = compute_backoff_seconds(20, jitter=0.0, max_seconds=60.0)

    assert delay == 60.0


def test_jitter_is_added_on_top_of_the_exponential_delay() -> None:
    without_jitter = compute_backoff_seconds(1, jitter=0.0)
    with_jitter = compute_backoff_seconds(1, jitter=0.5)

    assert with_jitter == pytest.approx(without_jitter + 0.5)
