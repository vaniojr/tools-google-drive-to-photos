import asyncio
import logging
import random
import signal
from datetime import UTC, datetime

import httpx
from sqlalchemy.orm import Session, sessionmaker

from app.application.services.google_access_token_service import GoogleAccessTokenService
from app.application.use_cases.cleanup_drive_folder import CleanupDriveFolderUseCase
from app.application.use_cases.cleanup_drive_item import CleanupDriveItemUseCase
from app.application.use_cases.create_album import CreateAlbumUseCase
from app.application.use_cases.expire_export import ExpireExportUseCase
from app.application.use_cases.generate_export import GenerateExportUseCase
from app.application.use_cases.inventory_folder import InventoryFolderUseCase
from app.application.use_cases.process_cleanup_drive_folder_job import (
    ProcessCleanupDriveFolderJobUseCase,
)
from app.application.use_cases.process_cleanup_drive_item_job import (
    ProcessCleanupDriveItemJobUseCase,
)
from app.application.use_cases.process_create_album_job import ProcessCreateAlbumJobUseCase
from app.application.use_cases.process_expire_export_job import ProcessExpireExportJobUseCase
from app.application.use_cases.process_generate_export_job import ProcessGenerateExportJobUseCase
from app.application.use_cases.process_inventory_job import ProcessInventoryJobUseCase
from app.application.use_cases.process_media_item import ProcessMediaItemUseCase
from app.application.use_cases.process_media_item_job import ProcessMediaItemJobUseCase
from app.application.use_cases.recalculate_upload_progress import RecalculateUploadProgressUseCase
from app.domain.clock import SystemClock
from app.domain.entities import Job
from app.domain.retry_policy import compute_backoff_seconds
from app.infrastructure.config.settings import Settings, get_settings
from app.infrastructure.database.repositories.album_repository import SqlAlchemyAlbumRepository
from app.infrastructure.database.repositories.application_settings_repository import (
    SqlAlchemyApplicationSettingsRepository,
)
from app.infrastructure.database.repositories.audit_event_repository import (
    SqlAlchemyAuditEventRepository,
)
from app.infrastructure.database.repositories.export_repository import SqlAlchemyExportRepository
from app.infrastructure.database.repositories.job_repository import SqlAlchemyJobRepository
from app.infrastructure.database.repositories.migration_folder_repository import (
    SqlAlchemyMigrationFolderRepository,
)
from app.infrastructure.database.repositories.migration_item_repository import (
    SqlAlchemyMigrationItemRepository,
)
from app.infrastructure.database.repositories.migration_repository import (
    SqlAlchemyMigrationRepository,
)
from app.infrastructure.database.repositories.oauth_credential_repository import (
    SqlAlchemyOAuthCredentialRepository,
)
from app.infrastructure.database.session import (
    create_session_factory,
    create_sqlite_engine,
    session_scope,
)
from app.infrastructure.logging.config import configure_logging
from app.infrastructure.security.token_encryption import TokenEncryptionService
from app.infrastructure.storage.export_storage import ExportStorageManager
from app.infrastructure.storage.temporary_storage import TemporaryStorageManager
from app.integrations.google.drive_adapter import GoogleDriveAdapter
from app.integrations.google.drive_port import GoogleDrivePort
from app.integrations.google.oauth_adapter import GoogleOAuthAdapter
from app.integrations.google.oauth_port import GoogleOAuthPort
from app.integrations.google.photos_adapter import GooglePhotosAdapter
from app.integrations.google.photos_port import GooglePhotosPort
from app.worker.heartbeat import mark_stopped, upsert_heartbeat
from app.worker.identity import resolve_worker_id
from app.worker.media_creation_locks import get_media_creation_lock
from app.worker.photos_rate_limit_cooldown import (
    GOOGLE_RATE_LIMITED_ERROR_CODE,
    PHOTOS_JOB_TYPES,
    PhotosRateLimitCooldown,
)

logger = logging.getLogger(__name__)


