import logging
import random
from collections.abc import Callable

from app.application.use_cases.expire_export import ExpireExportUseCase
from app.domain.clock import Clock
from app.domain.entities import Job
from app.domain.errors import ApplicationError
from app.domain.repositories import JobRepository
from app.domain.retry_policy import compute_backoff_seconds

logger = logging.getLogger(__name__)


class ProcessExpireExportJobUseCase:
    """Runs one already-claimed `expire_export` job to completion
    (10-coding-standards.md SS13), mirroring the other Process*JobUseCase
    lease-aware retry/backoff handling. There is no user-visible terminal
    failure state to record here beyond the job itself — a permanently
    failed expiry just leaves a `ready` export and its file on disk past
    its `expires_at`, a low-severity outcome the next server restart's
    ordinary operation does not otherwise depend on.
    """

    def __init__(
        self,
        *,
        job_repository: JobRepository,
        expire_export_use_case: ExpireExportUseCase,
        clock: Clock,
    ) -> None:
        self._jobs = job_repository
        self._expire_export = expire_export_use_case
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
            self._expire_export.execute(export_id=export_id)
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

    def _fail_permanently(self, job: Job, *, worker_id: str, error_code: str) -> None:
        now = self._clock.now()
        job.attempt_count = job.max_attempts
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
