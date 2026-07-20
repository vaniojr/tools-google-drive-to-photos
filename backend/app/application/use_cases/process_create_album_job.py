import logging
import random
from collections.abc import Callable

from app.application.use_cases.create_album import CreateAlbumUseCase
from app.domain.clock import Clock
from app.domain.entities import Job
from app.domain.errors import ApplicationError
from app.domain.repositories import JobRepository, MigrationFolderRepository
from app.domain.retry_policy import compute_backoff_seconds

logger = logging.getLogger(__name__)


class ProcessCreateAlbumJobUseCase:
    """Runs one already-claimed `create_album` job to completion and records
    the outcome (10-coding-standards.md SS13), mirroring
    `ProcessInventoryJobUseCase`'s lease-aware retry/backoff handling.
    """

    def __init__(
        self,
        *,
        job_repository: JobRepository,
        migration_folder_repository: MigrationFolderRepository,
        create_album_use_case: CreateAlbumUseCase,
        clock: Clock,
    ) -> None:
        self._jobs = job_repository
        self._migration_folders = migration_folder_repository
        self._create_album = create_album_use_case
        self._clock = clock

    async def execute(
        self, job: Job, *, worker_id: str, on_checkpoint: Callable[[], None] | None = None
    ) -> None:
        """`on_checkpoint` (the worker passes `session.commit`) releases
        SQLite's write lock right after the job is marked running, before
        the Photos network work begins — see `ProcessMediaItemUseCase`'s
        docstring for why holding one write transaction open across a
        network call would block unrelated writes."""
        job.mark_running(self._clock.now())
        if not self._jobs.persist_result(job, worker_id=worker_id):
            self._log_lease_lost(job)
            return
        if on_checkpoint is not None:
            on_checkpoint()

        migration_folder_id = job.migration_folder_id
        if migration_folder_id is None:
            # Structurally malformed job (ConfirmMigrationUseCase always
            # sets this for create_album jobs) — not something a retry
            # could ever fix, so fail it outright.
            self._fail_permanently(
                job, worker_id=worker_id, error_code="MIGRATION_FOLDER_NOT_FOUND"
            )
            return

        try:
            await self._create_album.execute(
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
            folder = self._migration_folders.get_by_id(job.migration_folder_id)
            if folder is not None:
                folder.fail_album_creation(now)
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