async def run() -> None:
    """Worker process entrypoint: register, poll for and process jobs, and
    shut down gracefully on SIGTERM/SIGINT (04-docker.md SS6.4).

    Phase 3 introduced the first real job type and the job-claiming loop;
    Phase 6 adds bounded concurrency (`UPLOAD_CONCURRENCY`, DEC-028,
    05-modelo-dados.md SS31) so several `process_media_item` jobs can run
    at once within this one worker process.
    """
    settings = get_settings()
    configure_logging(settings)

    engine = create_sqlite_engine(settings)
    session_factory = create_session_factory(engine)
    worker_id = resolve_worker_id()
    token_encryption = TokenEncryptionService(settings.token_encryption_key)

    stop_event = asyncio.Event()

    def _request_stop() -> None:
        logger.info("worker_shutdown_requested", extra={"worker_id": worker_id})
        stop_event.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, _request_stop)

    with session_scope(session_factory) as session:
        upsert_heartbeat(session, worker_id=worker_id, hostname=worker_id, status="starting")
    logger.info("worker_started", extra={"worker_id": worker_id})

    # Distinct connect/read/write timeouts (09-google-api.md SS66): listing
    # calls are quick, but Drive downloads and Photos uploads need a much
    # longer allowance for large media files.
    timeout = httpx.Timeout(
        connect=settings.google_connect_timeout_seconds,
        read=settings.google_read_timeout_seconds,
        write=settings.google_upload_timeout_seconds,
        pool=settings.google_connect_timeout_seconds,
    )
    async with httpx.AsyncClient(timeout=timeout) as http_client:
        oauth_port = GoogleOAuthAdapter(
            client_id=settings.google_client_id,
            client_secret=settings.google_client_secret,
            http_client=http_client,
        )
        drive_port = GoogleDriveAdapter(http_client=http_client)
        photos_port = GooglePhotosAdapter(http_client=http_client)
        temporary_storage = TemporaryStorageManager(
            base_dir=settings.temp_dir, max_bytes=settings.max_temp_storage_gb * 1024**3
        )
        export_storage = ExportStorageManager(base_dir=settings.export_dir)

        try:
            await _poll_loop(
                session_factory=session_factory,
                worker_id=worker_id,
                settings=settings,
                oauth_port=oauth_port,
                drive_port=drive_port,
                photos_port=photos_port,
                temporary_storage=temporary_storage,
                export_storage=export_storage,
                token_encryption=token_encryption,
                stop_event=stop_event,
            )
        finally:
            with session_scope(session_factory) as session:
                mark_stopped(session, worker_id=worker_id)
            engine.dispose()
            logger.info("worker_stopped", extra={"worker_id": worker_id})


async def _poll_loop(
    *,
    session_factory: sessionmaker[Session],
    worker_id: str,
    settings: Settings,
    oauth_port: GoogleOAuthPort,
    drive_port: GoogleDrivePort,
    photos_port: GooglePhotosPort,
    temporary_storage: TemporaryStorageManager,
    export_storage: ExportStorageManager,
    token_encryption: TokenEncryptionService,
    stop_event: asyncio.Event,
) -> None:
    last_heartbeat_at: datetime | None = None
    photos_rate_limit_cooldown = PhotosRateLimitCooldown()

    while not stop_event.is_set():
        now = datetime.now(UTC)
        if (
            last_heartbeat_at is None
            or (now - last_heartbeat_at).total_seconds() >= settings.worker_heartbeat_seconds
        ):
            with session_scope(session_factory) as session:
                upsert_heartbeat(session, worker_id=worker_id, hostname=worker_id, status="idle")
            last_heartbeat_at = now

        processed = await _claim_and_process_batch(
            session_factory=session_factory,
            worker_id=worker_id,
            settings=settings,
            oauth_port=oauth_port,
            drive_port=drive_port,
            photos_port=photos_port,
            temporary_storage=temporary_storage,
            export_storage=export_storage,
            token_encryption=token_encryption,
            photos_rate_limit_cooldown=photos_rate_limit_cooldown,
        )
        if processed:
            last_heartbeat_at = None  # force a fresh heartbeat next tick
            continue

        try:
            await asyncio.wait_for(stop_event.wait(), timeout=settings.job_poll_interval_seconds)
        except TimeoutError:
            pass  # normal poll tick, not a shutdown request


