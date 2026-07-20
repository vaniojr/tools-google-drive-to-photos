from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any


@dataclass
class User:
    """Local identity tied to a Google account (05-modelo-dados.md SS9).

    `google_subject` (the OIDC `sub` claim) is the permanent external
    identity key; email may change and must never be used as one.
    """

    id: str
    google_subject: str
    email: str
    display_name: str | None
    profile_image_url: str | None
    is_active: bool
    last_login_at: datetime | None
    created_at: datetime
    updated_at: datetime

    def record_login(self, now: datetime) -> None:
        self.last_login_at = now
        self.updated_at = now

    def update_profile(
        self, *, email: str, display_name: str | None, profile_image_url: str | None
    ) -> None:
        self.email = email
        self.display_name = display_name
        self.profile_image_url = profile_image_url


@dataclass
class UserSession:
    """Local authenticated session (05-modelo-dados.md SS10).

    Only `session_token_hash` is ever persisted; the raw token exists just
    long enough to be set in the response cookie.
    """

    id: str
    user_id: str
    session_token_hash: str
    expires_at: datetime
    last_seen_at: datetime
    ip_address: str | None
    user_agent: str | None
    revoked_at: datetime | None
    created_at: datetime

    def is_valid(self, now: datetime) -> bool:
        return self.revoked_at is None and now < self.expires_at

    def revoke(self, now: datetime) -> None:
        self.revoked_at = now

    def touch(self, now: datetime) -> None:
        self.last_seen_at = now


@dataclass
class OAuthCredential:
    """Encrypted Google OAuth credential for one user (05-modelo-dados.md SS11).

    Encryption/decryption is not this entity's concern — it stores whatever
    ciphertext TokenEncryptionService produced and nothing else.
    """

    id: str
    user_id: str
    provider: str
    encrypted_access_token: str | None
    encrypted_refresh_token: str | None
    token_expires_at: datetime | None
    created_at: datetime
    updated_at: datetime
    scopes: list[str] = field(default_factory=list)
    token_type: str | None = None
    is_valid: bool = True
    revoked_at: datetime | None = None

    def revoke(self, now: datetime) -> None:
        self.is_valid = False
        self.revoked_at = now


@dataclass
class ApplicationSettings:
    """Per-user preferences (05-modelo-dados.md SS21).

    `delete_after_upload` is only ever a UI convenience default: every
    migration still requires explicit confirmation before Drive cleanup,
    regardless of this value (05-modelo-dados.md SS21 Safety Rule).
    """

    id: str
    user_id: str
    delete_after_upload: bool
    upload_concurrency: int
    max_retry_attempts: int
    language: str
    timezone: str | None
    created_at: datetime
    updated_at: datetime


INVENTORY_TERMINAL_FOLDER_STATUSES = frozenset(
    {"inventory_completed", "no_supported_media", "failed"}
)
SUPPORTED_COMPATIBILITY_STATUSES = frozenset({"supported_photo", "supported_video"})
# An item in any of these statuses will never be touched by the automatic
# upload/cleanup pipeline again (07-roadmap.md Phase 7) — used to decide
# when a folder has finished processing (05-modelo-dados.md SS14/SS15).
ITEM_PROCESSING_TERMINAL_STATUSES = frozenset(
    {"unsupported", "completed", "uploaded_cleanup_failed", "failed", "cancelled"}
)
# A folder in any of these statuses will never queue more upload/cleanup
# work — used to decide when a migration has finished processing.
FOLDER_PROCESSING_TERMINAL_STATUSES = frozenset(
    {"no_supported_media", "completed", "partially_completed", "failed", "cancelled"}
)
# An item in any of these statuses has its media safely persisted in Google
# Photos, regardless of how far Drive cleanup has progressed — used to roll
# up "completed" upload counters (05-modelo-dados.md SS26) so they do not
# regress as an item continues on into the cleanup steps.
SUCCESSFULLY_UPLOADED_ITEM_STATUSES = frozenset(
    {"uploaded", "trashing_source", "completed", "uploaded_cleanup_failed"}
)

MIGRATION_TERMINAL_STATUSES = frozenset({"completed", "partially_completed", "failed", "cancelled"})


