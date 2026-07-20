import logging
import random
from collections.abc import Callable

from app.application.use_cases.inventory_folder import InventoryFolderUseCase
from app.domain.clock import Clock
from app.domain.entities import Job
from app.domain.errors import ApplicationError
from app.domain.repositories import JobRepository, MigrationFolderRepository
from app.domain.retry_policy import compute_backoff_seconds

logger = logging.getLogger(__name__)


class ProcessInventoryJobUseCase:
    """Runs one already-claimed `inventory_migration` job to completion and
    records the outcome (10-coding-standards.md SS13: idempotency, retry
    with backoff and jitter, lease-aware persistence).

    Ordinary business/Drive failures never propagate out of `execute` — they
    become a scheduled retry or, once attempts are exhausted, a terminal
    failure on both the job and its folder. A lease lost to another worker
    mid-processing is logged and discarded rather than raised: it is an
    expected outcome once multiple workers exist, not a bug (job queue
    tests: "lease loss prevents invalid final commit").
    """

    def __init__(
        self,
        *,
        job_repository: JobRepository,
        migration_folder_repository: MigrationFolderRepository,
        inventory_folder_use_case: InventoryFolderUseCase,
        clock: Clock,
        lease_seconds: int,
    ) -> None:
        self._jobs = job_repository
        self._migration_folders = migration_folder_repository
        self._inventory_folder = inventory_folder_use_case
        self._clock = clock
        self._lease_seconds = lease_seconds

    async def execute(
        self, job: Job, *, worker_id: str, on_progress: Callable[[], None] | None = None
    ) -> None:
        """`on_progress` is an optional extra hook the caller can use for its
        own infrastructure-level bookkeeping (the worker uses it to commit
        the session after each page, per 09-google-api.md SS26 "persist
        inventory incrementally") — this use case only knows about
        repository protocols, never a raw session, so that concern cannot
        live here."""
        job.mark_running(self._clock.now())
        if not self._jobs.persist_result(job, worker_id=worker_id):
            self._log_lease_lost(job)
            return

        migration_folder_id = job.migration_folder_id
        if migration_folder_id is None:
            # Structurally malformed job (CreateMigrationDraftUseCase always
            # sets this for inventory_migration jobs) — not something a
            # retry could ever fix, so fail it outright.
            self._fail_permanently(
                job, worker_id=worker_id, error_code="MIGRATION_FOLDER_NOT_FOUND"
            )
            return

        def _on_page() -> None:
            self._jobs.heartbeat(
                job.id,
                worker_id=worker_id,
                now=self._clock.now(),
                lease_seconds=self._lease_seconds,
            )
            if on_progress is not None:
                on_progress()

        try:
            await self._inventory_folder.execute(
                migration_folder_id=migration_folder_id, on_page=_on_page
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
            folder = self._migration_folders.get_by_id(job.migration_folder_id)
            if folder is not None:
                folder.fail_inventory(now)
                self._migration_folders.update(folder)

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
