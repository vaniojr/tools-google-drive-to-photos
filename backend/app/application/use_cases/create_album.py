import uuid
from collections.abc import Callable

from app.application.services.google_access_token_service import GoogleAccessTokenService
from app.domain.clock import Clock
from app.domain.entities import AppAlbum, Job, Migration, MigrationFolder
from app.domain.errors import ConflictError, NotFoundError, TemporaryProviderError
from app.domain.repositories import (
    AlbumRepository,
    ApplicationSettingsRepository,
    JobRepository,
    MigrationFolderRepository,
    MigrationItemRepository,
    MigrationRepository,
)
from app.integrations.google.photos_port import GooglePhotosPort

PROCESS_MEDIA_ITEM_JOB_TYPE = "process_media_item"
_READY_COMPATIBILITY_STATUSES = frozenset({"supported_photo", "supported_video"})


class CreateAlbumUseCase:
    """Creates (or reuses) the Google Photos album for one migration folder
    (07-roadmap.md Phase 5, 06-fluxos.md SS12), then immediately queues one
    `process_media_item` job per supported item in that folder
    (07-roadmap.md Phase 6) — media item creation needs the album's id
    (09-google-api.md SS49), so items can never be queued before their
    folder's album exists. Raises on any Photos/infrastructure failure
    instead of catching them — turning a failure into a scheduled retry or
    a terminal failure is `ProcessCreateAlbumJobUseCase`'s job, not this
    one's.
    """

    def __init__(
        self,
        *,
        migration_repository: MigrationRepository,
        migration_folder_repository: MigrationFolderRepository,
        migration_item_repository: MigrationItemRepository,
        album_repository: AlbumRepository,
        job_repository: JobRepository,
        application_settings_repository: ApplicationSettingsRepository,
        photos_port: GooglePhotosPort,
        token_service: GoogleAccessTokenService,
        clock: Clock,
        default_max_attempts: int,
    ) -> None:
        self._migrations = migration_repository
        self._migration_folders = migration_folder_repository
        self._migration_items = migration_item_repository
        self._albums = album_repository
        self._jobs = job_repository
        self._settings = application_settings_repository
        self._photos_port = photos_port
        self._token_service = token_service
        self._clock = clock
        self._default_max_attempts = default_max_attempts

    async def execute(
        self, *, migration_folder_id: str, on_checkpoint: Callable[[], None] | None = None
    ) -> None:
        """`on_checkpoint` (the worker passes `session.commit`) releases
        SQLite's write lock before each Photos network call — otherwise
        this job's transaction would stay open for the whole call and
        block unrelated writes (see `ProcessMediaItemUseCase`'s docstring
        for the full explanation; the same issue applies here)."""

        def _checkpoint() -> None:
            if on_checkpoint is not None:
                on_checkpoint()

        folder = self._migration_folders.get_by_id(migration_folder_id)
        if folder is None:
            raise NotFoundError(
                f"Migration folder {migration_folder_id} does not exist.",
                code="MIGRATION_FOLDER_NOT_FOUND",
            )
        migration = self._migrations.get_by_id(folder.migration_id)
        if migration is None:
            raise NotFoundError(
                f"Migration {folder.migration_id} does not exist.", code="MIGRATION_NOT_FOUND"
            )

        now = self._clock.now()
        if migration.status == "queued":
            migration.start_running(now)
            self._migrations.update(migration)

        # `target_album_id` is the durable signal that album creation
        # already succeeded — checked instead of `folder.status`, so a
        # retry that crashed after this step persists but before item jobs
        # were queued skips straight to queueing instead of creating a
        # second, duplicate album (the item-queueing loop below is itself
        # idempotent, see its own guard).
        if folder.target_album_id is None:
            if folder.target_album_title is None:
                # Structurally shouldn't happen: ConfirmMigrationUseCase
                # always sets this for every folder it creates a job for.
                raise ConflictError(
                    "Folder has no planned album title.", code="MIGRATION_FOLDER_NOT_FOUND"
                )

            folder.start_album_creation(now)
            self._migration_folders.update(folder)
            _checkpoint()

            access_token = await self._token_service.get_valid_access_token(migration.user_id)
            album = await self._create_or_reconcile(
                user_id=migration.user_id,
                access_token=access_token,
                planned_title=folder.target_album_title,
                drive_folder_id=folder.google_drive_folder_id,
                drive_folder_name=folder.source_name,
            )

            folder.complete_album_creation(
                album_id=album.id, album_title=album.title, now=self._clock.now()
            )
            # Persisted immediately — narrows the crash window in which the
            # album exists at Google but this folder does not yet know it.
            self._migration_folders.update(folder)
            _checkpoint()

        self._queue_item_jobs(folder=folder, migration=migration)
        if folder.status != "processing":
            folder.start_processing(self._clock.now())
            self._migration_folders.update(folder)

    def _queue_item_jobs(self, *, folder: MigrationFolder, migration: Migration) -> None:
        now = self._clock.now()
        settings = self._settings.get_by_user_id(migration.user_id)
        max_attempts = settings.max_retry_attempts if settings else self._default_max_attempts

        for item in self._migration_items.list_by_folder_id(folder.id):
            if item.compatibility_status not in _READY_COMPATIBILITY_STATUSES:
                continue
            if item.status != "discovered":
                continue  # Already queued by a previous, partially-completed attempt.

            item.mark_ready(now)
            self._migration_items.update(item)

            self._jobs.create(
                Job(
                    id=str(uuid.uuid4()),
                    user_id=migration.user_id,
                    migration_id=migration.id,
                    migration_folder_id=folder.id,
                    migration_item_id=item.id,
                    job_type=PROCESS_MEDIA_ITEM_JOB_TYPE,
                    status="pending",
                    priority=0,
                    attempt_count=0,
                    max_attempts=max_attempts,
                    available_at=now,
                    created_at=now,
                    updated_at=now,
                )
            )

    async def _create_or_reconcile(
        self,
        *,
        user_id: str,
        access_token: str,
        planned_title: str,
        drive_folder_id: str,
        drive_folder_name: str,
    ) -> AppAlbum:
        try:
            created = await self._photos_port.create_album(
                access_token=access_token, title=planned_title
            )
        except TemporaryProviderError:
            # Ambiguous: the request may have reached Google despite the
            # local failure (09-google-api.md SS72 "Album Creation
            # Ambiguity"). Reconcile before deciding whether to let this
            # propagate into a retry.
            reconciled = await self._reconcile_after_uncertain_result(
                user_id=user_id,
                access_token=access_token,
                planned_title=planned_title,
                drive_folder_id=drive_folder_id,
                drive_folder_name=drive_folder_name,
            )
            if reconciled is not None:
                return reconciled
            raise

        return self._persist_album(
            user_id=user_id,
            google_photos_album_id=created.id,
            title=created.title,
            drive_folder_id=drive_folder_id,
            drive_folder_name=drive_folder_name,
        )

    async def _reconcile_after_uncertain_result(
        self,
        *,
        user_id: str,
        access_token: str,
        planned_title: str,
        drive_folder_id: str,
        drive_folder_name: str,
    ) -> AppAlbum | None:
        page = await self._photos_port.list_app_created_albums(access_token=access_token)
        for candidate in page.albums:
            if candidate.title != planned_title:
                continue
            if self._albums.get_by_google_photos_album_id(user_id, candidate.id) is not None:
                continue  # Already linked to a different folder locally — never steal it.
            return self._persist_album(
                user_id=user_id,
                google_photos_album_id=candidate.id,
                title=candidate.title,
                drive_folder_id=drive_folder_id,
                drive_folder_name=drive_folder_name,
            )
        return None

    def _persist_album(
        self,
        *,
        user_id: str,
        google_photos_album_id: str,
        title: str,
        drive_folder_id: str,
        drive_folder_name: str,
    ) -> AppAlbum:
        now = self._clock.now()
        album = AppAlbum(
            id=str(uuid.uuid4()),
            user_id=user_id,
            google_photos_album_id=google_photos_album_id,
            title=title,
            media_item_count=0,
            status="active",
            source_drive_folder_id=drive_folder_id,
            source_drive_folder_name=drive_folder_name,
            last_synced_at=now,
            created_at=now,
            updated_at=now,
        )
        self._albums.create(album)
        return album