@dataclass
class Migration:
    """A migration operation initiated by a user (05-modelo-dados.md SS13).

    Phase 3 only exercises the draft -> inventory_queued -> inventory_running
    -> ready_for_confirmation slice of the full documented lifecycle. Later
    phases add behavior for the confirmed/queued/running/... transitions on
    this same entity and table — the columns already exist (DEC-045-style
    full-schema-now approach, following the `workers` table precedent from
    Phase 0/DEC-036) but stay unused until their phase.
    """

    id: str
    user_id: str
    status: str
    requested_folder_count: int
    total_folder_count: int
    total_file_count: int
    supported_file_count: int
    unsupported_file_count: int
    completed_file_count: int
    failed_file_count: int
    cleanup_failed_count: int
    total_bytes: int
    processed_bytes: int
    is_cleanup_enabled: bool
    created_at: datetime
    updated_at: datetime
    dry_run_snapshot: str | None = None
    confirmation_version: int | None = None
    cancellation_requested_at: datetime | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    failed_at: datetime | None = None
    cancelled_at: datetime | None = None

    def start_inventory(self, now: datetime) -> None:
        self.status = "inventory_running"
        self.started_at = now
        self.updated_at = now

    def apply_inventory_rollup(
        self,
        *,
        total_folder_count: int,
        total_file_count: int,
        supported_file_count: int,
        unsupported_file_count: int,
        total_bytes: int,
        now: datetime,
    ) -> None:
        """Recomputes aggregate counters from the authoritative per-folder
        rows (05-modelo-dados.md SS26: counters are derived data, individual
        records remain the source of truth)."""
        self.total_folder_count = total_folder_count
        self.total_file_count = total_file_count
        self.supported_file_count = supported_file_count
        self.unsupported_file_count = unsupported_file_count
        self.total_bytes = total_bytes
        self.updated_at = now

    def mark_ready_for_confirmation(self, now: datetime) -> None:
        self.status = "ready_for_confirmation"
        self.updated_at = now

    def mark_failed(self, now: datetime) -> None:
        self.status = "failed"
        self.failed_at = now
        self.updated_at = now

    def record_dry_run(self, snapshot: str, *, now: datetime) -> None:
        """Persists a freshly generated dry run snapshot (07-roadmap.md
        Phase 4). Does not change `status` — the migration was already
        `ready_for_confirmation` for this to be callable at all."""
        self.dry_run_snapshot = snapshot
        self.confirmation_version = (self.confirmation_version or 0) + 1
        self.updated_at = now

    def matches_confirmation_version(self, version: int) -> bool:
        return self.confirmation_version == version

    def confirm(self, *, cleanup_enabled: bool, now: datetime) -> None:
        """The user's final, explicit cleanup choice is recorded here — the
        account-level default is only ever a UI convenience
        (05-modelo-dados.md SS21 Safety Rule)."""
        self.status = "confirmed"
        self.is_cleanup_enabled = cleanup_enabled
        self.updated_at = now

    def queue_execution(self, now: datetime) -> None:
        """Moves a just-confirmed migration to `queued` once its execution
        jobs (album creation now, upload in Phase 6) have been created
        (07-roadmap.md Phase 5). Does not touch `started_at` — it was
        already set by `start_inventory` and represents overall processing
        start, not this specific transition."""
        self.status = "queued"
        self.updated_at = now

    def start_running(self, now: datetime) -> None:
        self.status = "running"
        self.updated_at = now

    def apply_upload_progress(
        self,
        *,
        completed_file_count: int,
        failed_file_count: int,
        processed_bytes: int,
        now: datetime,
    ) -> None:
        self.completed_file_count = completed_file_count
        self.failed_file_count = failed_file_count
        self.processed_bytes = processed_bytes
        self.updated_at = now

    def can_be_cancelled(self) -> bool:
        """True when cancellation is immediate (nothing is executing yet).
        Once `queued`/`running`, cancellation instead goes through
        `request_cancellation` — see that method's docstring
        (07-roadmap.md Phase 8)."""
        return self.status in {
            "draft",
            "inventory_queued",
            "inventory_running",
            "ready_for_confirmation",
        }

    def can_request_cancellation(self) -> bool:
        return self.status in {"queued", "running"}

    def cancel(self, now: datetime) -> None:
        self.status = "cancelled"
        self.cancelled_at = now
        self.updated_at = now

    def request_cancellation(self, now: datetime) -> None:
        """Entered instead of `cancel()` once execution has already
        started (07-roadmap.md Phase 8, 06-fluxos.md SS22 "No new jobs ->
        Current atomic task finishes -> Cancelled"). `claim_next` stops
        claiming any job for this migration the instant this is set — the
        transition to the real terminal `cancelled` status only happens
        once nothing is left actively in flight
        (`JobRepository.has_in_flight_jobs_for_migration`), so an
        already-running atomic operation is never aborted mid-way."""
        self.status = "cancellation_requested"
        self.cancellation_requested_at = now
        self.updated_at = now

    def apply_cleanup_progress(self, *, cleanup_failed_count: int, now: datetime) -> None:
        self.cleanup_failed_count = cleanup_failed_count
        self.updated_at = now

    def complete_processing(self, *, outcome: str, now: datetime) -> None:
        """Reached once every folder has finished processing
        (07-roadmap.md Phase 7) — `outcome` is `"completed"` only if every
        folder itself reached `completed`; any folder that is
        `partially_completed`/`failed`/`no_supported_media`/`cancelled`
        makes the whole migration `"partially_completed"` (05-modelo-dados.md
        SS13's documented rule)."""
        self.status = outcome
        self.completed_at = now
        self.updated_at = now

    def reopen_for_retry(self, now: datetime) -> None:
        """Re-enters `running` from `failed`/`partially_completed`
        (07-roadmap.md Phase 8) so a subsequent
        `RecalculateUploadProgressUseCase` call can re-evaluate completion
        once the retried folders/items finish."""
        self.status = "running"
        self.updated_at = now


