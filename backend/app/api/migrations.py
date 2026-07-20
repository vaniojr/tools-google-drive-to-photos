import json
import logging
from typing import Any

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse
from pydantic import BaseModel

from app.api.dependencies import (
    get_audit_timeline_use_case,
    get_cancel_migration_use_case,
    get_confirm_migration_use_case,
    get_create_migration_draft_use_case,
    get_current_user,
    get_export_for_download_use_case,
    get_generate_dry_run_use_case,
    get_list_exports_use_case,
    get_list_migrations_use_case,
    get_migration_items_use_case,
    get_migration_review_items_use_case,
    get_migration_use_case,
    get_request_export_use_case,
    get_retry_migration_folder_use_case,
    get_retry_migration_item_use_case,
    get_retry_migration_use_case,
)
from app.application.use_cases.cancel_migration import CancelMigrationUseCase
from app.application.use_cases.confirm_migration import ConfirmMigrationUseCase
from app.application.use_cases.create_migration_draft import (
    CreateMigrationDraftUseCase,
    SelectedFolder,
)
from app.application.use_cases.generate_dry_run import GenerateDryRunUseCase
from app.application.use_cases.get_audit_timeline import GetAuditTimelineUseCase
from app.application.use_cases.get_export_for_download import GetExportForDownloadUseCase
from app.application.use_cases.get_migration import GetMigrationUseCase, MigrationWithFolders
from app.application.use_cases.get_migration_items import GetMigrationItemsUseCase
from app.application.use_cases.get_migration_review_items import (
    GetMigrationReviewItemsUseCase,
)
from app.application.use_cases.list_exports import ListExportsUseCase
from app.application.use_cases.list_migrations import ListMigrationsUseCase
from app.application.use_cases.request_export import RequestExportUseCase
from app.application.use_cases.retry_migration import RetryMigrationUseCase
from app.application.use_cases.retry_migration_folder import RetryMigrationFolderUseCase
from app.application.use_cases.retry_migration_item import RetryMigrationItemUseCase
from app.domain.entities import Export, Migration, User
from app.domain.errors import NotFoundError

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/migrations", tags=["migrations"])


class SelectedFolderRequest(BaseModel):
    driveFolderId: str
    name: str


class CreateMigrationRequest(BaseModel):
    folders: list[SelectedFolderRequest]


class ConfirmMigrationRequest(BaseModel):
    confirmationVersion: int
    cleanupEnabled: bool


class MigrationFolderResponse(BaseModel):
    id: str
    googleDriveFolderId: str
    sourceName: str
    status: str
    totalFileCount: int
    supportedFileCount: int
    unsupportedFileCount: int
    totalBytes: int
    targetAlbumTitle: str | None


class DryRunFolderResponse(BaseModel):
    driveFolderId: str
    sourceName: str
    targetAlbumTitle: str | None
    supportedPhotos: int
    supportedVideos: int
    unsupportedFiles: int
    totalBytes: int


class DryRunResponse(BaseModel):
    version: int
    generatedAt: str
    folders: list[DryRunFolderResponse]
    warnings: list[str]
    cleanupEnabled: bool


class MigrationResponse(BaseModel):
    id: str
    status: str
    requestedFolderCount: int
    totalFolderCount: int
    totalFileCount: int
    supportedFileCount: int
    unsupportedFileCount: int
    completedFileCount: int
    failedFileCount: int
    cleanupFailedCount: int
    totalBytes: int
    processedBytes: int
    isCleanupEnabled: bool
    confirmationVersion: int | None
    dryRun: DryRunResponse | None
    folders: list[MigrationFolderResponse]


def _parse_dry_run(raw_snapshot: str | None) -> DryRunResponse | None:
    if raw_snapshot is None:
        return None
    snapshot: dict[str, Any] = json.loads(raw_snapshot)
    return DryRunResponse(
        version=snapshot["version"],
        generatedAt=snapshot["generated_at"],
        warnings=snapshot["warnings"],
        cleanupEnabled=snapshot["cleanup_enabled"],
        folders=[
            DryRunFolderResponse(
                driveFolderId=folder["drive_folder_id"],
                sourceName=folder["source_name"],
                targetAlbumTitle=folder["target_album_title"],
                supportedPhotos=folder["supported_photos"],
                supportedVideos=folder["supported_videos"],
                unsupportedFiles=folder["unsupported_files"],
                totalBytes=folder["total_bytes"],
            )
            for folder in snapshot["folders"]
        ],
    )