async def _claim_and_process_batch(
    *,
    session_factory: sessionmaker[Session],
    worker_id: str,
    settings: Settings,
    oauth_port: GoogleOAuthPort,
    drive_port: GoogleDrivePort,
    photos_port: GooglePhotosPort,
    temporary_storage: TemporaryStorageManager,
    export_storage: ExportStorageManager,
    token_encryption: TokenEncryptionService,
    photos_rate_limit_cooldown: PhotosRateLimitCooldown | None = None,
) -> int:
    """Claims up to `UPLOAD_CONCURRENCY` jobs and processes them
    concurrently. Returns how many were found, so the caller knows whether
    to sleep before polling again.

    Each concurrent job gets its own DB session — SQLAlchemy sessions are
    not safe to share across concurrent coroutines. The claim step itself
    stays sequential (`claim_next` is already atomic per call, see
    `SqlAlchemyJobRepository`), so a batch smaller than the requested
    concurrency simply means fewer jobs were currently available.

    `photos_rate_limit_cooldown`, while active, excludes `PHOTOS_JOB_TYPES`
    from what gets claimed this batch (09-google-api.md SS62, DEC-073) —
    unrelated job types (Drive cleanup, inventory, exports, ...) keep
    being claimed and processed normally.
    """
    now = datetime.now(UTC)
    excluded_job_types = (
        PHOTOS_JOB_TYPES
        if photos_rate_limit_cooldown is not None and photos_rate_limit_cooldown.is_active(now)
        else None
    )
    max_concurrency = max(1, settings.upload_concurrency)
    jobs: list[Job] = []
    for _ in range(max_concurrency):
        job = _claim_next_job(
            session_factory=session_factory,
            worker_id=worker_id,
            settings=settings,
            excluded_job_types=excluded_job_types,
        )
        if job is None:
            break
        jobs.append(job)

    if not jobs:
        return 0

    with session_scope(session_factory) as session:
        upsert_heartbeat(
            session,
            worker_id=worker_id,
            hostname=worker_id,
            status="processing",
            current_job_id=jobs[0].id,
        )

    async def _run_one(job: Job) -> None:
        try:
            await _run_one_inner(job)
        except Exception:
            # Safety net for exceptions no Process*JobUseCase's own
            # ApplicationError handling catches — e.g. a raw
            # `sqlite3.OperationalError("database is locked")` mid-commit
            # under real concurrent writers (observed in practice: two
            # inventory jobs from the same migration, each committing
            # incrementally per Drive page, contending for SQLite's single
            # writer lock for longer than `busy_timeout`). Without this,
            # the exception propagates out of `asyncio.gather` uncaught,
            # crashing the entire worker process — taking down every other
            # job running concurrently too — instead of leaving just this
            # one job to retry with backoff like any other transient
            # failure.
            logger.exception(
                "job_processing_crashed",
                extra={"job_id": job.id, "job_type": job.job_type, "worker_id": worker_id},
            )
            _recover_crashed_job(session_factory, job_id=job.id, worker_id=worker_id)

    async def _run_one_inner(job: Job) -> None:
        with session_scope(session_factory) as session:
            if job.job_type == "inventory_migration":
                await _process_inventory_job(
                    session=session,
                    job=job,
                    worker_id=worker_id,
                    settings=settings,
                    oauth_port=oauth_port,
                    drive_port=drive_port,
                    token_encryption=token_encryption,
                )
            elif job.job_type == "create_album":
                await _process_create_album_job(
                    session=session,
                    job=job,
                    worker_id=worker_id,
                    settings=settings,
                    oauth_port=oauth_port,
                    photos_port=photos_port,
                    token_encryption=token_encryption,
                )
            elif job.job_type == "process_media_item":
                await _process_media_item_job(
                    session=session,
                    job=job,
                    worker_id=worker_id,
                    settings=settings,
                    oauth_port=oauth_port,
                    drive_port=drive_port,
                    photos_port=photos_port,
                    temporary_storage=temporary_storage,
                    token_encryption=token_encryption,
                )
            elif job.job_type == "cleanup_drive_item":
                await _process_cleanup_drive_item_job(
                    session=session,
                    job=job,
                    worker_id=worker_id,
                    settings=settings,
                    oauth_port=oauth_port,
                    drive_port=drive_port,
                    token_encryption=token_encryption,
                )
            elif job.job_type == "cleanup_drive_folder":
                await _process_cleanup_drive_folder_job(
                    session=session,
                    job=job,
                    worker_id=worker_id,
                    oauth_port=oauth_port,
                    drive_port=drive_port,
                    token_encryption=token_encryption,
                )
            elif job.job_type == "generate_export":
                await _process_generate_export_job(
                    session=session,
                    job=job,
                    worker_id=worker_id,
                    settings=settings,
                    export_storage=export_storage,
                )
            elif job.job_type == "expire_export":
                await _process_expire_export_job(
                    session=session,
                    job=job,
                    worker_id=worker_id,
                    export_storage=export_storage,
                )
            else:
                logger.warning(
                    "unknown_job_type", extra={"job_id": job.id, "job_type": job.job_type}
                )

            if job.migration_id is not None:
                _finalize_cancellation_if_idle(session, migration_id=job.migration_id)

    await asyncio.gather(*(_run_one(job) for job in jobs))

    if photos_rate_limit_cooldown is not None:
        _trigger_cooldown_if_rate_limited(
            jobs, worker_id=worker_id, cooldown=photos_rate_limit_cooldown, settings=settings
        )

    with session_scope(session_factory) as session:
        upsert_heartbeat(
            session, worker_id=worker_id, hostname=worker_id, status="idle", current_job_id=None
        )

    return len(jobs)