@dataclass
class MigrationFolder:
    """A single selected Google Drive folder within a migration
    (05-modelo-dados.md SS14). Only direct children are ever inventoried —
    subfolders are ignored (07-roadmap.md Phase 3 Rules)."""

    id: str
    migration_id: str
    google_drive_folder_id: str
    source_name: str
    status: str
    total_file_count: int
    supported_file_count: int
    unsupported_file_count: int
    completed_file_count: int
    failed_file_count: int
    total_bytes: int
    created_at: datetime
    updated_at: datetime
    source_path: str | None = None
    target_album_id: str | None = None
    target_album_title: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    trashed_at: datetime | None = None

    def start_inventory(self, now: datetime) -> None:
        self.status = "inventory_running"
        self.started_at = now
        self.updated_at = now

    def complete_inventory(
        self,
        *,
        total_file_count: int,
        supported_file_count: int,
        unsupported_file_count: int,
        total_bytes: int,
        now: datetime,
    ) -> None:
        self.total_file_count = total_file_count
        self.supported_file_count = supported_file_count
        self.unsupported_file_count = unsupported_file_count
        self.total_bytes = total_bytes
        self.status = "no_supported_media" if supported_file_count == 0 else "inventory_completed"
        self.completed_at = now
        self.updated_at = now

    def fail_inventory(self, now: datetime) -> None:
        self.status = "failed"
        self.completed_at = now
        self.updated_at = now

    def is_inventory_terminal(self) -> bool:
        return self.status in INVENTORY_TERMINAL_FOLDER_STATUSES

    def start_processing(self, now: datetime) -> None:
        """The folder's first item began uploading (07-roadmap.md Phase 6).
        Reaching `completed`/`partially_completed` requires Drive cleanup
        too (05-modelo-dados.md SS14), which is Phase 7's job — this phase
        only ever leaves a folder in `processing`."""
        self.status = "processing"
        self.updated_at = now

    def apply_upload_progress(
        self, *, completed_file_count: int, failed_file_count: int, now: datetime
    ) -> None:
        self.completed_file_count = completed_file_count
        self.failed_file_count = failed_file_count
        self.updated_at = now

    def queue_album_creation(self, *, target_album_title: str, now: datetime) -> None:
        """The album title is locked in from the confirmed dry run snapshot
        at confirmation time (DEC-033: the confirmed snapshot, not a
        recomputation, is authoritative for execution)."""
        self.target_album_title = target_album_title
        self.status = "album_pending"
        self.updated_at = now

    def start_album_creation(self, now: datetime) -> None:
        self.status = "album_creating"
        self.updated_at = now

    def complete_album_creation(self, *, album_id: str, album_title: str, now: datetime) -> None:
        self.target_album_id = album_id
        self.target_album_title = album_title
        self.status = "album_created"
        self.updated_at = now

    def fail_album_creation(self, now: datetime) -> None:
        self.status = "failed"
        self.updated_at = now

    def complete_processing(self, *, outcome: str, now: datetime) -> None:
        """Reached once every item in the folder is in a terminal state
        (07-roadmap.md Phase 7) — `outcome` is `"completed"` only if every
        item itself reached `completed`; any unsupported, failed or
        cleanup-failed item makes the folder `"partially_completed"`
        (05-modelo-dados.md SS14, mirroring `Migration`'s own documented
        rule)."""
        self.status = outcome
        self.completed_at = now
        self.updated_at = now

    def reopen_for_retry(self, now: datetime) -> None:
        """Re-enters `processing` from `failed`/`partially_completed`
        (07-roadmap.md Phase 8) so a subsequent
        `RecalculateUploadProgressUseCase` call can re-evaluate completion
        once the retried items finish."""
        self.status = "processing"
        self.updated_at = now

    def mark_source_trashed(self, now: datetime) -> None:
        """The selected Drive folder itself was moved to Trash — a
        best-effort tidy-up on top of the documented per-file cleanup
        (undocumented before this addition; see DEC-065). Never touches
        `status`: whether the *folder* got trashed has no bearing on
        whether the *migration* is considered complete, which is decided
        purely from item-level outcomes."""
        self.trashed_at = now
        self.updated_at = now


