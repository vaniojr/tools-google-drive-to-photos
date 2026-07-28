from datetime import datetime, timedelta
from typing import Any, cast

from sqlalchemy import CursorResult, exists, select, update
from sqlalchemy.orm import Session

from app.domain.entities import Job
from app.infrastructure.database.models.job import JobModel
from app.infrastructure.database.models.migration import MigrationModel

# "failed" is a permanent, exhausted-retries end state (07-roadmap.md
# Phase 8 "Retry exhaustion") — it must never be reclaimed by `claim_next`
# again on its own. Before this was added, a job that ran out of attempts
# still satisfied every eligibility condition below (its lease is always
# cleared on failure, terminal or not) and would be silently picked up and
# reprocessed on the very next poll, defeating `max_attempts` entirely.
# Phase 8's manual retry always creates a *new* Job row instead of
# reviving this one.
_TERMINAL_STATUSES = ("completed", "cancelled", "failed")
_CANCELLED_MIGRATION_STATUSES = ("cancellation_requested", "cancelled")
_IN_FLIGHT_JOB_STATUSES = ("leased", "running")


def _to_entity(model: JobModel) -> Job:
    return Job(
        id=model.id,
        user_id=model.user_id,
        job_type=model.job_type,
        status=model.status,
        priority=model.priority,
        attempt_count=model.attempt_count,
        max_attempts=model.max_attempts,
        available_at=model.available_at,
        migration_id=model.migration_id,
        migration_folder_id=model.migration_folder_id,
        migration_item_id=model.migration_item_id,
        payload=model.payload,
        locked_at=model.locked_at,
        locked_by=model.locked_by,
        lease_expires_at=model.lease_expires_at,
        last_heartbeat_at=model.last_heartbeat_at,
        last_error_code=model.last_error_code,
        last_error_message=model.last_error_message,
        started_at=model.started_at,
        completed_at=model.completed_at,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


class SqlAlchemyJobRepository:
    """SQLAlchemy-backed implementation of the JobRepository protocol.

    Claiming and result persistence use Core-level conditional `UPDATE`
    statements (not `session.get()` + mutate) specifically so the WHERE
    clause — not application code — is what decides whether a write wins,
    which is what makes claiming atomic under SQLite's single-writer
    serialization (10-coding-standards.md SS13.2).
    """

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, job_id: str) -> Job | None:
        model = self._session.get(JobModel, job_id)
        return _to_entity(model) if model else None

    def create(self, job: Job) -> None:
        self._session.add(
            JobModel(
                id=job.id,
                user_id=job.user_id,
                migration_id=job.migration_id,
                migration_folder_id=job.migration_folder_id,
                migration_item_id=job.migration_item_id,
                job_type=job.job_type,
                status=job.status,
                priority=job.priority,
                payload=job.payload,
                attempt_count=job.attempt_count,
                max_attempts=job.max_attempts,
                available_at=job.available_at,
                locked_at=job.locked_at,
                locked_by=job.locked_by,
                lease_expires_at=job.lease_expires_at,
                last_heartbeat_at=job.last_heartbeat_at,
                last_error_code=job.last_error_code,
                last_error_message=job.last_error_message,
                started_at=job.started_at,
                completed_at=job.completed_at,
                created_at=job.created_at,
                updated_at=job.updated_at,
            )
        )

    def claim_next(
        self,
        *,
        worker_id: str,
        now: datetime,
        lease_seconds: int,
        excluded_job_types: frozenset[str] | None = None,
    ) -> Job | None:
        # A migration that requested cancellation must never have new work
        # claimed on its behalf, whether that job was already pending
        # before the request or created afterward by an in-flight job's
        # own follow-up (07-roadmap.md Phase 8 "no new jobs are claimed").
        cancelled_migration_ids = select(MigrationModel.id).where(
            MigrationModel.status.in_(_CANCELLED_MIGRATION_STATUSES)
        )
        eligible = (
            JobModel.status.notin_(_TERMINAL_STATUSES)
            & (JobModel.available_at <= now)
            & (JobModel.lease_expires_at.is_(None) | (JobModel.lease_expires_at < now))
            & (
                JobModel.migration_id.is_(None)
                | JobModel.migration_id.notin_(cancelled_migration_ids)
            )
        )
        if excluded_job_types:
            eligible = eligible & JobModel.job_type.notin_(excluded_job_types)
        candidate = self._session.execute(
            select(
                JobModel.id,
                JobModel.user_id,
                JobModel.job_type,
                JobModel.priority,
                JobModel.attempt_count,
                JobModel.max_attempts,
                JobModel.available_at,
                JobModel.migration_id,
                JobModel.migration_folder_id,
                JobModel.migration_item_id,
                JobModel.payload,
                JobModel.last_error_code,
                JobModel.last_error_message,
                JobModel.started_at,
                JobModel.completed_at,
                JobModel.created_at,
            )
            .where(eligible)
            .order_by(JobModel.priority.desc(), JobModel.available_at.asc())
            .limit(1)
        ).one_or_none()
        if candidate is None:
            return None

        lease_expires_at = now + timedelta(seconds=lease_seconds)
        started_at = candidate.started_at or now
        new_attempt_count = candidate.attempt_count + 1
        result = cast(
            CursorResult[Any],
            self._session.execute(
                update(JobModel)
                .where(JobModel.id == candidate.id, eligible)
                .values(
                    status="leased",
                    locked_by=worker_id,
                    locked_at=now,
                    lease_expires_at=lease_expires_at,
                    last_heartbeat_at=now,
                    attempt_count=new_attempt_count,
                    started_at=started_at,
                    updated_at=now,
                )
            ),
        )
        if result.rowcount == 0:
            return None  # lost the race to another worker between SELECT and UPDATE

        return Job(
            id=candidate.id,
            user_id=candidate.user_id,
            job_type=candidate.job_type,
            status="leased",
            priority=candidate.priority,
            attempt_count=new_attempt_count,
            max_attempts=candidate.max_attempts,
            available_at=candidate.available_at,
            migration_id=candidate.migration_id,
            migration_folder_id=candidate.migration_folder_id,
            migration_item_id=candidate.migration_item_id,
            payload=candidate.payload,
            locked_at=now,
            locked_by=worker_id,
            lease_expires_at=lease_expires_at,
            last_heartbeat_at=now,
            last_error_code=candidate.last_error_code,
            last_error_message=candidate.last_error_message,
            started_at=started_at,
            completed_at=candidate.completed_at,
            created_at=candidate.created_at,
            updated_at=now,
        )

    def has_in_flight_jobs_for_migration(self, migration_id: str) -> bool:
        """True while any job for this migration is actively being worked
        on right now (`leased`/`running`) — used to decide whether a
        `cancellation_requested` migration may safely finalize to
        `cancelled` (07-roadmap.md Phase 8: "current atomic task finishes"
        before the migration is considered fully cancelled). Deliberately
        ignores `pending`/`retry_scheduled` jobs: once cancellation is
        requested, `claim_next` never lets those start anyway, so they are
        inert rather than "active" — waiting on them would leave the
        migration stuck in `cancellation_requested` forever."""
        return bool(
            self._session.execute(
                select(
                    exists().where(
                        JobModel.migration_id == migration_id,
                        JobModel.status.in_(_IN_FLIGHT_JOB_STATUSES),
                    )
                )
            ).scalar()
        )

    def heartbeat(self, job_id: str, *, worker_id: str, now: datetime, lease_seconds: int) -> bool:
        result = cast(
            CursorResult[Any],
            self._session.execute(
                update(JobModel)
                .where(JobModel.id == job_id, JobModel.locked_by == worker_id)
                .values(
                    last_heartbeat_at=now, lease_expires_at=now + timedelta(seconds=lease_seconds)
                )
            ),
        )
        return bool(result.rowcount > 0)

    def persist_result(self, job: Job, *, worker_id: str) -> bool:
        result = cast(
            CursorResult[Any],
            self._session.execute(
                update(JobModel)
                .where(JobModel.id == job.id, JobModel.locked_by == worker_id)
                .values(
                    status=job.status,
                    attempt_count=job.attempt_count,
                    available_at=job.available_at,
                    locked_at=job.locked_at,
                    locked_by=job.locked_by,
                    lease_expires_at=job.lease_expires_at,
                    last_heartbeat_at=job.last_heartbeat_at,
                    last_error_code=job.last_error_code,
                    last_error_message=job.last_error_message,
                    completed_at=job.completed_at,
                    updated_at=job.updated_at,
                )
            ),
        )
        return bool(result.rowcount > 0)