def _trigger_cooldown_if_rate_limited(
    jobs: list[Job],
    *,
    worker_id: str,
    cooldown: PhotosRateLimitCooldown,
    settings: Settings,
) -> None:
    """Inspects the just-processed batch (each `Job` was mutated in place
    by its Process*JobUseCase — see `ProcessMediaItemJobUseCase._record_failure`)
    for a Photos-API job type whose *this* attempt failed with
    `RateLimitError`. `status` must be checked alongside `last_error_code`
    because a job that eventually succeeds keeps its previous attempt's
    error code (09-google-api.md SS62, DEC-073)."""
    failed_statuses = ("retry_scheduled", "failed")
    for job in jobs:
        if (
            job.job_type in PHOTOS_JOB_TYPES
            and job.status in failed_statuses
            and job.last_error_code == GOOGLE_RATE_LIMITED_ERROR_CODE
        ):
            now = datetime.now(UTC)
            logger.warning(
                "photos_rate_limit_cooldown_triggered",
                extra={
                    "worker_id": worker_id,
                    "job_id": job.id,
                    "job_type": job.job_type,
                },
            )
            cooldown.trigger(now=now, cooldown_seconds=settings.photos_rate_limit_cooldown_seconds)
            return


def _claim_next_job(
    *,
    session_factory: sessionmaker[Session],
    worker_id: str,
    settings: Settings,
    excluded_job_types: frozenset[str] | None = None,
) -> Job | None:
    with session_scope(session_factory) as session:
        return SqlAlchemyJobRepository(session).claim_next(
            worker_id=worker_id,
            now=datetime.now(UTC),
            lease_seconds=settings.job_lease_seconds,
            excluded_job_types=excluded_job_types,
        )


def _finalize_cancellation_if_idle(session: Session, *, migration_id: str) -> None:
    """Called after every job finishes, regardless of type or outcome
    (07-roadmap.md Phase 8, 06-fluxos.md SS22): a `cancellation_requested`
    migration only becomes the real terminal `cancelled` once nothing is
    left actively in flight for it — `claim_next` already guarantees no
    *new* work will ever be claimed on its behalf, so once the last
    `leased`/`running` job completes, cancellation can safely finalize.
    A no-op for any migration not currently `cancellation_requested`."""
    migration_repository = SqlAlchemyMigrationRepository(session)
    migration = migration_repository.get_by_id(migration_id)
    if migration is None or migration.status != "cancellation_requested":
        return
    if SqlAlchemyJobRepository(session).has_in_flight_jobs_for_migration(migration_id):
        return
    migration.cancel(datetime.now(UTC))
    migration_repository.update(migration)


