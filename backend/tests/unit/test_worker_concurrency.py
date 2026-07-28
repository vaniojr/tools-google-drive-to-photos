import asyncio
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from app.domain.entities import Job, User
from app.infrastructure.config.settings import Settings, get_settings
from app.infrastructure.database.models.job import JobModel
from app.infrastructure.database.repositories.job_repository import SqlAlchemyJobRepository
from app.infrastructure.database.repositories.user_repository import SqlAlchemyUserRepository
from app.worker.main import _claim_and_process_batch, _trigger_cooldown_if_rate_limited
from app.worker.photos_rate_limit_cooldown import (
    GOOGLE_RATE_LIMITED_ERROR_CODE,
    PhotosRateLimitCooldown,
)

pytestmark = pytest.mark.unit

NOW = datetime(2026, 1, 1, tzinfo=UTC)


class _UnusedPort:
    """Never called for an unrecognized job_type — the dispatch just logs
    a warning and moves on, so these stand in for oauth/drive/photos
    ports and temporary/export storage without implementing anything
    real."""


def _seed_pending_jobs(session_factory: sessionmaker[Session], *, count: int) -> None:
    session = session_factory()
    try:
        user_id = str(uuid.uuid4())
        SqlAlchemyUserRepository(session).create(
            User(
                id=user_id,
                google_subject=f"google-sub-{user_id}",
                email=f"{user_id}@example.com",
                display_name=None,
                profile_image_url=None,
                is_active=True,
                last_login_at=NOW,
                created_at=NOW,
                updated_at=NOW,
            )
        )
        repository = SqlAlchemyJobRepository(session)
        for _ in range(count):
            repository.create(
                Job(
                    id=str(uuid.uuid4()),
                    user_id=user_id,
                    job_type="no_op_test_job",
                    status="pending",
                    priority=0,
                    attempt_count=0,
                    max_attempts=5,
                    available_at=NOW,
                    created_at=NOW,
                    updated_at=NOW,
                )
            )
        session.commit()
    finally:
        session.close()


def _seed_pending_job(session_factory: sessionmaker[Session], *, job_type: str) -> None:
    session = session_factory()
    try:
        user_id = str(uuid.uuid4())
        SqlAlchemyUserRepository(session).create(
            User(
                id=user_id,
                google_subject=f"google-sub-{user_id}",
                email=f"{user_id}@example.com",
                display_name=None,
                profile_image_url=None,
                is_active=True,
                last_login_at=NOW,
                created_at=NOW,
                updated_at=NOW,
            )
        )
        SqlAlchemyJobRepository(session).create(
            Job(
                id=str(uuid.uuid4()),
                user_id=user_id,
                job_type=job_type,
                status="pending",
                priority=0,
                attempt_count=0,
                max_attempts=5,
                available_at=NOW,
                created_at=NOW,
                updated_at=NOW,
            )
        )
        session.commit()
    finally:
        session.close()


@pytest.fixture
def upload_concurrency_2(monkeypatch: pytest.MonkeyPatch) -> Iterator[Settings]:
    monkeypatch.setenv("UPLOAD_CONCURRENCY", "2")
    get_settings.cache_clear()
    yield get_settings()
    get_settings.cache_clear()


def test_claims_at_most_upload_concurrency_jobs_per_batch(
    session_factory: sessionmaker[Session], upload_concurrency_2: Settings
) -> None:
    _seed_pending_jobs(session_factory, count=3)

    processed = asyncio.run(
        _claim_and_process_batch(
            session_factory=session_factory,
            worker_id="worker-1",
            settings=upload_concurrency_2,
            oauth_port=_UnusedPort(),  # type: ignore[arg-type]
            drive_port=_UnusedPort(),  # type: ignore[arg-type]
            photos_port=_UnusedPort(),  # type: ignore[arg-type]
            temporary_storage=_UnusedPort(),  # type: ignore[arg-type]
            export_storage=_UnusedPort(),  # type: ignore[arg-type]
            token_encryption=_UnusedPort(),  # type: ignore[arg-type]
        )
    )

    assert processed == 2  # bounded by UPLOAD_CONCURRENCY, not the 3 available

    session = session_factory()
    try:
        remaining_pending = (
            session.execute(select(JobModel).where(JobModel.status == "pending")).scalars().all()
        )
        # The claimed two are leased (dispatch no-ops on the unknown type,
        # but the atomic claim itself already happened); the third is
        # still waiting for the next poll tick.
        assert len(remaining_pending) == 1
    finally:
        session.close()