@dataclass
class MigrationItem:
    """A single file discovered inside a selected folder (05-modelo-dados.md
    SS15). Phase 3 only ever creates items in `discovered` or `unsupported`
    status; later phases add the ready -> queued -> ... -> completed
    transitions on this same entity and table."""

    id: str
    migration_folder_id: str
    google_drive_file_id: str
    file_name: str
    compatibility_status: str
    status: str
    attempt_count: int
    cleanup_attempt_count: int
    is_retryable: bool
    created_at: datetime
    updated_at: datetime
    google_drive_version: str | None = None
    extension: str | None = None
    mime_type: str | None = None
    size_bytes: int | None = None
    checksum_md5: str | None = None
    modified_at_source: datetime | None = None
    thumbnail_url: str | None = None
    google_photos_media_item_id: str | None = None
    google_photos_product_url: str | None = None
    upload_token_expires_at: datetime | None = None
    last_error_code: str | None = None
    last_error_message: str | None = None
    uploaded_at: datetime | None = None
    persisted_at: datetime | None = None
    trashed_at: datetime | None = None
    completed_at: datetime | None = None

    def is_supported(self) -> bool:
        return self.compatibility_status in SUPPORTED_COMPATIBILITY_STATUSES

    def mark_ready(self, now: datetime) -> None:
        """A discovered, supported item becomes ready to queue once its
        folder's album exists (07-roadmap.md Phase 6) — album association
        happens at media item creation time, so upload cannot start
        earlier."""
        self.status = "ready"
        self.updated_at = now

    def start_download(self, now: datetime) -> None:
        self.status = "downloading"
        self.attempt_count += 1
        self.updated_at = now

    def start_upload(self, now: datetime) -> None:
        self.status = "uploading_bytes"
        self.updated_at = now

    def start_creating_media_item(self, now: datetime) -> None:
        self.status = "creating_media_item"
        self.updated_at = now

    def record_media_item_created(
        self, *, media_item_id: str, product_url: str | None, now: datetime
    ) -> None:
        self.status = "media_item_created"
        self.google_photos_media_item_id = media_item_id
        self.google_photos_product_url = product_url
        self.updated_at = now

    def mark_uploaded(self, now: datetime) -> None:
        """Terminal state for Phase 6 (07-roadmap.md): the media item is
        confirmed persisted. Moving the Drive source to Trash is Phase 7's
        job, not this one's — `status` stops here regardless of
        `is_cleanup_enabled`."""
        self.status = "uploaded"
        self.uploaded_at = now
        self.persisted_at = now
        self.updated_at = now

    def mark_manual_action_required(
        self, *, error_code: str, error_message: str, now: datetime
    ) -> None:
        self.status = "manual_action_required"
        self.last_error_code = error_code
        self.last_error_message = error_message
        self.is_retryable = False
        self.updated_at = now

    def mark_failed(self, *, error_code: str, error_message: str, now: datetime) -> None:
        """Set only once the job's own automatic retries are exhausted.
        `is_retryable=True` (changed from Phase 6/7's `False`, DEC-066):
        an ordinary upload failure — unlike `manual_action_required`'s
        ambiguity risk — is exactly what FR-016 requires a user be able to
        retry, since nothing here was ever uncertain about whether the
        media reached Google Photos."""
        self.status = "failed"
        self.last_error_code = error_code
        self.last_error_message = error_message
        self.is_retryable = True
        self.updated_at = now

    def start_trashing_source(self, now: datetime) -> None:
        """Entered right before requesting Drive Trash (07-roadmap.md
        Phase 7) — never before `uploaded`'s audit event is committed
        (09-google-api.md SS34). Re-enterable: a job-level retry after an
        intermediate cleanup failure calls this again rather than resuming
        from a distinct in-progress marker, mirroring `start_download`'s
        idempotent-restart pattern from Phase 6."""
        self.status = "trashing_source"
        self.cleanup_attempt_count += 1
        self.updated_at = now

    def mark_completed(self, now: datetime) -> None:
        """Terminal success state: the source was moved to Trash (or
        cleanup was never enabled/needed for this item)."""
        self.status = "completed"
        self.trashed_at = now
        self.completed_at = now
        self.updated_at = now

    def mark_cleanup_failed(self, *, error_code: str, error_message: str, now: datetime) -> None:
        """The media item is safely persisted in Google Photos, but the
        Drive source could not be moved to Trash. Set only once the job's
        own retry/backoff is exhausted (mirroring `mark_failed`'s
        job-exhaustion timing) — the upload itself must never be repeated
        (05-modelo-dados.md SS15: "A retry in this state must only repeat
        the cleanup step")."""
        self.status = "uploaded_cleanup_failed"
        self.last_error_code = error_code
        self.last_error_message = error_message
        self.is_retryable = True
        self.updated_at = now


