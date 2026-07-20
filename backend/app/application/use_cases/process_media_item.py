import asyncio
import hashlib
import uuid
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from app.application.services.google_access_token_service import GoogleAccessTokenService
from app.application.use_cases.recalculate_upload_progress import RecalculateUploadProgressUseCase
from app.domain.clock import Clock
from app.domain.entities import (
    SUCCESSFULLY_UPLOADED_ITEM_STATUSES,
    AuditEvent,
    Job,
    Migration,
    MigrationItem,
)
from app.domain.errors import ConflictError, NotFoundError, TemporaryProviderError
from app.domain.repositories import (
    AlbumRepository,
    ApplicationSettingsRepository,
    AuditEventRepository,
    JobRepository,
    MigrationFolderRepository,
    MigrationItemRepository,
    MigrationRepository,
)
from app.infrastructure.storage.temporary_storage import TemporaryStorageManager
from app.integrations.google.drive_port import GoogleDrivePort
from app.integrations.google.photos_port import GooglePhotosPort

CLEANUP_DRIVE_ITEM_JOB_TYPE = "cleanup_drive_item"

# 09-google-api.md SS45.1: Google requires resumable chunks aligned to
# X-Goog-Upload-Chunk-Granularity when the server returns one; this is the
# fallback used only if it does not.
_DEFAULT_CHUNK_SIZE = 8 * 1024 * 1024


