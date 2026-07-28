import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.orm import Session, sessionmaker

from app.domain.entities import Job, Migration, User
from app.infrastructure.database.repositories.job_repository import SqlAlchemyJobRepository
from app.infrastructure.database.repositories.migration_repository import (
    SqlAlchemyMigrationRepository,
)
from app.infrastructure.database.repositories.user_repository import SqlAlchemyUserRepository

pytestmark = pytest.mark.unit

NOW = datetime(2026, 1, 1, tzinfo=UTC)


def _seed_user(db_session: Session) -> str:
    user_id = str(uuid.uuid4())
    SqlAlchemyUserRepository(db_session).create(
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
    return user_id


def _make_job(
    user_id: str,
    *,
    job_type: str = "inventory_migration",
    status: str = "pending",
    priority: int = 0,
    available_at: datetime = NOW,
    lease_expires_at: datetime | None = None,
    locked_by: str | None = None,
    attempt_count: int = 0,
    max_attempts: int = 5,
    migration_id: str | None = None,
) -> Job:
    return Job(
        id=str(uuid.uuid4()),
        user_id=user_id,
        job_type=job_type,
        status=status,
        priority=priority,
        attempt_count=attempt_count,
        max_attempts=max_attempts,
        available_at=available_at,
        locked_by=locked_by,
        lease_expires_at=lease_expires_at,
        migration_id=migration_id,
        created_at=NOW,
        updated_at=NOW,
    )


def _seed_migration(db_session: Session, user_id: str, *, status: str) -> str:
    migration = Migration(
        id=str(uuid.uuid4()),
        user_id=user_id,
        status=status,
        requested_folder_count=1,
        total_folder_count=1,
        total_file_count=0,
        supported_file_count=0,
        unsupported_file_count=0,
        completed_file_count=0,
        failed_file_count=0,
        cleanup_failed_count=0,
        total_bytes=0,
        processed_bytes=0,
        is_cleanup_enabled=True,
        created_at=NOW,
        updated_at=NOW,
    )
    SqlAlchemyMigrationRepository(db_session).create(migration)
    return migration.id


def test_claim_next_claims_the_oldest_available_pending_job(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    repo = SqlAlchemyJobRepository(db_session)
    older = _make_job(user_id, available_at=NOW - timedelta(minutes=5))
    newer = _make_job(user_id, available_at=NOW)
    repo.create(older)
    repo.create(newer)
    db_session.commit()

    claimed = repo.claim_next(worker_id="worker-1", now=NOW, lease_seconds=120)

    assert claimed is not None
    assert claimed.id == older.id
    assert claimed.status == "leased"
    assert claimed.locked_by == "worker-1"
    assert claimed.attempt_count == 1


def test_claim_next_prefers_higher_priority_over_older_availability(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    repo = SqlAlchemyJobRepository(db_session)
    older_low_priority = _make_job(user_id, available_at=NOW - timedelta(minutes=5), priority=0)
    newer_high_priority = _make_job(user_id, available_at=NOW, priority=10)
    repo.create(older_low_priority)
    repo.create(newer_high_priority)
    db_session.commit()

    claimed = repo.claim_next(worker_id="worker-1", now=NOW, lease_seconds=120)

    assert claimed is not None
    assert claimed.id == newer_high_priority.id


def test_claim_next_skips_excluded_job_types(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    repo = SqlAlchemyJobRepository(db_session)
    repo.create(_make_job(user_id, job_type="create_album", priority=10))
    cleanup = _make_job(user_id, job_type="cleanup_drive_item")
    repo.create(cleanup)
    db_session.commit()

    claimed = repo.claim_next(
        worker_id="worker-1",
        now=NOW,
        lease_seconds=120,
        excluded_job_types=frozenset({"process_media_item", "create_album"}),
    )

    assert claimed is not None
    assert claimed.id == cleanup.id


def test_claim_next_returns_none_when_only_excluded_types_are_available(
    db_session: Session,
) -> None:
    user_id = _seed_user(db_session)
    repo = SqlAlchemyJobRepository(db_session)
    repo.create(_make_job(user_id, job_type="process_media_item"))
    db_session.commit()

    claimed = repo.claim_next(
        worker_id="worker-1",
        now=NOW,
        lease_seconds=120,
        excluded_job_types=frozenset({"process_media_item", "create_album"}),
    )

    assert claimed is None


def test_claim_next_ignores_a_job_not_yet_available(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    repo = SqlAlchemyJobRepository(db_session)
    repo.create(_make_job(user_id, available_at=NOW + timedelta(minutes=5)))
    db_session.commit()

    claimed = repo.claim_next(worker_id="worker-1", now=NOW, lease_seconds=120)

    assert claimed is None


def test_claim_next_reclaims_a_job_whose_lease_expired(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    repo = SqlAlchemyJobRepository(db_session)
    stale = _make_job(
        user_id,
        status="leased",
        locked_by="crashed-worker",
        lease_expires_at=NOW - timedelta(seconds=1),
        attempt_count=1,
    )
    repo.create(stale)
    db_session.commit()

    claimed = repo.claim_next(worker_id="worker-2", now=NOW, lease_seconds=120)

    assert claimed is not None
    assert claimed.id == stale.id
    assert claimed.locked_by == "worker-2"
    assert claimed.attempt_count == 2


def test_claim_next_does_not_reclaim_a_job_with_a_still_valid_lease(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    repo = SqlAlchemyJobRepository(db_session)
    repo.create(
        _make_job(
            user_id,
            status="leased",
            locked_by="active-worker",
            lease_expires_at=NOW + timedelta(seconds=60),
        )
    )
    db_session.commit()

    claimed = repo.claim_next(worker_id="worker-2", now=NOW, lease_seconds=120)

    assert claimed is None


@pytest.mark.parametrize("terminal_status", ["completed", "cancelled", "failed"])
def test_claim_next_never_claims_a_terminal_job(db_session: Session, terminal_status: str) -> None:
    """`"failed"` is a Phase 8 regression case (DEC-066): a job that
    exhausted its automatic retries must never be silently reclaimed and
    reprocessed again — that would defeat `max_attempts` entirely. Before
    this fix, `_TERMINAL_STATUSES` omitted `"failed"`, and `record_failure`
    always clears `lease_expires_at`, so an exhausted job stayed eligible
    forever."""
    user_id = _seed_user(db_session)
    repo = SqlAlchemyJobRepository(db_session)
    repo.create(_make_job(user_id, status=terminal_status))
    db_session.commit()

    claimed = repo.claim_next(worker_id="worker-1", now=NOW, lease_seconds=120)

    assert claimed is None


def test_claim_next_never_claims_a_job_whose_migration_requested_cancellation(
    db_session: Session,
) -> None:
    user_id = _seed_user(db_session)
    migration_id = _seed_migration(db_session, user_id, status="cancellation_requested")
    repo = SqlAlchemyJobRepository(db_session)
    repo.create(_make_job(user_id, migration_id=migration_id))
    db_session.commit()

    claimed = repo.claim_next(worker_id="worker-1", now=NOW, lease_seconds=120)

    assert claimed is None


def test_claim_next_never_claims_a_job_whose_migration_is_already_cancelled(
    db_session: Session,
) -> None:
    user_id = _seed_user(db_session)
    migration_id = _seed_migration(db_session, user_id, status="cancelled")
    repo = SqlAlchemyJobRepository(db_session)
    repo.create(_make_job(user_id, migration_id=migration_id))
    db_session.commit()

    claimed = repo.claim_next(worker_id="worker-1", now=NOW, lease_seconds=120)

    assert claimed is None


def test_claim_next_still_claims_jobs_for_migrations_not_being_cancelled(
    db_session: Session,
) -> None:
    user_id = _seed_user(db_session)
    migration_id = _seed_migration(db_session, user_id, status="running")
    repo = SqlAlchemyJobRepository(db_session)
    repo.create(_make_job(user_id, migration_id=migration_id))
    db_session.commit()

    claimed = repo.claim_next(worker_id="worker-1", now=NOW, lease_seconds=120)

    assert claimed is not None


def test_claim_next_still_claims_jobs_with_no_migration(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    repo = SqlAlchemyJobRepository(db_session)
    repo.create(_make_job(user_id, migration_id=None))
    db_session.commit()

    claimed = repo.claim_next(worker_id="worker-1", now=NOW, lease_seconds=120)

    assert claimed is not None


def test_has_in_flight_jobs_for_migration_true_while_leased_or_running(
    db_session: Session,
) -> None:
    user_id = _seed_user(db_session)
    migration_id = _seed_migration(db_session, user_id, status="running")
    repo = SqlAlchemyJobRepository(db_session)
    repo.create(_make_job(user_id, migration_id=migration_id))
    db_session.commit()
    repo.claim_next(worker_id="worker-1", now=NOW, lease_seconds=120)

    assert repo.has_in_flight_jobs_for_migration(migration_id) is True


def test_has_in_flight_jobs_for_migration_false_for_only_pending_jobs(
    db_session: Session,
) -> None:
    """A `pending` job left un-claimed (because `claim_next` now excludes
    it once cancellation is requested) must not count as "in flight" —
    otherwise a cancellation-requested migration with only pending,
    never-to-run jobs left behind would never finalize to `cancelled`."""
    user_id = _seed_user(db_session)
    migration_id = _seed_migration(db_session, user_id, status="cancellation_requested")
    repo = SqlAlchemyJobRepository(db_session)
    repo.create(_make_job(user_id, migration_id=migration_id, status="pending"))
    db_session.commit()

    assert repo.has_in_flight_jobs_for_migration(migration_id) is False


def test_has_in_flight_jobs_for_migration_false_when_none_exist(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    migration_id = _seed_migration(db_session, user_id, status="running")
    db_session.commit()

    assert (
        SqlAlchemyJobRepository(db_session).has_in_flight_jobs_for_migration(migration_id) is False
    )


def test_only_one_of_two_concurrent_claim_attempts_succeeds(
    db_session: Session, session_factory: sessionmaker[Session]
) -> None:
    """08-testes.md SS17 "Concurrent Claim Test": two separate connections
    race for the same job; exactly one must win."""
    user_id = _seed_user(db_session)
    job = _make_job(user_id)
    SqlAlchemyJobRepository(db_session).create(job)
    db_session.commit()

    session_a = session_factory()
    session_b = session_factory()
    try:
        claimed_a = SqlAlchemyJobRepository(session_a).claim_next(
            worker_id="worker-a", now=NOW, lease_seconds=120
        )
        session_a.commit()
        claimed_b = SqlAlchemyJobRepository(session_b).claim_next(
            worker_id="worker-b", now=NOW, lease_seconds=120
        )
        session_b.commit()
    finally:
        session_a.close()
        session_b.close()

    results = [claimed_a, claimed_b]
    successful_claims = [result for result in results if result is not None]
    assert len(successful_claims) == 1
    assert successful_claims[0].locked_by in {"worker-a", "worker-b"}


def test_heartbeat_extends_the_lease_while_the_worker_still_holds_it(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    repo = SqlAlchemyJobRepository(db_session)
    repo.create(_make_job(user_id))
    db_session.commit()
    claimed = repo.claim_next(worker_id="worker-1", now=NOW, lease_seconds=120)
    assert claimed is not None

    accepted = repo.heartbeat(
        claimed.id, worker_id="worker-1", now=NOW + timedelta(seconds=30), lease_seconds=120
    )

    assert accepted is True
    refreshed = repo.get_by_id(claimed.id)
    assert refreshed is not None
    assert refreshed.lease_expires_at == NOW + timedelta(seconds=150)


def test_heartbeat_is_rejected_once_the_lease_belongs_to_someone_else(db_session: Session) -> None:
    user_id = _seed_user(db_session)
    repo = SqlAlchemyJobRepository(db_session)
    repo.create(_make_job(user_id))
    db_session.commit()
    claimed = repo.claim_next(worker_id="worker-1", now=NOW, lease_seconds=120)
    assert claimed is not None

    accepted = repo.heartbeat(
        claimed.id, worker_id="a-different-worker", now=NOW, lease_seconds=120
    )

    assert accepted is False


def test_persist_result_is_rejected_once_the_lease_belongs_to_someone_else(
    db_session: Session,
) -> None:
    user_id = _seed_user(db_session)
    repo = SqlAlchemyJobRepository(db_session)
    repo.create(_make_job(user_id))
    db_session.commit()
    claimed = repo.claim_next(worker_id="worker-1", now=NOW, lease_seconds=120)
    assert claimed is not None
    claimed.mark_completed(NOW)

    accepted = repo.persist_result(claimed, worker_id="a-different-worker")

    assert accepted is False
    stored = repo.get_by_id(claimed.id)
    assert stored is not None
    assert stored.status == "leased"  # unaffected by the rejected write