@dataclass
class AppAlbum:
    """A Google Photos album created and managed by this application
    (05-modelo-dados.md SS12, 07-roadmap.md Phase 5). Only ever persisted
    once creation is already confirmed successful — there is no
    provisional/"creating" row written before the Google Photos call
    returns, mirroring how `MigrationItem` rows are only ever created once
    their classification is already known."""

    id: str
    user_id: str
    google_photos_album_id: str
    title: str
    media_item_count: int
    status: str
    created_at: datetime
    updated_at: datetime
    source_drive_folder_id: str | None = None
    source_drive_folder_name: str | None = None
    cover_photo_url: str | None = None
    last_synced_at: datetime | None = None

    def apply_media_item_count(self, *, media_item_count: int, now: datetime) -> None:
        """Recomputed from `migration_items`, never incremented in place
        (05-modelo-dados.md SS26's "derived, not incrementally trusted"
        counter rule — the same rule `MigrationFolder`/`Migration` upload
        counters follow). An in-place `+= 1` was tried first and lost
        updates under real worker concurrency: two `process_media_item`
        jobs for the same album, each holding its own DB session, would
        both read the same stale count and both write back the same
        `+1`, permanently under-counting (caught during Phase 6 real-
        account validation: Google Photos showed 48 items, the dashboard
        showed 24)."""
        self.media_item_count = media_item_count
        self.last_synced_at = now
        self.updated_at = now


@dataclass(frozen=True)
class AuditEvent:
    """An immutable audit trail entry (05-modelo-dados.md SS19). Append-only
    by construction — this dataclass has no mutation methods, and
    `AuditEventRepository` exposes no `update`/`delete` (CLAUDE.md Logging
    Rules; the audit rule that normal application code must never update or
    delete an individual event).

    Phase 7 only ever writes the events needed to prove the upload/cleanup
    safety chain (07-roadmap.md Phase 7): `item_upload_started`,
    `item_media_created`, `item_confirmation_persisted`, `source_trashed`,
    `source_cleanup_failed`. The full event_type vocabulary the data model
    documents (login, oauth, migration lifecycle, ...) is wired in as the
    phases that generate those events are themselves revisited."""

    id: str
    event_type: str
    created_at: datetime
    user_id: str | None = None
    migration_id: str | None = None
    migration_folder_id: str | None = None
    migration_item_id: str | None = None
    previous_status: str | None = None
    new_status: str | None = None
    message: str | None = None
    metadata: dict[str, Any] | None = None
    correlation_id: str | None = None


EXPORT_TYPES = frozenset(
    {
        "unsupported_files_csv",
        "failed_items_csv",
        "manual_actions_csv",
        "migration_summary_csv",
        "audit_summary_csv",
    }
)