class ProcessMediaItemUseCase:
    """Downloads one migration item from Drive, uploads it to Google
    Photos, and creates its media item inside the folder's album, in the
    mandatory order from 09-google-api.md SS73. Reaching `status =
    "uploaded"` is the safety boundary the Drive Trash precondition depends
    on (SS35: "audit success record exists") — this use case commits the
    `item_confirmation_persisted` audit event itself, right there, then
    hands off to a `cleanup_drive_item` job (07-roadmap.md Phase 7) when
    the migration has cleanup enabled, or marks the item `completed`
    directly when it does not.

    Raises on any failure *before* `create_media_item` is attempted —
    turning that into a scheduled retry or a terminal failure is
    `ProcessMediaItemJobUseCase`'s job, not this one's. A failure *at or
    after* `create_media_item`, in contrast, is handled directly here: it
    is the "Critical Ambiguity Window" (09-google-api.md SS71) where Google
    may have already created the media item despite the local failure.
    Unlike albums (DEC-051/SS72), there is no documented way to search
    media items by correlation, so no reconciliation is attempted — the
    item goes straight to `manual_action_required` rather than risk a
    duplicate upload from a blind retry.
    """

    def __init__(
        self,
        *,
        migration_repository: MigrationRepository,
        migration_folder_repository: MigrationFolderRepository,
        migration_item_repository: MigrationItemRepository,
        album_repository: AlbumRepository,
        audit_event_repository: AuditEventRepository,
        job_repository: JobRepository,
        application_settings_repository: ApplicationSettingsRepository,
        drive_port: GoogleDrivePort,
        photos_port: GooglePhotosPort,
        token_service: GoogleAccessTokenService,
        temporary_storage: TemporaryStorageManager,
        recalculate_progress_use_case: RecalculateUploadProgressUseCase,
        media_creation_lock_provider: Callable[[str], asyncio.Lock],
        resumable_threshold_bytes: int,
        default_max_attempts: int,
        clock: Clock,
    ) -> None:
        self._migrations = migration_repository
        self._migration_folders = migration_folder_repository
        self._migration_items = migration_item_repository
        self._albums = album_repository
        self._audit_events = audit_event_repository
        self._jobs = job_repository
        self._settings = application_settings_repository
        self._drive_port = drive_port
        self._photos_port = photos_port
        self._token_service = token_service
        self._temp_storage = temporary_storage
        self._recalculate_progress = recalculate_progress_use_case
        self._media_creation_lock_provider = media_creation_lock_provider
        self._resumable_threshold_bytes = resumable_threshold_bytes
        self._default_max_attempts = default_max_attempts
        self._clock = clock

    async def execute(
        self, *, migration_item_id: str, on_checkpoint: Callable[[], None] | None = None
    ) -> None:
        """`on_checkpoint` commits the caller's session after each state
        transition below (the worker passes `session.commit`). Without it,
        one item's entire download-upload-create sequence — several real
        network round-trips — would run inside a single uncommitted
        transaction, holding SQLite's one write lock long enough to block
        unrelated writes elsewhere (10-coding-standards.md SS12 "avoid long
        transactions"; this is what `on_progress` already does for
        `InventoryFolderUseCase` in Phase 3)."""

        def _checkpoint() -> None:
            if on_checkpoint is not None:
                on_checkpoint()

        item = self._migration_items.get_by_id(migration_item_id)
        if item is None:
            raise NotFoundError(
                f"Migration item {migration_item_id} does not exist.",
                code="MIGRATION_ITEM_NOT_FOUND",
            )
        if item.status in SUCCESSFULLY_UPLOADED_ITEM_STATUSES:
            # Already done — idempotent no-op if this ever re-executes. Once
            # an item reaches `uploaded` it belongs to the separate
            # `cleanup_drive_item` job, not this one.
            return

        folder = self._migration_folders.get_by_id(item.migration_folder_id)
        if folder is None:
            raise NotFoundError(
                f"Migration folder {item.migration_folder_id} does not exist.",
                code="MIGRATION_FOLDER_NOT_FOUND",
            )
        if folder.target_album_id is None:
            # Structurally shouldn't happen: CreateAlbumUseCase only queues
            # item jobs after the folder's album is already persisted.
            raise ConflictError("Folder has no album yet.", code="MIGRATION_FOLDER_NOT_FOUND")
        # `folder.target_album_id` is our own internal `app_albums.id` (an
        # FK, per 05-modelo-dados.md SS14) — never Google's album id. It
        # must be resolved through `AppAlbum.google_photos_album_id` before
        # being sent to Google; passing the internal UUID directly is what
        # caused every `create_media_item` call to fail with a real
        # `400 Bad Request` during Phase 6 manual validation.
        album = self._albums.get_by_id(folder.target_album_id)
        if album is None:
            raise NotFoundError(
                f"Album {folder.target_album_id} does not exist.", code="MIGRATION_FOLDER_NOT_FOUND"
            )
        migration = self._migrations.get_by_id(folder.migration_id)
        if migration is None:
            raise NotFoundError(
                f"Migration {folder.migration_id} does not exist.", code="MIGRATION_NOT_FOUND"
            )

        access_token = await self._token_service.get_valid_access_token(migration.user_id)
        temp_path = self._temp_storage.path_for(migration_id=migration.id, item_id=item.id)

        try:
            now = self._clock.now()
            item.start_download(now)
            self._migration_items.update(item)
            _checkpoint()

            self._temp_storage.check_capacity(additional_bytes=item.size_bytes or 0)
            actual_size, actual_md5 = await self._download_to_temp_file(
                access_token=access_token, drive_file_id=item.google_drive_file_id, path=temp_path
            )
            self._verify_integrity(item, actual_size=actual_size, actual_md5=actual_md5)

            item.start_upload(self._clock.now())
            self._migration_items.update(item)
            self._append_audit_event(
                event_type="item_upload_started", migration=migration, item=item
            )
            _checkpoint()
            mime_type = item.mime_type or "application/octet-stream"
            upload_token = await self._upload(
                access_token=access_token, mime_type=mime_type, path=temp_path, size=actual_size
            )

            item.start_creating_media_item(self._clock.now())
            self._migration_items.update(item)
            _checkpoint()

            try:
                lock = self._media_creation_lock_provider(migration.user_id)
                async with lock:
                    media_item = await self._photos_port.create_media_item(
                        access_token=access_token,
                        album_id=album.google_photos_album_id,
                        upload_token=upload_token,
                        file_name=item.file_name,
                    )
            except TemporaryProviderError as error:
                item.mark_manual_action_required(
                    error_code=error.code, error_message=error.message, now=self._clock.now()
                )
                self._migration_items.update(item)
                self._recalculate_progress.execute(migration_folder_id=folder.id)
                _checkpoint()
                return

            item.record_media_item_created(
                media_item_id=media_item.id,
                product_url=media_item.product_url,
                now=self._clock.now(),
            )
            self._migration_items.update(item)
            self._append_audit_event(
                event_type="item_media_created", migration=migration, item=item
            )
            _checkpoint()

            now = self._clock.now()
            item.mark_uploaded(now)
            self._migration_items.update(item)
            # Committed before any Drive cleanup may be requested
            # (09-google-api.md SS34/SS35 "audit success record exists") —
            # the required order is media item created -> ID persisted ->
            # audit event committed -> Drive source moved to Trash.
            self._append_audit_event(
                event_type="item_confirmation_persisted", migration=migration, item=item
            )
            self._recalculate_progress.execute(migration_folder_id=folder.id)
            # Re-read the folder's just-recomputed counter rather than
            # incrementing `album.media_item_count` in place — see
            # `AppAlbum.apply_media_item_count`'s docstring for why an
            # in-place increment loses updates under worker concurrency.
            # Valid 1:1 today: `CreateAlbumUseCase` always creates a new
            # album per folder, never reuses one across folders/migrations.
            refreshed_folder = self._migration_folders.get_by_id(folder.id)
            if refreshed_folder is not None:
                album.apply_media_item_count(
                    media_item_count=refreshed_folder.completed_file_count, now=now
                )
                self._albums.update(album)

            if migration.is_cleanup_enabled:
                self._queue_cleanup_job(item=item, migration=migration, now=now)
            else:
                # Nothing left to do for this item when cleanup was not
                # approved — it goes straight to its terminal state
                # (05-modelo-dados.md SS15: `completed` covers "and, when
                # enabled, cleaned from Drive").
                item.mark_completed(now)
                self._migration_items.update(item)
                self._recalculate_progress.execute(migration_folder_id=folder.id)
            _checkpoint()
        finally:
            # Always removed, success or failure (DEC-022) — never derived
            # from the original Drive filename in the first place, so
            # nothing here depends on `item.file_name`.
            self._temp_storage.delete(temp_path)

    def _queue_cleanup_job(
        self, *, item: MigrationItem, migration: Migration, now: datetime
    ) -> None:
        settings = self._settings.get_by_user_id(migration.user_id)
        max_attempts = settings.max_retry_attempts if settings else self._default_max_attempts
        self._jobs.create(
            Job(
                id=str(uuid.uuid4()),
                user_id=migration.user_id,
                migration_id=migration.id,
                migration_folder_id=item.migration_folder_id,
                migration_item_id=item.id,
                job_type=CLEANUP_DRIVE_ITEM_JOB_TYPE,
                status="pending",
                priority=0,
                attempt_count=0,
                max_attempts=max_attempts,
                available_at=now,
                created_at=now,
                updated_at=now,
            )
        )

    def _append_audit_event(
        self, *, event_type: str, migration: Migration, item: MigrationItem
    ) -> None:
        self._audit_events.append(
            AuditEvent(
                id=str(uuid.uuid4()),
                event_type=event_type,
                created_at=self._clock.now(),
                user_id=migration.user_id,
                migration_id=migration.id,
                migration_folder_id=item.migration_folder_id,
                migration_item_id=item.id,
                new_status=item.status,
            )
        )

    async def _download_to_temp_file(
        self, *, access_token: str, drive_file_id: str, path: Path
    ) -> tuple[int, str]:
        hasher = hashlib.md5()
        total_bytes = 0
        with path.open("wb") as handle:
            async for chunk in self._drive_port.download_file(
                access_token=access_token, file_id=drive_file_id
            ):
                handle.write(chunk)
                hasher.update(chunk)
                total_bytes += len(chunk)
        return total_bytes, hasher.hexdigest()

    def _verify_integrity(self, item: MigrationItem, *, actual_size: int, actual_md5: str) -> None:
        if item.size_bytes is not None and actual_size != item.size_bytes:
            raise TemporaryProviderError(
                "Downloaded file size did not match Drive metadata.",
                code="DRIVE_DOWNLOAD_FAILED",
            )
        # Not every Drive resource provides an MD5 checksum (09-google-api.md
        # SS33) — its absence must not invalidate an otherwise-good download.
        if item.checksum_md5 is not None and actual_md5 != item.checksum_md5:
            raise TemporaryProviderError(
                "Downloaded file checksum did not match Drive metadata.",
                code="DRIVE_DOWNLOAD_FAILED",
            )

    async def _upload(self, *, access_token: str, mime_type: str, path: Path, size: int) -> str:
        if size < self._resumable_threshold_bytes:
            content = path.read_bytes()
            return await self._photos_port.upload_bytes(
                access_token=access_token, mime_type=mime_type, content=content
            )

        session = await self._photos_port.start_resumable_upload(
            access_token=access_token, mime_type=mime_type, total_bytes=size
        )
        chunk_size = session.chunk_granularity or _DEFAULT_CHUNK_SIZE
        upload_token: str | None = None
        with path.open("rb") as handle:
            offset = 0
            while offset < size:
                chunk = handle.read(chunk_size)
                is_final = offset + len(chunk) >= size
                upload_token = await self._photos_port.upload_resumable_chunk(
                    access_token=access_token,
                    upload_url=session.upload_url,
                    chunk=chunk,
                    offset=offset,
                    is_final=is_final,
                )
                offset += len(chunk)
        if upload_token is None:
            raise TemporaryProviderError(
                "Resumable upload did not return an upload token.", code="PHOTOS_UPLOAD_FAILED"
            )
        return upload_token
