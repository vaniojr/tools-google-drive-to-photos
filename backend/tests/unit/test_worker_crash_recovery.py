import asyncio
import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy.orm import Session, sessionmaker

import app.worker.main as worker_main
from app.domain.entities import Job, User
from app.infrastructure.config.settings import get_settings
from app.infrastructure.database.repositories.job_repository import SqlAlchemyJobRepository
from app.infrastructure.database.repositories.user_repository import SqlAlchemyUserRepository
from app.worker.main import _claim_and_process_batch

pytestmark = pytest.mark.unit

NOW = datetime(2026, 1, 1, tzinfo=UTC)


class _UnusedPort:
    """Never actually called — `_process_inventory_job` is monkeypatched
    to raise before it would touch any of these."""


def _seed_pending_job(
    session_factory: sessionmaker[Session], *, job_type: str, attempt_count: int = 0
) -> str:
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
        job = Job(
            id=str(uuid.uuid4()),
            user_id=user_id,
            job_type=job_type,
            status="pending",
            priority=0,
            attempt_count=attempt_count,
            max_attempts=5,
            available_at=NOW,
            created_at=NOW,
            updated_at=NOW,
        )
        SqlAlchemyJobRepository(session).create(job)
        session.commit()
        return job.id
    finally:
        session.close()


async def _raise_operational_error(**_kwargs: object) -> None:
    raise RuntimeError("database is locked")


def test_a_job_that_crashes_with_an_unexpected_error_is_scheduled_for_retry_not_a_worker_crash(
    session_factory: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Regression test: a raw, non-ApplicationError exception during job
    processing (e.g. a real `sqlite3.OperationalError("database is
    locked")` under concurrent real-account inventory) must never
    propagate out of `_claim_and_process_batch` — that would crash the
    entire worker process, including any other job running concurrently
    via `asyncio.gather`. It must instead be recovered as an ordinary
    retryable job failure."""
    monkeypatch.setattr(worker_main, "_process_inventory_job", _raise_operational_error)
    job_id = _seed_pending_job(session_factory, job_type="inventory_migration")

    # Must not raise — this is the crash this test guards against.
    asyncio.run(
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
        )
    )

    session = session_factory()
    try:
        stored_job = SqlAlchemyJobRepository(session).get_by_id(job_id)
    finally:
        session.close()
    assert stored_job is not None
    assert stored_job.status == "retry_scheduled"
    assert stored_job.last_error_code == "WORKER_UNEXPECTED_ERROR"
    assert stored_job.locked_by is None  # lease released, claimable again


def test_a_crashed_job_with_no_attempts_left_is_marked_failed_not_retried_forever(
    session_factory: sessionmaker[Session], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(worker_main, "_process_inventory_job", _raise_operational_error)
    job_id = _seed_pending_job(session_factory, job_type="inventory_migration", attempt_count=4)

    asyncio.run(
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
        )
    )

    session = session_factory()
    try:
        stored_job = SqlAlchemyJobRepository(session).get_by_id(job_id)
    finally:
        session.close()
    assert stored_job is not None
    assert stored_job.status == "failed"
    assert stored_job.last_error_code == "WORKER_UNEXPECTED_ERROR"
