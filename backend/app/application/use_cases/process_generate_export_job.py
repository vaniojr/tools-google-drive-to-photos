import logging
import random
from collections.abc import Callable

from app.application.use_cases.generate_export import GenerateExportUseCase
from app.domain.clock import Clock
from app.domain.entities import Job
from app.domain.errors import ApplicationError
from app.domain.repositories import ExportRepository, JobRepository
from app.domain.retry_policy import compute_backoff_seconds

logger = logging.getLogger(__name__)


class ProcessGenerateExportJobUseCase:
    """Runs one already-claimed `generate_export` job to completion
    (10-coding-standards.md SS13), mirroring
    `ProcessCleanupDriveFolderJobUseCase`'s lease-aware retry/backoff
    handling. Marks the underlying Export row `failed` (with a sanitized
    message — 08-testes.md SS28: "no internal stack traces") once
    retries are exhausted."""

    def __init__(
        self,
        *,
        job_repository: JobRepository,
        export_repository: ExportRepository,
        generate_export_use_case: GenerateExportUseCase,
        clock: Clock,
    ) -> None:
        self._jobs = job_repository
        self._exports = export_repository
        self._generate_export = generate_export_use_case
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

        export_id = (job.payload or {}).get("export_id")
        if export_id is None:
            self._fail_permanently(job, worker_id=worker_id, error_code="EXPORT_ID_MISSING")
            return

        try:
            self._generate_export.execute(export_id=export_id)
        except ApplicationError as error:
            self._record_failure(job, worker_id=worker_id, export_id=export_id, error=error)
            return

        job.mark_completed(self._clock.now())
        if not self._jobs.persist_result(job, worker_id=worker_id):
            self._log_lease_lost(job)

    def _record_failure(
        self, job: Job, *, worker_id: str, export_id: str, error: ApplicationError
    ) -> None:
        now = self._clock.now()
        delay = compute_backoff_seconds(job.attempt_count, jitter=random.random())
        job.record_failure(
            now=now, error_code=error.code, error_message=error.message, retry_delay_seconds=delay
        )
        if not self._jobs.persist_result(job, worker_id=worker_id):
            self._log_lease_lost(job)
            return

        if job.status == "failed":
            export = self._exports.get_by_id(export_id)
            if export is not None:
                export.mark_failed(error_message=error.message, now=now)
                self._exports.update(export)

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