@dataclass
class Export:
    """A generated CSV report (05-modelo-dados.md SS20, 07-roadmap.md
    Phase 9). `storage_path` is always an internally generated
    `{export_id}.csv` name under `EXPORT_DIR`, never derived from the
    migration/user content it reports on — the same "internal id, never
    user content" rule `TemporaryStorageManager` follows, so a file name
    or migration title can never influence a filesystem path."""

    id: str
    user_id: str
    migration_id: str
    export_type: str
    status: str
    created_at: datetime
    file_name: str | None = None
    storage_path: str | None = None
    mime_type: str | None = None
    size_bytes: int | None = None
    expires_at: datetime | None = None
    last_error_message: str | None = None
    completed_at: datetime | None = None

    def mark_generating(self) -> None:
        self.status = "generating"

    def mark_ready(
        self,
        *,
        file_name: str,
        storage_path: str,
        mime_type: str,
        size_bytes: int,
        expires_at: datetime,
        now: datetime,
    ) -> None:
        self.status = "ready"
        self.file_name = file_name
        self.storage_path = storage_path
        self.mime_type = mime_type
        self.size_bytes = size_bytes
        self.expires_at = expires_at
        self.completed_at = now

    def mark_failed(self, *, error_message: str, now: datetime) -> None:
        self.status = "failed"
        self.last_error_message = error_message
        self.completed_at = now

    def mark_expired(self, now: datetime) -> None:
        self.status = "expired"
        self.storage_path = None
        self.completed_at = now


@dataclass
class Job:
    """A persistent background job (05-modelo-dados.md SS17). Phase 3 only
    implements the `inventory_migration` job type; later phases register
    their own job_type handlers against this same table."""

    id: str
    user_id: str
    job_type: str
    status: str
    priority: int
    attempt_count: int
    max_attempts: int
    available_at: datetime
    created_at: datetime
    updated_at: datetime
    migration_id: str | None = None
    migration_folder_id: str | None = None
    migration_item_id: str | None = None
    payload: dict[str, Any] | None = None
    locked_at: datetime | None = None
    locked_by: str | None = None
    lease_expires_at: datetime | None = None
    last_heartbeat_at: datetime | None = None
    last_error_code: str | None = None
    last_error_message: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None

    def mark_leased(self, *, worker_id: str, now: datetime, lease_seconds: int) -> None:
        self.status = "leased"
        self.locked_by = worker_id
        self.locked_at = now
        self.lease_expires_at = now + timedelta(seconds=lease_seconds)
        self.last_heartbeat_at = now
        self.attempt_count += 1
        if self.started_at is None:
            self.started_at = now
        self.updated_at = now

    def mark_running(self, now: datetime) -> None:
        self.status = "running"
        self.updated_at = now

    def heartbeat(self, *, now: datetime, lease_seconds: int) -> None:
        self.last_heartbeat_at = now
        self.lease_expires_at = now + timedelta(seconds=lease_seconds)
        self.updated_at = now

    def mark_completed(self, now: datetime) -> None:
        self.status = "completed"
        self.completed_at = now
        self.updated_at = now
        self.locked_by = None
        self.locked_at = None
        self.lease_expires_at = None

    def record_failure(
        self, *, now: datetime, error_code: str, error_message: str, retry_delay_seconds: float
    ) -> None:
        """Releases the lease unconditionally so a retried job becomes
        claimable again, and decides retry vs permanent failure from the
        already-incremented `attempt_count` (10-coding-standards.md SS13.5)."""
        self.last_error_code = error_code
        self.last_error_message = error_message
        self.locked_by = None
        self.locked_at = None
        self.lease_expires_at = None
        self.last_heartbeat_at = None
        self.updated_at = now
        if self.attempt_count >= self.max_attempts:
            self.status = "failed"
            self.completed_at = now
        else:
            self.status = "retry_scheduled"
            self.available_at = now + timedelta(seconds=retry_delay_seconds)


@dataclass(frozen=True)
class Worker:
    """Read-only view of one worker process's persisted heartbeat
    (05-modelo-dados.md SS18). Writes to this table stay on
    `app/worker/heartbeat.py`'s raw `WorkerModel` access, unchanged from
    Phase 0 (DEC-036) — this entity/repository only adds the read path
    the Phase 9 "Worker status" dashboard needs, respecting the
    Repository Pattern for that one new use case rather than a wholesale
    rewrite of already-working heartbeat code."""

    id: str
    status: str
    started_at: datetime
    last_heartbeat_at: datetime
    hostname: str | None = None
    current_job_id: str | None = None
    stopped_at: datetime | None = None
    version: str | None = None


@dataclass(frozen=True)
class MigrationDashboardTotals:
    """Aggregated directly from `migrations` roll-up columns
    (05-modelo-dados.md SS26) — never re-derived from `migration_items`,
    since those roll-ups are already the source of truth for exactly
    these numbers (07-roadmap.md Phase 9 "Dashboard")."""

    total_migrations: int
    active_migrations: int
    completed_file_count: int
    processed_bytes: int
    failed_items_count: int
