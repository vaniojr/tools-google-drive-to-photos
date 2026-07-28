from datetime import datetime, timedelta

# 09-google-api.md SS62 (DEC-073): the job types whose processing calls
# GooglePhotosPort — a rate-limit observed on either one is evidence the
# *whole* Photos Library API quota (09-google-api.md SS59) is exhausted,
# not just this one item, since Google accounts uploads, listing, media
# creation and album operations against the same daily budget.
PHOTOS_JOB_TYPES = frozenset({"process_media_item", "create_album"})

# The application error code a 429 from either Photos adapter method is
# actually persisted with (09-google-api.md SS64's mapping table: "HTTP
# 429 | GOOGLE_RATE_LIMITED"). Every real raise site — `photos_adapter.py`,
# `drive_adapter.py`, and their fakes — passes this explicit `code=` to
# `RateLimitError`, which *overrides* the class's own `code = "RATE_LIMITED"`
# default (`ApplicationError.__init__`only keeps the default when `code`
# is omitted). Comparing a persisted `Job.last_error_code` against
# `RateLimitError.code` instead of this constant silently never matches.
GOOGLE_RATE_LIMITED_ERROR_CODE = "GOOGLE_RATE_LIMITED"


class PhotosRateLimitCooldown:
    """Tracks a worker-process-wide pause on claiming new Photos-API job
    types after Google rate-limits one of them (09-google-api.md SS62,
    DEC-073).

    This is deliberately *not* a per-call HTTP retry — DEC-072 already
    explains why `GooglePhotosAdapter.create_media_item` must never be
    transparently retried (DEC-058's Critical Ambiguity Window). This
    class only paces how often the worker *starts a new job attempt*; it
    never touches an in-flight call. `now` is always passed in rather
    than read internally, mirroring `compute_backoff_seconds` and the
    `Job` entity's own methods, so this stays pure and deterministic to
    test (08-testes.md principle 6).
    """

    def __init__(self) -> None:
        self._blocked_until: datetime | None = None

    def is_active(self, now: datetime) -> bool:
        return self._blocked_until is not None and now < self._blocked_until

    def trigger(self, *, now: datetime, cooldown_seconds: float) -> None:
        self._blocked_until = now + timedelta(seconds=cooldown_seconds)