def _to_response(result: MigrationWithFolders) -> MigrationResponse:
    migration = result.migration
    return MigrationResponse(
        id=migration.id,
        status=migration.status,
        requestedFolderCount=migration.requested_folder_count,
        totalFolderCount=migration.total_folder_count,
        totalFileCount=migration.total_file_count,
        supportedFileCount=migration.supported_file_count,
        unsupportedFileCount=migration.unsupported_file_count,
        completedFileCount=migration.completed_file_count,
        failedFileCount=migration.failed_file_count,
        cleanupFailedCount=migration.cleanup_failed_count,
        totalBytes=migration.total_bytes,
        processedBytes=migration.processed_bytes,
        isCleanupEnabled=migration.is_cleanup_enabled,
        confirmationVersion=migration.confirmation_version,
        dryRun=_parse_dry_run(migration.dry_run_snapshot),
        folders=[
            MigrationFolderResponse(
                id=folder.id,
                googleDriveFolderId=folder.google_drive_folder_id,
                sourceName=folder.source_name,
                status=folder.status,
                totalFileCount=folder.total_file_count,
                supportedFileCount=folder.supported_file_count,
                unsupportedFileCount=folder.unsupported_file_count,
                totalBytes=folder.total_bytes,
                targetAlbumTitle=folder.target_album_title,
            )
            for folder in result.folders
        ],
    )


@router.post("", status_code=201)
def create_migration(
    body: CreateMigrationRequest,
    user: User = Depends(get_current_user),
    create_use_case: CreateMigrationDraftUseCase = Depends(get_create_migration_draft_use_case),
    get_use_case: GetMigrationUseCase = Depends(get_migration_use_case),
) -> MigrationResponse:
    """Creates a migration draft and immediately queues one inventory job
    per folder (06-fluxos.md SS7). No Drive file is uploaded, and no album
    or Photos resource is created."""
    migration = create_use_case.execute(
        user_id=user.id,
        selected_folders=[
            SelectedFolder(drive_folder_id=folder.driveFolderId, name=folder.name)
            for folder in body.folders
        ],
    )
    logger.info(
        "migration_created",
        extra={"migration_id": migration.id, "folder_count": migration.requested_folder_count},
    )
    result = get_use_case.execute(migration_id=migration.id, user_id=user.id)
    return _to_response(result)


class MigrationSummaryResponse(BaseModel):
    id: str
    status: str
    totalFolderCount: int
    totalFileCount: int
    supportedFileCount: int
    unsupportedFileCount: int
    completedFileCount: int
    failedFileCount: int
    cleanupFailedCount: int
    isCleanupEnabled: bool
    createdAt: str
    completedAt: str | None


class MigrationsPageResponse(BaseModel):
    migrations: list[MigrationSummaryResponse]
    totalCount: int


def _to_summary_response(migration: Migration) -> MigrationSummaryResponse:
    return MigrationSummaryResponse(
        id=migration.id,
        status=migration.status,
        totalFolderCount=migration.total_folder_count,
        totalFileCount=migration.total_file_count,
        supportedFileCount=migration.supported_file_count,
        unsupportedFileCount=migration.unsupported_file_count,
        completedFileCount=migration.completed_file_count,
        failedFileCount=migration.failed_file_count,
        cleanupFailedCount=migration.cleanup_failed_count,
        isCleanupEnabled=migration.is_cleanup_enabled,
        createdAt=migration.created_at.isoformat(),
        completedAt=migration.completed_at.isoformat() if migration.completed_at else None,
    )


@router.get("")
def list_migrations(
    limit: int = 20,
    offset: int = 0,
    user: User = Depends(get_current_user),
    use_case: ListMigrationsUseCase = Depends(get_list_migrations_use_case),
) -> MigrationsPageResponse:
    """Migration history, newest first (07-roadmap.md Phase 9, FR-017) —
    paginated rather than returned in full, same reasoning as the
    per-folder items endpoint (a long-lived account can accumulate many
    migrations). Deliberately a lighter response than `MigrationResponse`
    (no folders/dry-run payload) since this is a list, not a detail view."""
    page = use_case.execute(user_id=user.id, limit=limit, offset=offset)
    return MigrationsPageResponse(
        migrations=[_to_summary_response(migration) for migration in page.migrations],
        totalCount=page.total_count,
    )


