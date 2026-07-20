import uuid
from datetime import timedelta

from app.application.services.csv_export import write_csv
from app.application.use_cases.get_migration_review_items import (
    ERROR_ITEM_STATUSES,
    UNSUPPORTED_ITEM_STATUSES,
)
from app.domain.clock import Clock
from app.domain.entities import Export, Job, MigrationItem
from app.domain.errors import InfrastructureError, NotFoundError, ValidationError
from app.domain.repositories import (
    AuditEventRepository,
    ExportRepository,
    JobRepository,
    MigrationFolderRepository,
    MigrationItemRepository,
    MigrationRepository,
)
from app.infrastructure.storage.export_storage import ExportStorageManager

MANUAL_ACTION_ITEM_STATUSES = frozenset({"manual_action_required"})
EXPIRE_EXPORT_JOB_TYPE = "expire_export"
_EXPIRE_JOB_MAX_ATTEMPTS = 3

_CSV_COLUMN_HEADERS: dict[str, list[str]] = {
    "unsupported_files_csv": [
        "folder_name",
        "file_name",
        "compatibility_status",
        "size_bytes",
    ],
    "failed_items_csv": [
        "folder_name",
        "file_name",
        "status",
        "last_error_code",
        "last_error_message",
    ],
    "manual_actions_csv": [
        "folder_name",
        "file_name",
        "google_drive_file_id",
        "last_error_message",
    ],
}


class GenerateExportUseCase:
    """Generates the CSV file for one already-created, `pending` Export
    row (07-roadmap.md Phase 9 "CSV exports"). Reads exactly the data the
    export_type promises and nothing more — no OAuth tokens, no internal
    stack traces, no raw filesystem paths (08-testes.md SS28 CSV
    Assertions). Always called from the worker
    (`ProcessGenerateExportJobUseCase`), never inline from an API
    request. Once the file is ready, this also queues its own
    `expire_export` job with `available_at = expires_at`
    (self-scheduling, the user's chosen alternative to a separate cleanup
    scheduler/cron component — see DEC-071) so the generated file is
    removed without a dedicated background sweep needing to exist.
    """

    def __init__(
        self,
        *,
        export_repository: ExportRepository,
        migration_repository: MigrationRepository,
        migration_folder_repository: MigrationFolderRepository,
        migration_item_repository: MigrationItemRepository,
        audit_event_repository: AuditEventRepository,
        job_repository: JobRepository,
        export_storage: ExportStorageManager,
        clock: Clock,
        export_ttl_hours: int,
    ) -> None:
        self._exports = export_repository
        self._migrations = migration_repository
        self._migration_folders = migration_folder_repository
        self._migration_items = migration_item_repository
        self._audit_events = audit_event_repository
        self._jobs = job_repository
        self._storage = export_storage
        self._clock = clock
        self._ttl = timedelta(hours=export_ttl_hours)

    def execute(self, *, export_id: str) -> None:
        export = self._exports.get_by_id(export_id)
        if export is None:
            raise NotFoundError(f"Export {export_id} does not exist.", code="EXPORT_NOT_FOUND")

        migration = self._migrations.get_by_id(export.migration_id)
        if migration is None:
            raise NotFoundError(
                f"Migration {export.migration_id} does not exist.", code="MIGRATION_NOT_FOUND"
            )

        export.mark_generating()
        self._exports.update(export)

        header, rows = self._build_content(export)

        try:
            path = self._storage.path_for(export.id)
            size_bytes = write_csv(path, header=header, rows=rows)
        except OSError as error:
            raise InfrastructureError(
                "Could not write the export file.", code="EXPORT_STORAGE_FAILED"
            ) from error

        now = self._clock.now()
        expires_at = now + self._ttl
        export.mark_ready(
            file_name=f"{export.export_type}.csv",
            storage_path=str(path),
            mime_type="text/csv",
            size_bytes=size_bytes,
            expires_at=expires_at,
            now=now,
        )
        self._exports.update(export)
        self._jobs.create(
            Job(
                id=str(uuid.uuid4()),
                user_id=export.user_id,
                migration_id=export.migration_id,
                job_type=EXPIRE_EXPORT_JOB_TYPE,
                status="pending",
                priority=0,
                attempt_count=0,
                max_attempts=_EXPIRE_JOB_MAX_ATTEMPTS,
                available_at=expires_at,
                created_at=now,
                updated_at=now,
                payload={"export_id": export.id},
            )
        )

    def _build_content(self, export: Export) -> tuple[list[str], list[list[str]]]:
        if export.export_type in _CSV_COLUMN_HEADERS:
            statuses = {
                "unsupported_files_csv": UNSUPPORTED_ITEM_STATUSES,
                "failed_items_csv": ERROR_ITEM_STATUSES,
                "manual_actions_csv": MANUAL_ACTION_ITEM_STATUSES,
            }[export.export_type]
            return self._items_csv(export.export_type, export.migration_id, statuses)
        if export.export_type == "migration_summary_csv":
            return self._migration_summary_csv(export.migration_id)
        if export.export_type == "audit_summary_csv":
            return self._audit_summary_csv(export.migration_id)
        raise ValidationError(
            f"Unknown export type: {export.export_type!r}.", code="INVALID_EXPORT_TYPE"
        )

    def _items_csv(
        self, export_type: str, migration_id: str, statuses: frozenset[str]
    ) -> tuple[list[str], list[list[str]]]:
        header = _CSV_COLUMN_HEADERS[export_type]
        entries = self._migration_items.list_all_by_migration_id_and_statuses(
            migration_id, statuses=statuses
        )
        rows = [
            self._build_item_row(export_type, item, folder_name)
            for item, _folder_id, folder_name in entries
        ]
        return header, rows

    def _build_item_row(self, export_type: str, item: MigrationItem, folder_name: str) -> list[str]:
        if export_type == "unsupported_files_csv":
            return [
                folder_name,
                item.file_name,
                item.compatibility_status,
                str(item.size_bytes) if item.size_bytes is not None else "",
            ]
        if export_type == "failed_items_csv":
            return [
                folder_name,
                item.file_name,
                item.status,
                item.last_error_code or "",
                item.last_error_message or "",
            ]
        # export_type == "manual_actions_csv" — the only remaining member
        # of _CSV_COLUMN_HEADERS, guaranteed by _items_csv's caller.
        return [
            folder_name,
            item.file_name,
            item.google_drive_file_id,
            item.last_error_message or "",
        ]

    def _migration_summary_csv(self, migration_id: str) -> tuple[list[str], list[list[str]]]:
        header = [
            "folder_name",
            "status",
            "target_album_title",
            "total_file_count",
            "supported_file_count",
            "unsupported_file_count",
            "completed_file_count",
            "failed_file_count",
            "total_bytes",
        ]
        folders = self._migration_folders.list_by_migration_id(migration_id)
        rows = [
            [
                folder.source_name,
                folder.status,
                folder.target_album_title or "",
                str(folder.total_file_count),
                str(folder.supported_file_count),
                str(folder.unsupported_file_count),
                str(folder.completed_file_count),
                str(folder.failed_file_count),
                str(folder.total_bytes),
            ]
            for folder in folders
        ]
        return header, rows

    def _audit_summary_csv(self, migration_id: str) -> tuple[list[str], list[list[str]]]:
        header = ["created_at", "event_type", "folder_id", "item_id", "message"]
        events = self._audit_events.list_all_by_migration_id(migration_id)
        rows = [
            [
                event.created_at.isoformat(),
                event.event_type,
                event.migration_folder_id or "",
                event.migration_item_id or "",
                event.message or "",
            ]
            for event in events
        ]
        return header, rows