def _recover_crashed_job(
    session_factory: sessionmaker[Session], *, job_id: str, worker_id: str
) -> None:
    """Recovers a job whose processing crashed with an exception no
    Process*JobUseCase caught (see `_run_one`'s docstring). Re-fetches the
    job fresh rather than trusting the crashed in-memory object, since a
    partially-applied mutation (e.g. `mark_running` already called before
    the failing commit) must not be assumed accurate. A no-op if the job
    is already terminal or gone."""
    try:
        with session_scope(session_factory) as session:
            job_repository = SqlAlchemyJobRepository(session)
            job = job_repository.get_by_id(job_id)
            if job is None or job.status in ("completed", "cancelled", "failed"):
                return
            now = datetime.now(UTC)
            delay = compute_backoff_seconds(job.attempt_count, jitter=random.random())
            job.record_failure(
                now=now,
                error_code="WORKER_UNEXPECTED_ERROR",
                error_message="An unexpected error interrupted this job.",
                retry_delay_seconds=delay,
            )
            job_repository.persist_result(job, worker_id=worker_id)
    except Exception:
        # The recovery attempt itself failed (e.g. the database is still
        # locked right now) — give up gracefully rather than raise again.
        # The job's lease still expires naturally and `claim_next` will
        # reclaim it, so this is degraded, not unsafe.
        logger.exception("job_recovery_failed", extra={"job_id": job_id})