@router.get("/{migration_id}")
def get_migration(
    migration_id: str,
    user: User = Depends(get_current_user),
    use_case: GetMigrationUseCase = Depends(get_migration_use_case),
) -> MigrationResponse:
    """Polled by the frontend to show inventory progress and results
    (07-roadmap.md Phase 3: no SSE/websocket until Phase 9)."""
    result = use_case.execute(migration_id=migration_id, user_id=user.id)
    return _to_response(result)


@router.post("/{migration_id}/dry-run")
def generate_dry_run(
    migration_id: str,
    user: User = Depends(get_current_user),
    generate_use_case: GenerateDryRunUseCase = Depends(get_generate_dry_run_use_case),
    get_use_case: GetMigrationUseCase = Depends(get_migration_use_case),
) -> MigrationResponse:
    """Generates (or regenerates) the dry run snapshot: planned album
    titles, warnings and estimated totals (07-roadmap.md Phase 4). Reads
    only already-persisted inventory data — no Drive or Photos call."""
    generate_use_case.execute(migration_id=migration_id, user_id=user.id)
    logger.info("dry_run_generated", extra={"migration_id": migration_id})
    result = get_use_case.execute(migration_id=migration_id, user_id=user.id)
    return _to_response(result)


@router.post("/{migration_id}/confirm")
def confirm_migration(
    migration_id: str,
    body: ConfirmMigrationRequest,
    user: User = Depends(get_current_user),
    confirm_use_case: ConfirmMigrationUseCase = Depends(get_confirm_migration_use_case),
    get_use_case: GetMigrationUseCase = Depends(get_migration_use_case),
) -> MigrationResponse:
    """Confirms the current dry run version, recording the user's final
    cleanup choice. Stops at `status = "confirmed"` — no execution job is
    created yet (Phase 5+)."""
    confirm_use_case.execute(
        migration_id=migration_id,
        user_id=user.id,
        confirmation_version=body.confirmationVersion,
        cleanup_enabled=body.cleanupEnabled,
    )
    logger.info("migration_confirmed", extra={"migration_id": migration_id})
    result = get_use_case.execute(migration_id=migration_id, user_id=user.id)
    return _to_response(result)


@router.post("/{migration_id}/cancel")
def cancel_migration(
    migration_id: str,
    user: User = Depends(get_current_user),
    cancel_use_case: CancelMigrationUseCase = Depends(get_cancel_migration_use_case),
    get_use_case: GetMigrationUseCase = Depends(get_migration_use_case),
) -> MigrationResponse:
    """Cancels a migration (06-fluxos.md SS10/SS22). Before confirmation
    this is immediate; once `queued`/`running`, it instead requests
    cancellation and finalizes once nothing is left in flight
    (07-roadmap.md Phase 8)."""
    cancel_use_case.execute(migration_id=migration_id, user_id=user.id)
    logger.info("migration_cancelled", extra={"migration_id": migration_id})
    result = get_use_case.execute(migration_id=migration_id, user_id=user.id)
    return _to_response(result)


@router.post("/{migration_id}/retry")
def retry_migration(
    migration_id: str,
    user: User = Depends(get_current_user),
    retry_use_case: RetryMigrationUseCase = Depends(get_retry_migration_use_case),
    get_use_case: GetMigrationUseCase = Depends(get_migration_use_case),
) -> MigrationResponse:
    """Retries every eligible folder in a `failed`/`partially_completed`
    migration (07-roadmap.md Phase 8, FR-016). Completed folders are left
    untouched."""
    retry_use_case.execute(migration_id=migration_id, user_id=user.id)
    logger.info("migration_retry_requested", extra={"migration_id": migration_id})
    result = get_use_case.execute(migration_id=migration_id, user_id=user.id)
    return _to_response(result)


@router.post("/{migration_id}/folders/{folder_id}/retry")
def retry_migration_folder(
    migration_id: str,
    folder_id: str,
    user: User = Depends(get_current_user),
    retry_use_case: RetryMigrationFolderUseCase = Depends(get_retry_migration_folder_use_case),
    get_use_case: GetMigrationUseCase = Depends(get_migration_use_case),
) -> MigrationResponse:
    """Retries one folder: reuses its already-created album if one exists,
    otherwise retries album creation itself; only its eligible items are
    (re-)scheduled (07-roadmap.md Phase 8, 08-testes.md SS22)."""
    retry_use_case.execute(
        migration_id=migration_id, migration_folder_id=folder_id, user_id=user.id
    )
    logger.info(
        "folder_retry_requested", extra={"migration_id": migration_id, "folder_id": folder_id}
    )
    result = get_use_case.execute(migration_id=migration_id, user_id=user.id)
    return _to_response(result)


