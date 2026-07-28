from datetime import datetime
from typing import Protocol

from app.domain.entities import (
    AppAlbum,
    ApplicationSettings,
    AuditEvent,
    Export,
    Job,
    Migration,
    MigrationDashboardTotals,
    MigrationFolder,
    MigrationItem,
    OAuthCredential,
    User,
    UserSession,
    Worker,
)


class UserRepository(Protocol):
    def get_by_id(self, user_id: str) -> User | None: ...

    def get_by_google_subject(self, google_subject: str) -> User | None: ...

    def create(self, user: User) -> None: ...

    def update(self, user: User) -> None: ...


class SessionRepository(Protocol):
    def create(self, session: UserSession) -> None: ...

    def get_by_token_hash(self, token_hash: str) -> UserSession | None: ...

    def update(self, session: UserSession) -> None: ...


class OAuthCredentialRepository(Protocol):
    def get_by_user_and_provider(self, user_id: str, provider: str) -> OAuthCredential | None: ...

    def create(self, credential: OAuthCredential) -> None: ...

    def update(self, credential: OAuthCredential) -> None: ...


class ApplicationSettingsRepository(Protocol):
    def get_by_user_id(self, user_id: str) -> ApplicationSettings | None: ...

    def create(self, settings: ApplicationSettings) -> None: ...


class MigrationRepository(Protocol):
    def get_by_id(self, migration_id: str) -> Migration | None: ...

    def get_by_id_for_user(self, migration_id: str, user_id: str) -> Migration | None: ...

    def list_by_user_id(
        self, user_id: str, *, limit: int, offset: int
    ) -> tuple[list[Migration], int]:
        """Returns (page, total_count) newest-first — total_count lets the
        caller expose pagination metadata without a second round trip
        (07-roadmap.md Phase 9 "Migration history")."""
        ...

    def create(self, migration: Migration) -> None: ...

    def update(self, migration: Migration) -> None: ...

    def get_dashboard_totals_for_user(self, user_id: str) -> MigrationDashboardTotals:
        """Single aggregate query over this user's migrations
        (07-roadmap.md Phase 9 "Dashboard") — never N+1 per-migration
        reads."""
        ...


class MigrationFolderRepository(Protocol):
    def get_by_id(self, folder_id: str) -> MigrationFolder | None: ...

    def list_by_migration_id(self, migration_id: str) -> list[MigrationFolder]: ...

    def get_by_migration_and_drive_folder(
        self, migration_id: str, google_drive_folder_id: str
    ) -> MigrationFolder | None: ...

    def create(self, folder: MigrationFolder) -> None: ...

    def update(self, folder: MigrationFolder) -> None: ...


class MigrationItemRepository(Protocol):
    def get_by_id(self, item_id: str) -> MigrationItem | None: ...

    def list_by_folder_id(self, migration_folder_id: str) -> list[MigrationItem]: ...

    def get_by_folder_and_drive_file(
        self, migration_folder_id: str, google_drive_file_id: str
    ) -> MigrationItem | None: ...

    def create(self, item: MigrationItem) -> None: ...

    def update(self, item: MigrationItem) -> None: ...

    def count_by_compatibility(self, migration_folder_id: str) -> dict[str, int]:
        """Returns {compatibility_status: count} for one folder — the
        authoritative source counters are rolled up from (05-modelo-dados.md
        SS26)."""
        ...

    def sum_size_bytes(self, migration_folder_id: str) -> int: ...

    def count_by_status(self, migration_folder_id: str) -> dict[str, int]:
        """Returns {status: count} for one folder — used to roll up upload
        progress counters (07-roadmap.md Phase 6), the same
        recompute-don't-trust-increments approach as
        `count_by_compatibility`."""
        ...

    def sum_uploaded_size_bytes(self, migration_folder_id: str) -> int:
        """Bytes of items whose status is `uploaded` — feeds
        `migrations.processed_bytes`."""
        ...

    def list_by_folder_id_page(
        self, migration_folder_id: str, *, limit: int, offset: int
    ) -> list[MigrationItem]:
        """Paginated listing for the per-file progress endpoint
        (07-roadmap.md Phase 6) — a folder may hold thousands of items, so
        this is never returned in full inline with the migration."""
        ...

    def list_by_migration_id_and_statuses(
        self, migration_id: str, *, statuses: frozenset[str], limit: int, offset: int
    ) -> tuple[list[tuple[MigrationItem, str, str]], int]:
        """Cross-folder items matching `statuses`, each paired with its
        folder's (id, source_name), plus a total count
        (07-roadmap.md Phase 9 "Error panel"/"Unsupported file panel")."""
        ...

    def list_all_by_migration_id_and_statuses(
        self, migration_id: str, *, statuses: frozenset[str]
    ) -> list[tuple[MigrationItem, str, str]]:
        """Same cross-folder join as `list_by_migration_id_and_statuses`,
        but unpaginated — a CSV export (07-roadmap.md Phase 9 "CSV
        exports") must contain every matching row, not one UI page."""
        ...


