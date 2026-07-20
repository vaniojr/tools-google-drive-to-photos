import logging
import random
import uuid
from collections.abc import Callable

from app.application.use_cases.cleanup_drive_item import CleanupDriveItemUseCase
from app.application.use_cases.recalculate_upload_progress import RecalculateUploadProgressUseCase
from app.domain.clock import Clock
from app.domain.entities import AuditEvent, Job
from app.domain.errors import ApplicationError
from app.domain.repositories import AuditEventRepository, JobRepository, MigrationItemRepository
from app.domain.retry_policy import compute_backoff_seconds

logger = logging.getLogger(__name__)


class ProcessCleanupDriveItemJobUseCase:
    """Runs one already-claimed `cleanup_drive_item` job to completion and
    records the outcome (10-coding-standards.md SS13), mirroring
    `ProcessMediaItemJobUseCase`'s lease-aware retry/backoff handling.
    Automatic retry only (DEC-056-style scope decision for Phase 7) — the
    job's own `attempt_count`/`max_attempts`/backoff is the only retry
    mechanism this phase provides; a manual "retry cleanup" action is
    Phase 8's job.
    """

    def __init__(
        self,
        *,
        job_repository: JobRepository,
        migration_item_repository: MigrationItemRepository,
        audit_event_repository: AuditEventRepository,
        cleanup_drive_item_use_case: CleanupDriveItemUseCase,
        recalculate_progress_use_case: RecalculateUploadProgressUseCase,
        clock: Clock,
    ) -> None:
        self._jobs = job_repository
        self._migration_items = migration_item_repository
        self._audit_events = audit_event_repository
        self._cleanup_drive_item = cleanup_drive_item_use_case
        self._recalculate_progress = recalculate_progress_use_case
        self._clock = clock

    async def execute(
        self, job: Job, *, worker_id: str, on_checkpoint: Callable[[], None] | None = None
    ) -> None:
        """`on_checkpoint` (the worker passes `session.commit`) is called
        right after the job is marked running, releasing SQLite's write
        lock before the Drive network work begins (see
        `ProcessMediaItemJobUseCase`'s own docstring for the full
        reasoning)."""
        job.mark_running(self._clock.now())
        if not self._jobs.persist_result(job, worker_id=worker_id):
            self._log_lease_lost(job)
            return
        if on_checkpoint is not None:
            on_checkpoint()

        migration_item_id = job.migration_item_id
        if migration_item_id is None:
            # Structurally malformed job (ProcessMediaItemUseCase always
            # sets this) — not something a retry could ever fix.
            self._fail_permanently(job, worker_id=worker_id, error_code="MIGRATION_ITEM_NOT_FOUND")
            return

        try:
            await self._cleanup_drive_item.execute(
                migration_item_id=migration_item_id, on_checkpoint=on_checkpoint
            )
        except ApplicationError as error:
            self._record_failure(job, worker_id=worker_id, error=error)
            return

        job.mark_completed(self._clock.now())
        if not self._jobs.persist_result(job, worker_id=worker_id):
            self._log_lease_lost(job)

    def _record_failure(self, job: Job, *, worker_id: str, error: ApplicationError) -> None:
        now = self._clock.now()
        delay = compute_backoff_seconds(job.attempt_count, jitter=random.random())
        job.record_failure(
            now=now, error_code=error.code, error_message=error.message, retry_delay_seconds=delay
        )
        if not self._jobs.persist_result(job, worker_id=worker_id):
            self._log_lease_lost(job)
            return

        if job.status == "failed" and job.migration_item_id is not None:
            item = self._migration_items.get_by_id(job.migration_item_id)
            if item is not None:
                item.mark_cleanup_failed(
                    error_code=error.code, error_message=error.message, now=now
                )
                self._migration_items.update(item)
                self._audit_events.append(
                    AuditEvent(
                        id=str(uuid.uuid4()),
                        event_type="source_cleanup_failed",
                        created_at=now,
                        migration_id=job.migration_id,
                        migration_folder_id=job.migration_folder_id,
                        migration_item_id=item.id,
                        message=error.message,
                        new_status=item.status,
                    )
                )
                self._recalculate_progress.execute(migration_folder_id=item.migration_folder_id)

    def _fail_permanently(self, job: Job, *, worker_id: str, error_code: str) -> None:
        now = self._clock.now()
        job.attempt_count = job.max_attempts  # force record_failure's retry check to a hard stop
        job.record_failure(
            now=now,
            error_code=error_code,
            error_message="Job is missing data required to process it.",
            retry_delay_seconds=0,
        )
        if not self._jobs.persist_result(job, worker_id=worker_id):
            self._log_lease_lost(job)

    def _log_lease_lost(self, job: Job) -> None:
        logger.warning("job_lease_lost", extra={"job_id": job.id, "code": "JOB_LEASE_LOST"})