class MigrationItemResponse(BaseModel):
    id: str
    googleDriveFileId: str
    fileName: str
    compatibilityStatus: str
    status: str
    sizeBytes: int | None
    lastErrorCode: str | None
    lastErrorMessage: str | None
    isRetryable: bool


@router.get("/{migration_id}/folders/{folder_id}/items")
def get_migration_items(
    migration_id: str,
    folder_id: str,
    limit: int = 100,
    offset: int = 0,
    user: User = Depends(get_current_user),
    use_case: GetMigrationItemsUseCase = Depends(get_migration_items_use_case),
) -> list[MigrationItemResponse]:
    """Per-file progress, lazy-loaded a page at a time (07-roadmap.md
    Phase 6) — never inlined on the main migration response, which a
    folder with thousands of files would otherwise bloat."""
    items = use_case.execute(
        migration_id=migration_id,
        folder_id=folder_id,
        user_id=user.id,
        limit=limit,
        offset=offset,
    )
    return [
        MigrationItemResponse(
            id=item.id,
            googleDriveFileId=item.google_drive_file_id,
            fileName=item.file_name,
            compatibilityStatus=item.compatibility_status,
            status=item.status,
            sizeBytes=item.size_bytes,
            lastErrorCode=item.last_error_code,
            lastErrorMessage=item.last_error_message,
            isRetryable=item.is_retryable,
        )
        for item in items
    ]


@router.post("/{migration_id}/items/{item_id}/retry")
def retry_migration_item(
    migration_id: str,
    item_id: str,
    user: User = Depends(get_current_user),
    retry_use_case: RetryMigrationItemUseCase = Depends(get_retry_migration_item_use_case),
) -> MigrationItemResponse:
    """Retries one eligible item — `failed`, `uploaded_cleanup_failed`, or
    (accepting the small documented duplicate-media risk the frontend's
    manual action panel discloses) `manual_action_required`
    (07-roadmap.md Phase 8, FR-016, DEC-058)."""
    item = retry_use_case.execute(
        migration_id=migration_id, migration_item_id=item_id, user_id=user.id
    )
    logger.info("item_retry_requested", extra={"migration_id": migration_id, "item_id": item_id})
    return MigrationItemResponse(
        id=item.id,
        googleDriveFileId=item.google_drive_file_id,
        fileName=item.file_name,
        compatibilityStatus=item.compatibility_status,
        status=item.status,
        sizeBytes=item.size_bytes,
        lastErrorCode=item.last_error_code,
        lastErrorMessage=item.last_error_message,
        isRetryable=item.is_retryable,
    )


class MigrationReviewItemResponse(BaseModel):
    id: str
    migrationFolderId: str
    folderSourceName: str
    googleDriveFileId: str
    fileName: str
    compatibilityStatus: str
    status: str
    sizeBytes: int | None
    lastErrorCode: str | None
    lastErrorMessage: str | None
    isRetryable: bool


class MigrationReviewItemsPageResponse(BaseModel):
    items: list[MigrationReviewItemResponse]
    totalCount: int


@router.get("/{migration_id}/review-items")
def get_migration_review_items(
    migration_id: str,
    kind: str,
    limit: int = 100,
    offset: int = 0,
    user: User = Depends(get_current_user),
    use_case: GetMigrationReviewItemsUseCase = Depends(get_migration_review_items_use_case),
) -> MigrationReviewItemsPageResponse:
    """Cross-folder "Error panel"/"Unsupported file panel"
    (07-roadmap.md Phase 9) — `kind` is `"errors"` or `"unsupported"`.
    Unlike the per-folder items endpoint, the user never has to expand
    every folder to find what needs review."""
    page = use_case.execute(
        migration_id=migration_id, user_id=user.id, kind=kind, limit=limit, offset=offset
    )
    return MigrationReviewItemsPageResponse(
        items=[
            MigrationReviewItemResponse(
                id=entry.item.id,
                migrationFolderId=entry.migration_folder_id,
                folderSourceName=entry.folder_source_name,
                googleDriveFileId=entry.item.google_drive_file_id,
                fileName=entry.item.file_name,
                compatibilityStatus=entry.item.compatibility_status,
                status=entry.item.status,
                sizeBytes=entry.item.size_bytes,
                lastErrorCode=entry.item.last_error_code,
                lastErrorMessage=entry.item.last_error_message,
                isRetryable=entry.item.is_retryable,
            )
            for entry in page.items
        ],
        totalCount=page.total_count,
    )