class AlbumRepository(Protocol):
    def get_by_id(self, album_id: str) -> AppAlbum | None: ...

    def get_by_google_photos_album_id(
        self, user_id: str, google_photos_album_id: str
    ) -> AppAlbum | None:
        """Used to check whether a candidate album found during timeout
        reconciliation (09-google-api.md SS72) is already linked to a
        different folder locally, so it is never stolen/reused twice."""
        ...

    def list_by_user_id(self, user_id: str) -> list[AppAlbum]: ...

    def list_source_names_for_user(self, user_id: str) -> list[str]:
        """One entry per existing album, its original (pre-suffix) Drive
        folder name — the seed values `plan_album_titles` needs so a new
        migration's dry run avoids colliding with albums already created by
        past migrations (DEC-051)."""
        ...

    def create(self, album: AppAlbum) -> None: ...

    def update(self, album: AppAlbum) -> None: ...


class AuditEventRepository(Protocol):
    """Append-only (05-modelo-dados.md SS19: "Audit events must be
    append-only") — deliberately exposes no `update`/`delete`."""

    def append(self, event: AuditEvent) -> None: ...

    def exists_for_item(self, *, migration_item_id: str, event_type: str) -> bool:
        """Used to enforce the Drive Trash precondition that an upload
        confirmation audit event exists before cleanup may proceed
        (09-google-api.md SS35)."""
        ...

    def list_by_migration_id(
        self, migration_id: str, *, limit: int, offset: int
    ) -> tuple[list[AuditEvent], int]:
        """Newest first, paginated (07-roadmap.md Phase 9 "Audit
        timeline")."""
        ...

    def list_all_by_migration_id(self, migration_id: str) -> list[AuditEvent]:
        """Newest first, unpaginated — feeds the `audit_summary_csv` export
        (07-roadmap.md Phase 9 "CSV exports"), which must contain the
        migration's complete trail, not one UI page."""
        ...


class ExportRepository(Protocol):
    def get_by_id(self, export_id: str) -> Export | None: ...

    def get_by_id_for_user(self, export_id: str, user_id: str) -> Export | None:
        """Scoped lookup for ownership checks before a download
        (05-modelo-dados.md SS20: "The API must validate export ownership
        before allowing download.")."""
        ...

    def list_by_migration_id_for_user(self, migration_id: str, user_id: str) -> list[Export]:
        """Newest first — an export history panel per migration
        (07-roadmap.md Phase 9 "CSV exports")."""
        ...

    def create(self, export: Export) -> None: ...

    def update(self, export: Export) -> None: ...


class JobRepository(Protocol):
    def get_by_id(self, job_id: str) -> Job | None: ...

    def create(self, job: Job) -> None: ...

    def claim_next(
        self,
        *,
        worker_id: str,
        now: datetime,
        lease_seconds: int,
        excluded_job_types: frozenset[str] | None = None,
    ) -> Job | None:
        """Atomically claims the oldest, highest-priority eligible job (a
        conditional UPDATE guarded by status/available_at, checked via
        rowcount) so two workers can never both claim the same job
        (10-coding-standards.md SS13.2). Never claims a job whose migration
        has requested (or completed) cancellation (07-roadmap.md Phase 8).
        `excluded_job_types`, when given, skips those job types entirely —
        used to pause claiming Photos-API job types during a rate-limit
        cooldown without blocking unrelated job types (09-google-api.md
        SS62, DEC-073)."""
        ...

    def has_in_flight_jobs_for_migration(self, migration_id: str) -> bool:
        """True while any job for this migration is currently
        `leased`/`running` — used to decide when a `cancellation_requested`
        migration may finalize to `cancelled` (07-roadmap.md Phase 8)."""
        ...

    def heartbeat(self, job_id: str, *, worker_id: str, now: datetime, lease_seconds: int) -> bool:
        """Extends the lease. Returns False (instead of raising) if this
        worker no longer holds it — an expected, handleable outcome, not an
        exceptional one — so the caller can stop safely (job_queue tests:
        "lease loss prevents invalid final commit")."""
        ...

    def persist_result(self, job: Job, *, worker_id: str) -> bool:
        """Persists a completed/failed/retry_scheduled job, guarded by
        `locked_by == worker_id` so a job reclaimed by another worker can
        never be overwritten by the original one's stale result. Returns
        False when the guard fails."""
        ...


class WorkerRepository(Protocol):
    """Read-only (07-roadmap.md Phase 9 "Worker status") — writes stay on
    `app/worker/heartbeat.py`'s existing raw `WorkerModel` access."""

    def list_all(self) -> list[Worker]:
        """Every worker that has ever registered a heartbeat — a small,
        operator-scale table (one row per worker process), never paginated."""
        ...
