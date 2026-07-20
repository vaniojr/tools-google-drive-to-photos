import logging
import random
import uuid
from collections.abc import Callable

from app.application.use_cases.cleanup_drive_folder import CleanupDriveFolderUseCase
from app.domain.clock import Clock
from app.domain.entities import AuditEvent, Job
from app.domain.errors import ApplicationError
from app.domain.repositories import AuditEventRepository, JobRepository
from app.domain.retry_policy import compute_backoff_seconds

logger = logging.getLogger(__name__)


class ProcessCleanupDriveFolderJobUseCase:
    """Runs one already-claimed `cleanup_drive_folder` job to completion
    and records the outcome (10-coding-standards.md SS13), mirroring
    `ProcessCleanupDriveItemJobUseCase`'s lease-aware retry/backoff
    handling. Automatic retry only (DEC-063/DEC-065) — there is no
    folder-level terminal failure state in the data model (unlike
    `uploaded_cleanup_failed` for items), so exhausting retries here just
    means the folder is left in Drive and an audit event records why.
    """

    def __init__(
        self,
        *,
        job_repository: JobRepository,
        audit_event_repository: AuditEventRepository,
        cleanup_drive_folder_use_case: CleanupDriveFolderUseCase,
        clock: Clock,
    ) -> None:
        self._jobs = job_repository
        self._audit_events = audit_event_repository
        self._cleanup_drive_folder = cleanup_drive_folder_use_case
        self._clock = clock

    async def execute(
        self, job: Job, *, worker_id: str, on_checkpoint: Callable[[], None] | None = None
    ) -> None:
        job.mark_running(self._clock.now())
        if not self._jobs.persist_result(job, worker_id=worker_id):
            self._log_lease_lost(job)
            return
        if on_checkpoint is not None:
            on_checkpoint()

        migration_folder_id = job.migration_folder_id
        if migration_folder_id is None:
            # Structurally malformed job (RecalculateUploadProgressUseCase
            # always sets this) — not something a retry could ever fix.
            self._fail_permanently(
                job, worker_id=worker_id, error_code="MIGRATION_FOLDER_NOT_FOUND"
            )
            return

        try:
            await self._cleanup_drive_folder.execute(
                migration_folder_id=migration_folder_id, on_checkpoint=on_checkpoint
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

        if job.status == "failed" and job.migration_folder_id is not None:
            self._audit_events.append(
                AuditEvent(
                    id=str(uuid.uuid4()),
                    event_type="source_folder_cleanup_failed",
                    created_at=now,
                    migration_id=job.migration_id,
                    migration_folder_id=job.migration_folder_id,
                    message=error.message,
                )
            )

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