async def _process_inventory_job(
    *,
    session: Session,
    job: Job,
    worker_id: str,
    settings: Settings,
    oauth_port: GoogleOAuthPort,
    drive_port: GoogleDrivePort,
    token_encryption: TokenEncryptionService,
) -> None:
    token_service = GoogleAccessTokenService(
        credential_repository=SqlAlchemyOAuthCredentialRepository(session),
        oauth_port=oauth_port,
        token_encryption=token_encryption,
        clock=SystemClock(),
    )
    job_repository = SqlAlchemyJobRepository(session)
    inventory_use_case = InventoryFolderUseCase(
        migration_repository=SqlAlchemyMigrationRepository(session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(session),
        migration_item_repository=SqlAlchemyMigrationItemRepository(session),
        drive_port=drive_port,
        token_service=token_service,
        clock=SystemClock(),
    )
    process_use_case = ProcessInventoryJobUseCase(
        job_repository=job_repository,
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(session),
        inventory_folder_use_case=inventory_use_case,
        clock=SystemClock(),
        lease_seconds=settings.job_lease_seconds,
    )

    # Commits after each Drive page so partial inventory progress survives a
    # crash instead of being held in one long-lived transaction
    # (09-google-api.md SS26 "persist inventory incrementally";
    # 10-coding-standards.md SS12 "avoid long transactions"). The use case
    # itself only calls this through the protocol-level `on_progress` hook —
    # it never sees the raw session.
    await process_use_case.execute(job, worker_id=worker_id, on_progress=session.commit)


async def _process_create_album_job(
    *,
    session: Session,
    job: Job,
    worker_id: str,
    settings: Settings,
    oauth_port: GoogleOAuthPort,
    photos_port: GooglePhotosPort,
    token_encryption: TokenEncryptionService,
) -> None:
    token_service = GoogleAccessTokenService(
        credential_repository=SqlAlchemyOAuthCredentialRepository(session),
        oauth_port=oauth_port,
        token_encryption=token_encryption,
        clock=SystemClock(),
    )
    create_album_use_case = CreateAlbumUseCase(
        migration_repository=SqlAlchemyMigrationRepository(session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(session),
        migration_item_repository=SqlAlchemyMigrationItemRepository(session),
        album_repository=SqlAlchemyAlbumRepository(session),
        job_repository=SqlAlchemyJobRepository(session),
        application_settings_repository=SqlAlchemyApplicationSettingsRepository(session),
        photos_port=photos_port,
        token_service=token_service,
        clock=SystemClock(),
        default_max_attempts=settings.max_retries,
    )
    process_use_case = ProcessCreateAlbumJobUseCase(
        job_repository=SqlAlchemyJobRepository(session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(session),
        create_album_use_case=create_album_use_case,
        clock=SystemClock(),
    )
    # Releases SQLite's write lock before each Photos network call instead
    # of holding it for the job's whole duration (10-coding-standards.md
    # SS12; see ProcessMediaItemUseCase's docstring for the full reasoning
    # — the same issue applies to album creation).
    await process_use_case.execute(job, worker_id=worker_id, on_checkpoint=session.commit)


async def _process_media_item_job(
    *,
    session: Session,
    job: Job,
    worker_id: str,
    settings: Settings,
    oauth_port: GoogleOAuthPort,
    drive_port: GoogleDrivePort,
    photos_port: GooglePhotosPort,
    temporary_storage: TemporaryStorageManager,
    token_encryption: TokenEncryptionService,
) -> None:
    token_service = GoogleAccessTokenService(
        credential_repository=SqlAlchemyOAuthCredentialRepository(session),
        oauth_port=oauth_port,
        token_encryption=token_encryption,
        clock=SystemClock(),
    )
    recalculate_progress = RecalculateUploadProgressUseCase(
        migration_repository=SqlAlchemyMigrationRepository(session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(session),
        migration_item_repository=SqlAlchemyMigrationItemRepository(session),
        job_repository=SqlAlchemyJobRepository(session),
        application_settings_repository=SqlAlchemyApplicationSettingsRepository(session),
        default_max_attempts=settings.max_retries,
        clock=SystemClock(),
    )
    process_media_item_use_case = ProcessMediaItemUseCase(
        migration_repository=SqlAlchemyMigrationRepository(session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(session),
        migration_item_repository=SqlAlchemyMigrationItemRepository(session),
        album_repository=SqlAlchemyAlbumRepository(session),
        audit_event_repository=SqlAlchemyAuditEventRepository(session),
        job_repository=SqlAlchemyJobRepository(session),
        application_settings_repository=SqlAlchemyApplicationSettingsRepository(session),
        drive_port=drive_port,
        photos_port=photos_port,
        token_service=token_service,
        temporary_storage=temporary_storage,
        recalculate_progress_use_case=recalculate_progress,
        media_creation_lock_provider=get_media_creation_lock,
        resumable_threshold_bytes=settings.photos_resumable_upload_threshold_mb * 1024 * 1024,
        default_max_attempts=settings.max_retries,
        clock=SystemClock(),
    )
    process_use_case = ProcessMediaItemJobUseCase(
        job_repository=SqlAlchemyJobRepository(session),
        migration_item_repository=SqlAlchemyMigrationItemRepository(session),
        process_media_item_use_case=process_media_item_use_case,
        recalculate_progress_use_case=recalculate_progress,
        clock=SystemClock(),
    )
    # Commits after each state transition (download started, upload
    # started, media item creation started/finished, ...) instead of
    # holding one write transaction open for the item's entire
    # download-upload-create sequence — several real network round-trips
    # — which would otherwise block unrelated writes elsewhere, including
    # other concurrently running jobs (10-coding-standards.md SS12).
    await process_use_case.execute(job, worker_id=worker_id, on_checkpoint=session.commit)


async def _process_cleanup_drive_item_job(
    *,
    session: Session,
    job: Job,
    worker_id: str,
    settings: Settings,
    oauth_port: GoogleOAuthPort,
    drive_port: GoogleDrivePort,
    token_encryption: TokenEncryptionService,
) -> None:
    token_service = GoogleAccessTokenService(
        credential_repository=SqlAlchemyOAuthCredentialRepository(session),
        oauth_port=oauth_port,
        token_encryption=token_encryption,
        clock=SystemClock(),
    )
    recalculate_progress = RecalculateUploadProgressUseCase(
        migration_repository=SqlAlchemyMigrationRepository(session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(session),
        migration_item_repository=SqlAlchemyMigrationItemRepository(session),
        job_repository=SqlAlchemyJobRepository(session),
        application_settings_repository=SqlAlchemyApplicationSettingsRepository(session),
        default_max_attempts=settings.max_retries,
        clock=SystemClock(),
    )
    cleanup_drive_item_use_case = CleanupDriveItemUseCase(
        migration_repository=SqlAlchemyMigrationRepository(session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(session),
        migration_item_repository=SqlAlchemyMigrationItemRepository(session),
        audit_event_repository=SqlAlchemyAuditEventRepository(session),
        drive_port=drive_port,
        token_service=token_service,
        recalculate_progress_use_case=recalculate_progress,
        clock=SystemClock(),
    )
    process_use_case = ProcessCleanupDriveItemJobUseCase(
        job_repository=SqlAlchemyJobRepository(session),
        migration_item_repository=SqlAlchemyMigrationItemRepository(session),
        audit_event_repository=SqlAlchemyAuditEventRepository(session),
        cleanup_drive_item_use_case=cleanup_drive_item_use_case,
        recalculate_progress_use_case=recalculate_progress,
        clock=SystemClock(),
    )
    # Same long-transaction concern as every other job type here (see
    # ProcessMediaItemUseCase's docstring) — released before the Drive
    # Trash network call, not held for the job's whole duration.
    await process_use_case.execute(job, worker_id=worker_id, on_checkpoint=session.commit)


async def _process_cleanup_drive_folder_job(
    *,
    session: Session,
    job: Job,
    worker_id: str,
    oauth_port: GoogleOAuthPort,
    drive_port: GoogleDrivePort,
    token_encryption: TokenEncryptionService,
) -> None:
    token_service = GoogleAccessTokenService(
        credential_repository=SqlAlchemyOAuthCredentialRepository(session),
        oauth_port=oauth_port,
        token_encryption=token_encryption,
        clock=SystemClock(),
    )
    cleanup_drive_folder_use_case = CleanupDriveFolderUseCase(
        migration_repository=SqlAlchemyMigrationRepository(session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(session),
        audit_event_repository=SqlAlchemyAuditEventRepository(session),
        drive_port=drive_port,
        token_service=token_service,
        clock=SystemClock(),
    )
    process_use_case = ProcessCleanupDriveFolderJobUseCase(
        job_repository=SqlAlchemyJobRepository(session),
        audit_event_repository=SqlAlchemyAuditEventRepository(session),
        cleanup_drive_folder_use_case=cleanup_drive_folder_use_case,
        clock=SystemClock(),
    )
    # Same long-transaction concern as every other job type here (see
    # ProcessMediaItemUseCase's docstring) — released before the Drive
    # network calls, not held for the job's whole duration.
    await process_use_case.execute(job, worker_id=worker_id, on_checkpoint=session.commit)


async def _process_generate_export_job(
    *,
    session: Session,
    job: Job,
    worker_id: str,
    settings: Settings,
    export_storage: ExportStorageManager,
) -> None:
    generate_export_use_case = GenerateExportUseCase(
        export_repository=SqlAlchemyExportRepository(session),
        migration_repository=SqlAlchemyMigrationRepository(session),
        migration_folder_repository=SqlAlchemyMigrationFolderRepository(session),
        migration_item_repository=SqlAlchemyMigrationItemRepository(session),
        audit_event_repository=SqlAlchemyAuditEventRepository(session),
        job_repository=SqlAlchemyJobRepository(session),
        export_storage=export_storage,
        clock=SystemClock(),
        export_ttl_hours=settings.export_ttl_hours,
    )
    process_use_case = ProcessGenerateExportJobUseCase(
        job_repository=SqlAlchemyJobRepository(session),
        export_repository=SqlAlchemyExportRepository(session),
        generate_export_use_case=generate_export_use_case,
        clock=SystemClock(),
    )
    # No network call involved (unlike every other job type here) — this
    # only ever reads already-persisted rows and writes a local file, so
    # there is no long-transaction concern to release a lock for.
    await process_use_case.execute(job, worker_id=worker_id, on_checkpoint=session.commit)


async def _process_expire_export_job(
    *, session: Session, job: Job, worker_id: str, export_storage: ExportStorageManager
) -> None:
    expire_export_use_case = ExpireExportUseCase(
        export_repository=SqlAlchemyExportRepository(session),
        export_storage=export_storage,
        clock=SystemClock(),
    )
    process_use_case = ProcessExpireExportJobUseCase(
        job_repository=SqlAlchemyJobRepository(session),
        expire_export_use_case=expire_export_use_case,
        clock=SystemClock(),
    )
    await process_use_case.execute(job, worker_id=worker_id, on_checkpoint=session.commit)


def main() -> None:
    asyncio.run(run())


if __name__ == "__main__":
    main()
