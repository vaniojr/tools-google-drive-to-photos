import uuid
from datetime import datetime

from app.domain.clock import Clock
from app.domain.entities import AuditEvent, Migration
from app.domain.errors import ConflictError, NotFoundError
from app.domain.repositories import AuditEventRepository, JobRepository, MigrationRepository


class CancelMigrationUseCase:
    """Cancels a migration (06-fluxos.md SS10/SS22).

    Before confirmation, nothing destructive has happened yet, so this is
    a plain, immediate status change — no Drive/Photos call, no job
    coordination. Once execution has started (`queued`/`running`),
    cancellation instead requests it (07-roadmap.md Phase 8): the worker's
    `claim_next` stops claiming any further work for this migration the
    instant `cancellation_requested` is set, and any job already in
    flight is left to finish its current atomic step rather than being
    aborted mid-way (06-fluxos.md SS22 "Current atomic task finishes").
    If nothing was in flight at the moment of the request, the migration
    finalizes to `cancelled` immediately here; otherwise the worker does
    it once the last in-flight job completes
    (`JobRepository.has_in_flight_jobs_for_migration`).
    """

    def __init__(
        self,
        *,
        migration_repository: MigrationRepository,
        job_repository: JobRepository,
        audit_event_repository: AuditEventRepository,
        clock: Clock,
    ) -> None:
        self._migrations = migration_repository
        self._jobs = job_repository
        self._audit_events = audit_event_repository
        self._clock = clock

    def execute(self, *, migration_id: str, user_id: str) -> Migration:
        migration = self._migrations.get_by_id_for_user(migration_id, user_id)
        if migration is None:
            raise NotFoundError(
                f"Migration {migration_id} does not exist.", code="MIGRATION_NOT_FOUND"
            )

        now = self._clock.now()
        if migration.can_be_cancelled():
            migration.cancel(now)
            self._migrations.update(migration)
            self._append_cancel_requested_event(migration, now=now)
            return migration

        if migration.can_request_cancellation():
            migration.request_cancellation(now)
            self._migrations.update(migration)
            self._append_cancel_requested_event(migration, now=now)
            if not self._jobs.has_in_flight_jobs_for_migration(migration.id):
                migration.cancel(now)
                self._migrations.update(migration)
            return migration

        raise ConflictError(
            "This migration can no longer be cancelled.", code="MIGRATION_NOT_CANCELLABLE"
        )

    def _append_cancel_requested_event(self, migration: Migration, *, now: datetime) -> None:
        self._audit_events.append(
            AuditEvent(
                id=str(uuid.uuid4()),
                event_type="migration_cancel_requested",
                created_at=now,
                user_id=migration.user_id,
                migration_id=migration.id,
            )
        )
