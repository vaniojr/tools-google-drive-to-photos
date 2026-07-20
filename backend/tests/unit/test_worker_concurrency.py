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
from app.worker.main import _claim_and_process_batch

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