class AuditTimelineEventResponse(BaseModel):
    id: str
    eventType: str
    createdAt: str
    migrationFolderId: str | None
    migrationItemId: str | None
    message: str | None


class AuditTimelinePageResponse(BaseModel):
    events: list[AuditTimelineEventResponse]
    totalCount: int


@router.get("/{migration_id}/audit-timeline")
def get_audit_timeline(
    migration_id: str,
    limit: int = 100,
    offset: int = 0,
    user: User = Depends(get_current_user),
    use_case: GetAuditTimelineUseCase = Depends(get_audit_timeline_use_case),
) -> AuditTimelinePageResponse:
    """The migration's immutable audit trail, newest first
    (07-roadmap.md Phase 9 "Audit timeline")."""
    page = use_case.execute(migration_id=migration_id, user_id=user.id, limit=limit, offset=offset)
    return AuditTimelinePageResponse(
        events=[
            AuditTimelineEventResponse(
                id=event.id,
                eventType=event.event_type,
                createdAt=event.created_at.isoformat(),
                migrationFolderId=event.migration_folder_id,
                migrationItemId=event.migration_item_id,
                message=event.message,
            )
            for event in page.events
        ],
        totalCount=page.total_count,
    )


class CreateExportRequest(BaseModel):
    exportType: str


class ExportResponse(BaseModel):
    id: str
    migrationId: str
    exportType: str
    status: str
    fileName: str | None
    sizeBytes: int | None
    expiresAt: str | None
    lastErrorMessage: str | None
    createdAt: str
    completedAt: str | None


def _to_export_response(export: Export) -> ExportResponse:
    return ExportResponse(
        id=export.id,
        migrationId=export.migration_id,
        exportType=export.export_type,
        status=export.status,
        fileName=export.file_name,
        sizeBytes=export.size_bytes,
        expiresAt=export.expires_at.isoformat() if export.expires_at else None,
        lastErrorMessage=export.last_error_message,
        createdAt=export.created_at.isoformat(),
        completedAt=export.completed_at.isoformat() if export.completed_at else None,
    )


@router.post("/{migration_id}/exports", status_code=201)
def request_export(
    migration_id: str,
    body: CreateExportRequest,
    user: User = Depends(get_current_user),
    use_case: RequestExportUseCase = Depends(get_request_export_use_case),
) -> ExportResponse:
    """Requests a CSV report (07-roadmap.md Phase 9 "CSV exports") — this
    only creates the `pending` row and queues generation; the file itself
    is produced asynchronously by the worker (`generate_export` job)."""
    export = use_case.execute(
        migration_id=migration_id, user_id=user.id, export_type=body.exportType
    )
    logger.info(
        "export_requested",
        extra={
            "migration_id": migration_id,
            "export_id": export.id,
            "export_type": export.export_type,
        },
    )
    return _to_export_response(export)


@router.get("/{migration_id}/exports")
def list_exports(
    migration_id: str,
    user: User = Depends(get_current_user),
    use_case: ListExportsUseCase = Depends(get_list_exports_use_case),
) -> list[ExportResponse]:
    """Every export generated for one migration, newest first
    (07-roadmap.md Phase 9 "CSV exports")."""
    exports = use_case.execute(migration_id=migration_id, user_id=user.id)
    return [_to_export_response(export) for export in exports]


@router.get("/{migration_id}/exports/{export_id}/download")
def download_export(
    migration_id: str,
    export_id: str,
    user: User = Depends(get_current_user),
    use_case: GetExportForDownloadUseCase = Depends(get_export_for_download_use_case),
) -> FileResponse:
    """Streams the generated CSV file (05-modelo-dados.md SS20: "The API
    must validate export ownership before allowing download."). `migration_id`
    is only used for URL nesting — ownership is enforced against the
    caller's own user id, never trusted from the path."""
    export = use_case.execute(export_id=export_id, user_id=user.id)
    if export.storage_path is None:
        # Structurally shouldn't happen: GetExportForDownloadUseCase only
        # returns `ready` exports, and `mark_ready` always sets this.
        raise NotFoundError(f"Export {export_id} has no file.", code="EXPORT_NOT_FOUND")
    return FileResponse(
        export.storage_path,
        media_type=export.mime_type or "text/csv",
        filename=export.file_name or "export.csv",
    )