def test_skips_photos_job_types_while_rate_limit_cooldown_is_active(
    session_factory: sessionmaker[Session],
) -> None:
    """09-google-api.md SS62 (DEC-073): a `process_media_item` job must
    stay untouched while the cooldown is active, so the worker does not
    keep hammering an already-rate-limited Photos API — but an unrelated
    job type (Drive cleanup, inventory, ...) must still be claimed and
    processed normally in the same batch."""
    _seed_pending_job(session_factory, job_type="process_media_item")
    _seed_pending_job(session_factory, job_type="no_op_test_job")
    cooldown = PhotosRateLimitCooldown()
    # Triggered off real wall-clock time (not the fixed `NOW` used for
    # seeding, which is in the past) so it is still active when
    # `_claim_and_process_batch` reads `datetime.now(UTC)` internally.
    cooldown.trigger(now=datetime.now(UTC), cooldown_seconds=300)

    processed = asyncio.run(
        _claim_and_process_batch(
            session_factory=session_factory,
            worker_id="worker-1",
            settings=get_settings(),
            oauth_port=_UnusedPort(),  # type: ignore[arg-type]
            drive_port=_UnusedPort(),  # type: ignore[arg-type]
            photos_port=_UnusedPort(),  # type: ignore[arg-type]
            temporary_storage=_UnusedPort(),  # type: ignore[arg-type]
            export_storage=_UnusedPort(),  # type: ignore[arg-type]
            token_encryption=_UnusedPort(),  # type: ignore[arg-type]
            photos_rate_limit_cooldown=cooldown,
        )
    )

    assert processed == 1  # only the no_op job — process_media_item stayed excluded

    session = session_factory()
    try:
        jobs_by_type = {
            job.job_type: job.status for job in session.execute(select(JobModel)).scalars().all()
        }
        assert jobs_by_type["process_media_item"] == "pending"
        assert jobs_by_type["no_op_test_job"] == "leased"
    finally:
        session.close()


def _finished_job(*, job_type: str, status: str, last_error_code: str | None) -> Job:
    return Job(
        id=str(uuid.uuid4()),
        user_id=str(uuid.uuid4()),
        job_type=job_type,
        status=status,
        priority=0,
        attempt_count=1,
        max_attempts=5,
        available_at=NOW,
        last_error_code=last_error_code,
        created_at=NOW,
        updated_at=NOW,
    )


def test_trigger_cooldown_activates_on_a_rate_limited_photos_job() -> None:
    cooldown = PhotosRateLimitCooldown()
    job = _finished_job(
        job_type="process_media_item",
        status="retry_scheduled",
        last_error_code=GOOGLE_RATE_LIMITED_ERROR_CODE,
    )

    _trigger_cooldown_if_rate_limited(
        [job], worker_id="worker-1", cooldown=cooldown, settings=get_settings()
    )

    assert cooldown.is_active(datetime.now(UTC)) is True


def test_trigger_cooldown_ignores_a_non_rate_limit_failure() -> None:
    cooldown = PhotosRateLimitCooldown()
    job = _finished_job(
        job_type="process_media_item",
        status="failed",
        last_error_code="PHOTOS_MEDIA_ITEM_CREATE_FAILED",
    )

    _trigger_cooldown_if_rate_limited(
        [job], worker_id="worker-1", cooldown=cooldown, settings=get_settings()
    )

    assert cooldown.is_active(datetime.now(UTC)) is False


def test_trigger_cooldown_ignores_a_job_that_ultimately_succeeded() -> None:
    """A job that succeeds on a later attempt keeps the earlier attempt's
    `last_error_code` (09-google-api.md SS62, DEC-073) — `status` must
    rule this out as a fresh failure."""
    cooldown = PhotosRateLimitCooldown()
    job = _finished_job(
        job_type="process_media_item",
        status="completed",
        last_error_code=GOOGLE_RATE_LIMITED_ERROR_CODE,
    )

    _trigger_cooldown_if_rate_limited(
        [job], worker_id="worker-1", cooldown=cooldown, settings=get_settings()
    )

    assert cooldown.is_active(datetime.now(UTC)) is False


def test_trigger_cooldown_ignores_a_rate_limited_non_photos_job_type() -> None:
    cooldown = PhotosRateLimitCooldown()
    job = _finished_job(
        job_type="cleanup_drive_item",
        status="failed",
        last_error_code=GOOGLE_RATE_LIMITED_ERROR_CODE,
    )

    _trigger_cooldown_if_rate_limited(
        [job], worker_id="worker-1", cooldown=cooldown, settings=get_settings()
    )

    assert cooldown.is_active(datetime.now(UTC)) is False
