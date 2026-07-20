# 05 - Data Model
# Google Drive → Google Photos Migrator
**Version:** 1.0  
**Status:** Draft  
**Database:** SQLite  
**ORM:** SQLAlchemy 2  
**Migrations:** Alembic
---
# 1. Purpose
This document defines the data model of the Google Drive → Google Photos Migrator.
The database must support:
- Multiple authenticated users
- Encrypted OAuth credentials
- Google Drive folder inventory
- Google Photos albums created by the application
- Dry run results
- Migration execution
- File-level progress
- Retry operations
- Persistent jobs
- Worker recovery
- Audit history
- CSV exports
- Safe cleanup of source files
The database is the source of truth for application state.
Google Drive and Google Photos remain the source of truth for their respective external resources.
---
# 2. Database Principles
The data model must follow these principles:
1. User isolation
2. Referential integrity
3. Explicit state transitions
4. Recoverability
5. Auditability
6. Idempotency
7. Minimal storage of sensitive information
8. Compatibility with SQLite
9. Future compatibility with PostgreSQL
10. Migration-controlled schema evolution
---
# 3. Database Technology
The MVP uses SQLite.
Recommended database path inside Docker:
```text
/data/app.db

Recommended connection string:

sqlite:////data/app.db

SQLite configuration:

PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;
PRAGMA busy_timeout=5000;

The application must not rely on SQLite-specific behavior that would prevent a future migration to PostgreSQL.

⸻

4. Naming Conventions

Database naming conventions:

* Table names: plural and snake_case
* Column names: snake_case
* Primary keys: id
* Foreign keys: <entity>_id
* Timestamps: UTC
* Boolean fields: is_ or has_
* Enumerated states: lowercase snake_case strings
* External identifiers: descriptive names such as google_photos_album_id

Example:

migration_items
google_drive_file_id
created_at
is_retryable

⸻

5. Identifier Strategy

Internal application entities should use UUIDs.

Recommended format:

UUID v4

Example:

8a5fd8d5-79b8-4540-97bc-df79f902ebd9

Reasons:

* Avoid sequential exposure
* Support distributed evolution
* Simplify imports and exports
* Reduce collision risk
* Decouple internal IDs from external providers

External Google identifiers must be stored separately.

⸻

6. Timestamp Strategy

All timestamps must:

* Be generated in UTC
* Be stored with timezone information when supported
* Be converted to the user’s local timezone only in the frontend

SQLite does not support storage with timezone information: a value written as timezone-aware UTC comes back naive on a fresh read (a new connection has no memory of what was written earlier), which breaks arithmetic against `datetime.now(UTC)`. Phase 0 addresses this once, centrally, with a `UTCDateTime` SQLAlchemy type (`backend/app/infrastructure/database/types.py`) registered in `Base.type_annotation_map`, so every `Mapped[datetime]` column across every model is re-attached to UTC on load automatically. Model code should never need a per-column workaround for this.

Common timestamp fields:

created_at
updated_at
started_at
completed_at
failed_at
cancelled_at
trashed_at
last_heartbeat_at

⸻

7. Main Entities

The initial model contains the following tables:

users
user_sessions
oauth_credentials
app_albums
migrations
migration_folders
migration_items
jobs
workers
audit_events
exports
application_settings

Relationship overview:

users
 ├── user_sessions
 ├── oauth_credentials
 ├── app_albums
 ├── migrations
 │    ├── migration_folders
 │    │    └── migration_items
 │    ├── jobs
 │    ├── audit_events
 │    └── exports
 └── application_settings

⸻

8. Entity Relationship Overview

┌─────────────────┐
│      users      │
└───────┬─────────┘
        │
        ├─────────────────────┐
        │                     │
        ▼                     ▼
┌─────────────────┐   ┌────────────────────┐
│ oauth_credentials│   │   user_sessions    │
└─────────────────┘   └────────────────────┘
        │
        ▼
┌─────────────────┐
│   migrations    │
└───────┬─────────┘
        │
        ├──────────────────────┐
        │                      │
        ▼                      ▼
┌──────────────────┐   ┌──────────────────┐
│migration_folders │   │       jobs       │
└────────┬─────────┘   └──────────────────┘
         │
         ▼
┌──────────────────┐
│ migration_items  │
└──────────────────┘

⸻

9. Table: users

Stores the local identity associated with a Google account.

Columns

Column	Type	Required	Description
id	UUID	Yes	Internal user identifier
google_subject	String	Yes	Stable Google account subject identifier
email	String	Yes	User email
display_name	String	No	Display name
profile_image_url	String	No	Google profile image URL
is_active	Boolean	Yes	Whether the local account is active
last_login_at	DateTime	No	Most recent successful login
created_at	DateTime	Yes	Creation timestamp
updated_at	DateTime	Yes	Last update timestamp

Constraints

UNIQUE google_subject
UNIQUE email

The primary account identifier must be google_subject, not email, because email addresses may change.

Indexes

idx_users_google_subject
idx_users_email

⸻

10. Table: user_sessions

Stores local authenticated sessions.

Columns

Column	Type	Required	Description
id	UUID	Yes	Session identifier
user_id	UUID	Yes	User owner
session_token_hash	String	Yes	Hash of the session token
expires_at	DateTime	Yes	Session expiration
last_seen_at	DateTime	Yes	Most recent activity
ip_address	String	No	Optional security metadata
user_agent	String	No	Browser metadata
revoked_at	DateTime	No	Session revocation timestamp
created_at	DateTime	Yes	Creation timestamp

Security Rules

The database must never store the plain session token.

Only a secure hash must be persisted.

Foreign Keys

user_id → users.id

Delete Behavior

Deleting a user should delete all related sessions.

ON DELETE CASCADE

⸻

11. Table: oauth_credentials

Stores encrypted Google OAuth credentials.

Columns

Column	Type	Required	Description
id	UUID	Yes	Credential identifier
user_id	UUID	Yes	Credential owner
provider	String	Yes	OAuth provider, initially google
encrypted_access_token	Text	No	Encrypted access token
encrypted_refresh_token	Text	No	Encrypted refresh token
token_expires_at	DateTime	No	Access token expiration
scopes	JSON/Text	Yes	Authorized scopes
token_type	String	No	Usually Bearer
is_valid	Boolean	Yes	Credential validity
revoked_at	DateTime	No	Revocation timestamp
created_at	DateTime	Yes	Creation timestamp
updated_at	DateTime	Yes	Update timestamp

Constraints

UNIQUE user_id, provider

Security Rules

* Access and refresh tokens must be encrypted before persistence.
* Encryption keys must not be stored in the database.
* Tokens must not appear in audit events.
* Tokens must not appear in application logs.
* Token values must never be returned through API responses.

Foreign Keys

user_id → users.id

Delete Behavior

ON DELETE CASCADE

⸻

12. Table: app_albums

Stores Google Photos albums created and managed by the application.

Columns

Column	Type	Required	Description
id	UUID	Yes	Internal album identifier
user_id	UUID	Yes	Album owner
google_photos_album_id	String	Yes	External album identifier
title	String	Yes	Final album title
source_drive_folder_id	String	No	Original Drive folder ID
source_drive_folder_name	String	No	Original folder name
media_item_count	Integer	Yes	Locally known item count
cover_photo_url	Text	No	Temporary or cached cover URL
status	String	Yes	Album state
last_synced_at	DateTime	No	Last metadata synchronization
created_at	DateTime	Yes	Creation timestamp
updated_at	DateTime	Yes	Update timestamp

Album Status Values

creating
active
creation_failed
archived
unavailable

Constraints

UNIQUE user_id, google_photos_album_id

Album titles are not globally unique.

Two separate application-created albums may have similar titles, although the application must apply suffix rules during creation.

Indexes

idx_app_albums_user_id
idx_app_albums_title
idx_app_albums_source_drive_folder_id

⸻

13. Table: migrations

Stores each migration operation initiated by a user.

Columns

Column	Type	Required	Description
id	UUID	Yes	Migration identifier
user_id	UUID	Yes	Migration owner
status	String	Yes	Migration state
requested_folder_count	Integer	Yes	Number of selected folders
total_folder_count	Integer	Yes	Number of inventoried folders
total_file_count	Integer	Yes	Total discovered files
supported_file_count	Integer	Yes	Supported media count
unsupported_file_count	Integer	Yes	Unsupported item count
completed_file_count	Integer	Yes	Successfully completed files
failed_file_count	Integer	Yes	Permanently failed files
cleanup_failed_count	Integer	Yes	Uploaded but not trashed
total_bytes	BigInteger	Yes	Total bytes discovered
processed_bytes	BigInteger	Yes	Bytes successfully processed
dry_run_snapshot	JSON/Text	No	Immutable dry run summary
confirmation_version	Integer	No	Version of confirmed dry run
is_cleanup_enabled	Boolean	Yes	Whether Drive cleanup was approved
cancellation_requested_at	DateTime	No	Cancellation request timestamp
started_at	DateTime	No	Processing start
completed_at	DateTime	No	Completion timestamp
failed_at	DateTime	No	Failure timestamp
cancelled_at	DateTime	No	Cancellation timestamp
created_at	DateTime	Yes	Creation timestamp
updated_at	DateTime	Yes	Update timestamp

Migration Status Values

draft
inventory_queued
inventory_running
ready_for_confirmation
confirmed
queued
running
cancellation_requested
partially_completed
completed
failed
cancelled

Status Rules

draft

Migration record exists but inventory has not started.

inventory_queued

Inventory job is waiting.

inventory_running

Selected folders are being analyzed.

ready_for_confirmation

Dry run is complete and awaiting user confirmation.

confirmed

User approved the current dry run version.

queued

Execution jobs were created.

running

At least one migration item is being processed.

cancellation_requested

No new items should start.

partially_completed

Execution ended with failures or unsupported items.

completed

All supported items were successfully uploaded and, when enabled, cleaned from Drive.

failed

Migration could not continue because of a system-level failure.

cancelled

Processing was stopped by user request.

Foreign Keys

user_id → users.id

Indexes

idx_migrations_user_id
idx_migrations_status
idx_migrations_created_at

⸻

14. Table: migration_folders

Stores each selected Google Drive folder within a migration.

Columns

Column	Type	Required	Description
id	UUID	Yes	Internal folder migration identifier
migration_id	UUID	Yes	Parent migration
google_drive_folder_id	String	Yes	External Drive folder ID
source_name	String	Yes	Original folder name
source_path	Text	No	Display path captured during inventory
target_album_id	UUID	No	Internal application album
target_album_title	String	No	Reserved or final album title
status	String	Yes	Folder processing state
total_file_count	Integer	Yes	Discovered files
supported_file_count	Integer	Yes	Supported media
unsupported_file_count	Integer	Yes	Unsupported items
completed_file_count	Integer	Yes	Completed items
failed_file_count	Integer	Yes	Failed items
total_bytes	BigInteger	Yes	Total folder bytes
started_at	DateTime	No	Processing start
completed_at	DateTime	No	Processing completion
trashed_at	DateTime	No	Drive folder trash confirmation (DEC-065)
created_at	DateTime	Yes	Creation timestamp
updated_at	DateTime	Yes	Update timestamp

`trashed_at` (added post-Phase-7-approval, DEC-065): set only when the
selected Drive folder itself was moved to Trash — a best-effort addition
on top of the originally documented per-file cleanup. Never required for
`status` to reach `completed`; a folder can be `completed` with
`trashed_at` still `NULL` if the folder wasn't safely empty enough to
trash (see DEC-065).

Folder Status Values

pending_inventory
inventory_running
inventory_completed
no_supported_media
album_pending
album_creating
album_created
processing
partially_completed
completed
failed
cancelled

Constraints

A Google Drive folder may appear in multiple separate migrations.

Inside the same migration, the same folder must not be added more than once.

UNIQUE migration_id, google_drive_folder_id

Foreign Keys

migration_id → migrations.id
target_album_id → app_albums.id

Delete Behavior

migration_id ON DELETE CASCADE
target_album_id ON DELETE SET NULL

⸻

15. Table: migration_items

Stores each file discovered inside a selected folder.

Columns

Column	Type	Required	Description
id	UUID	Yes	Internal migration item identifier
migration_folder_id	UUID	Yes	Parent folder
google_drive_file_id	String	Yes	Drive file identifier
google_drive_version	String	No	Drive version where available
file_name	String	Yes	Original filename
extension	String	No	Normalized extension
mime_type	String	No	Drive MIME type
size_bytes	BigInteger	No	File size
checksum_md5	String	No	Drive MD5 checksum when available
modified_at_source	DateTime	No	Source modification timestamp
thumbnail_url	Text	No	Temporary preview URL
compatibility_status	String	Yes	Compatibility classification
status	String	Yes	Current processing status
google_photos_media_item_id	String	No	Created media item ID
google_photos_product_url	Text	No	Media item product URL when returned
upload_token_expires_at	DateTime	No	Temporary upload token expiry
attempt_count	Integer	Yes	Number of processing attempts
cleanup_attempt_count	Integer	Yes	Drive cleanup attempts
last_error_code	String	No	Normalized error code
last_error_message	Text	No	Sanitized error message
is_retryable	Boolean	Yes	Whether retry is allowed
uploaded_at	DateTime	No	Photos creation confirmation
persisted_at	DateTime	No	Local confirmation persistence
trashed_at	DateTime	No	Drive trash confirmation
completed_at	DateTime	No	Final completion timestamp
created_at	DateTime	Yes	Creation timestamp
updated_at	DateTime	Yes	Update timestamp

Compatibility Status Values

pending
supported_photo
supported_video
unsupported_mime_type
unsupported_extension
file_too_large
missing_metadata
permission_denied
manual_review_required

Item Status Values

discovered
unsupported
ready
queued
downloading
uploading_bytes
upload_token_created
creating_media_item
media_item_created
persisting_confirmation
uploaded
trashing_source
completed
uploaded_cleanup_failed
retry_scheduled
manual_action_required
failed
cancelled

Processing Rules

discovered

The item was found during inventory.

unsupported

The item cannot be processed automatically.

ready

The item passed validation and can be queued.

uploading_bytes

The backend or worker is sending content to Google Photos.

upload_token_created

The temporary upload token was received.

This state does not mean the media exists in the user’s Google Photos library.

creating_media_item

The upload token is being converted into a media item.

media_item_created

Google Photos returned a media item identifier.

persisting_confirmation

The application is recording the external success before any Drive cleanup.

uploaded

The media item confirmation has been safely persisted.

trashing_source

The application is moving the original to Drive Trash.

completed

Upload and configured cleanup completed successfully.

uploaded_cleanup_failed

The media item exists, but the original could not be moved to Drive Trash.

A retry in this state must only repeat the cleanup step.

manual_action_required

Automatic processing cannot continue.

failed

The item permanently failed or exhausted retries.

Constraints

UNIQUE migration_folder_id, google_drive_file_id

Indexes

idx_migration_items_folder_id
idx_migration_items_drive_file_id
idx_migration_items_status
idx_migration_items_retryable
idx_migration_items_media_item_id

⸻

16. Upload Token Storage

Google Photos upload tokens are temporary.

The application should avoid storing the raw token longer than necessary.

Preferred behavior:

* Keep the token in worker memory during the immediate operation.
* Persist it only if required for recovery.
* Encrypt it if persisted.
* Remove or nullify it after media item creation.
* Never include it in logs or API responses.

The permanent success identifier is:

google_photos_media_item_id

not the upload token.

⸻

17. Table: jobs

Stores persistent background jobs.

Columns

Column	Type	Required	Description
id	UUID	Yes	Job identifier
user_id	UUID	Yes	Job owner
migration_id	UUID	No	Related migration
migration_folder_id	UUID	No	Related folder
migration_item_id	UUID	No	Related item
job_type	String	Yes	Job category
status	String	Yes	Job state
priority	Integer	Yes	Processing priority
payload	JSON/Text	No	Minimal job parameters
attempt_count	Integer	Yes	Execution attempts
max_attempts	Integer	Yes	Retry limit
available_at	DateTime	Yes	Earliest processing time
locked_at	DateTime	No	Lease acquisition time
locked_by	String	No	Worker identifier
lease_expires_at	DateTime	No	Lease expiration
last_heartbeat_at	DateTime	No	Active job heartbeat
last_error_code	String	No	Last normalized error
last_error_message	Text	No	Sanitized error
started_at	DateTime	No	First execution start
completed_at	DateTime	No	Completion timestamp
created_at	DateTime	Yes	Creation timestamp
updated_at	DateTime	Yes	Update timestamp

Job Types

inventory_migration
create_album
process_media_item
cleanup_drive_item
generate_export
reconcile_migration
cleanup_temporary_files

Job Status Values

pending
leased
running
retry_scheduled
completed
failed
cancelled

Job Leasing

Workers must claim jobs through a lease.

A job may be reclaimed when:

* lease expiration has passed;
* no current heartbeat exists;
* status is not completed or cancelled.

The worker must not execute the same valid lease concurrently.

Indexes

idx_jobs_status_available_at
idx_jobs_locked_by
idx_jobs_migration_id
idx_jobs_migration_item_id

⸻

18. Table: workers

Stores worker process registration and heartbeat.

Columns

Column	Type	Required	Description
id	String	Yes	Worker instance identifier
hostname	String	No	Container hostname
status	String	Yes	Worker state
current_job_id	UUID	No	Current job
started_at	DateTime	Yes	Worker startup time
last_heartbeat_at	DateTime	Yes	Latest heartbeat
stopped_at	DateTime	No	Graceful stop timestamp
version	String	No	Application version
created_at	DateTime	Yes	Registration timestamp
updated_at	DateTime	Yes	Update timestamp

Worker Status Values

starting
idle
processing
stopping
stopped
unhealthy

Worker Health Rule

A worker is considered unhealthy when its last heartbeat is older than a configured threshold.

Example:

WORKER_HEALTH_TIMEOUT_SECONDS=60

⸻

19. Table: audit_events

Stores immutable audit events.

Columns

Column	Type	Required	Description
id	UUID	Yes	Audit event identifier
user_id	UUID	No	Related user
migration_id	UUID	No	Related migration
migration_folder_id	UUID	No	Related folder
migration_item_id	UUID	No	Related item
event_type	String	Yes	Event classification
previous_status	String	No	State before transition
new_status	String	No	State after transition
message	Text	No	Sanitized description
metadata	JSON/Text	No	Non-sensitive context
correlation_id	String	No	Request or workflow correlation
created_at	DateTime	Yes	Event timestamp

Example Event Types

user_logged_in
user_logged_out
oauth_connected
oauth_revoked
migration_created
inventory_started
inventory_completed
migration_confirmed
migration_started
album_created
item_upload_started
item_media_created
item_confirmation_persisted
source_trashed
source_cleanup_failed
item_retry_scheduled
item_retry_requested
folder_retry_requested
migration_retry_requested
migration_cancel_requested
migration_completed
migration_failed
export_generated
source_folder_trashed
source_folder_trash_skipped_not_empty
source_folder_cleanup_failed

Audit Rules

Audit events must be append-only.

Normal application functionality must not:

* update audit events;
* delete individual audit events;
* store OAuth tokens;
* store authorization headers;
* store file binary content.

⸻

20. Table: exports

Stores generated report metadata.

Columns

Column	Type	Required	Description
id	UUID	Yes	Export identifier
user_id	UUID	Yes	Export owner
migration_id	UUID	Yes	Related migration
export_type	String	Yes	Report category
status	String	Yes	Export generation state
file_name	String	No	Generated filename
storage_path	Text	No	Internal storage path
mime_type	String	No	File content type
size_bytes	BigInteger	No	Generated size
expires_at	DateTime	No	Optional expiration
last_error_message	Text	No	Sanitized error
created_at	DateTime	Yes	Request timestamp
completed_at	DateTime	No	Generation timestamp

Export Types

unsupported_files_csv
failed_items_csv
manual_actions_csv
migration_summary_csv
audit_summary_csv

Export Status Values

pending
generating
ready
failed
expired

The API must validate export ownership before allowing download.

⸻

21. Table: application_settings

Stores per-user application preferences.

Columns

Column	Type	Required	Description
id	UUID	Yes	Settings identifier
user_id	UUID	Yes	Settings owner
delete_after_upload	Boolean	Yes	Whether cleanup is enabled by default
upload_concurrency	Integer	Yes	Requested concurrency
max_retry_attempts	Integer	Yes	Retry limit
language	String	Yes	Interface language
timezone	String	No	User display timezone
created_at	DateTime	Yes	Creation timestamp
updated_at	DateTime	Yes	Update timestamp

Constraints

UNIQUE user_id

Safety Rule

Even when delete_after_upload is enabled, every migration must still require final confirmation before Drive cleanup.

The stored setting is only a preference.

⸻

22. Data Relationships

User Relationships

User 1 → N UserSession
User 1 → N OAuthCredential
User 1 → N Migration
User 1 → N AppAlbum
User 1 → N Export
User 1 → 1 ApplicationSettings

Migration Relationships

Migration 1 → N MigrationFolder
MigrationFolder 1 → N MigrationItem
Migration 1 → N Job
Migration 1 → N AuditEvent
Migration 1 → N Export

Album Relationships

MigrationFolder N → 0..1 AppAlbum

A folder may not have an album when:

* no supported files exist;
* album creation failed;
* migration was cancelled before album creation.

⸻

23. Delete Behavior

Database deletion must be conservative.

Deleting Sessions

Sessions may be deleted after expiration.

Deleting OAuth Credentials

Credentials may be deleted during account disconnect or revocation.

Deleting Migration History

Normal users must not permanently delete migration history in the MVP.

Deleting Users

User deletion is outside the MVP.

If implemented later, it must include:

* explicit confirmation;
* OAuth revocation;
* local data export option;
* defined retention policy;
* cascading deletion or anonymization;
* audit record.

External Resources

Deleting a local database record must never automatically delete:

* Google Drive files;
* Google Photos media;
* Google Photos albums.

External destructive operations require dedicated use cases.

⸻

24. State Transition Rules

State transitions must be validated by domain logic.

Direct arbitrary updates are not allowed.

Migration Example

draft
  ↓
inventory_queued
  ↓
inventory_running
  ↓
ready_for_confirmation
  ↓
confirmed
  ↓
queued
  ↓
running
  ↓
completed

Alternative outcomes:

running → partially_completed
running → cancellation_requested → cancelled
running → failed

Item Example

discovered
  ↓
ready
  ↓
queued
  ↓
uploading_bytes
  ↓
upload_token_created
  ↓
creating_media_item
  ↓
media_item_created
  ↓
persisting_confirmation
  ↓
uploaded
  ↓
trashing_source
  ↓
completed

Cleanup failure:

uploaded
  ↓
trashing_source
  ↓
uploaded_cleanup_failed

Unsupported item:

discovered
  ↓
unsupported

⸻

25. Idempotency Strategy

The system must distinguish:

* explicit new upload requested by the user;
* accidental repetition caused by retry or restart.

Local Idempotency Identity

Use a combination of:

user_id
google_drive_file_id
google_drive_version or checksum
migration_id

Rules

* Retrying the same migration item must not create another media item after success is persisted.
* Restarting a worker must resume from the persisted state.
* A new migration may upload the same Drive file again when explicitly requested.
* Cleanup retry must not repeat the Photos upload.
* Album creation retry must reuse an already persisted album ID when available.

⸻

26. Counters and Aggregates

Migration and folder tables contain aggregate counters for efficient display.

Examples:

total_file_count
completed_file_count
failed_file_count
unsupported_file_count
processed_bytes

These counters are derived data.

Rules:

* Individual item records remain the authoritative source.
* Counter updates must occur transactionally when possible.
* A reconciliation job must be able to recalculate counters.
* Counters must never be used as the only evidence of item success.

⸻

27. Dry Run Snapshot

The confirmed dry run must be preserved.

Suggested JSON structure:

{
  "version": 1,
  "generated_at": "2026-07-18T20:00:00Z",
  "folders": [
    {
      "drive_folder_id": "external-id",
      "source_name": "Japan",
      "target_album_title": "Japan",
      "supported_photos": 120,
      "supported_videos": 8,
      "unsupported_files": 3,
      "total_bytes": 987654321
    }
  ],
  "warnings": [],
  "cleanup_enabled": true
}

The snapshot must not contain:

* OAuth tokens;
* binary content;
* authorization headers;
* raw upload tokens.

When the source inventory changes after the dry run, the application follows a single, item-level policy (DEC-033):

* the overall migration confirmation is not invalidated;
* unaffected items and folders continue processing normally against the confirmed snapshot;
* only the specific `migration_item` whose Drive version or checksum changed is paused, transitioning to `manual_action_required` with error code `DRIVE_SOURCE_CHANGED_SINCE_CONFIRMATION` (see §28);
* the user reviews and explicitly re-triggers inventory/confirmation for the affected item or folder before it can proceed.

This avoids discarding already-confirmed work on unaffected files while still requiring explicit confirmation before touching a changed source.

⸻

28. Error Model

Errors should use normalized codes.

Examples:

AUTH_TOKEN_EXPIRED
AUTH_REFRESH_FAILED
AUTH_CODE_EXCHANGE_FAILED
AUTH_SESSION_MISSING
AUTH_SESSION_INVALID
AUTH_SESSION_EXPIRED
AUTH_REAUTHENTICATION_REQUIRED
DRIVE_PERMISSION_DENIED
DRIVE_FILE_NOT_FOUND
DRIVE_DOWNLOAD_FAILED
DRIVE_TRASH_FAILED
DRIVE_REQUEST_FAILED
GOOGLE_RATE_LIMITED
PHOTOS_ALBUM_CREATE_FAILED
PHOTOS_UPLOAD_FAILED
PHOTOS_MEDIA_ITEM_CREATE_FAILED
PHOTOS_RATE_LIMITED
UNSUPPORTED_FORMAT
FILE_TOO_LARGE
NETWORK_TIMEOUT
DATABASE_LOCKED
TEMP_STORAGE_FULL
JOB_LEASE_LOST
JOB_NOT_FOUND
MIGRATION_NO_FOLDERS_SELECTED
MIGRATION_FOLDER_ALREADY_SELECTED
MIGRATION_NOT_FOUND
MIGRATION_FOLDER_NOT_FOUND
MIGRATION_ITEM_NOT_FOUND
MIGRATION_NOT_READY_FOR_DRY_RUN
MIGRATION_DRY_RUN_NOT_GENERATED
MIGRATION_NOT_READY_FOR_CONFIRMATION
MIGRATION_CONFIRMATION_VERSION_OUTDATED
MIGRATION_NOT_CANCELLABLE
DRIVE_SOURCE_CHANGED_SINCE_CONFIRMATION
UNKNOWN_ERROR

Error fields must contain:

* normalized code;
* sanitized message;
* retry classification;
* timestamp;
* related entity;
* attempt number.

External API responses must not be persisted indiscriminately when they may contain sensitive data.

⸻

29. Retry Model

Each item tracks:

attempt_count
cleanup_attempt_count
is_retryable
last_error_code
last_error_message

Retry rules:

* Automatic retry only for transient errors.
* Manual retry allowed when the error is recoverable.
* Permanent errors move to manual_action_required or failed.
* Retry limit is configurable.
* Backoff scheduling is stored in jobs.available_at.
* Cleanup retry executes only the cleanup operation.

⸻

30. Database Transactions

Transactions must remain short.

Recommended transaction boundaries:

Dry Run Inventory

* Insert folder and item metadata in batches.
* Commit periodically.
* Update aggregate counters.

Upload Confirmation

A critical transaction must:

1. persist the media item ID;
2. mark the item as uploaded;
3. append an audit event;
4. commit successfully.

Only after this transaction may Drive cleanup begin.

Drive Cleanup

A separate transaction must:

1. persist the trash result;
2. mark the item completed;
3. update counters;
4. append an audit event.

This separation prevents external cleanup from occurring before local confirmation.

⸻

31. SQLite Concurrency Rules

Backend and worker share the same SQLite volume.

Rules:

* Enable WAL.
* Keep writes short.
* Avoid a large number of parallel jobs.
* Use busy timeout.
* Retry lock errors carefully.
* Avoid running multiple schema migrations concurrently.
* Use one worker container in the MVP.
* Limit internal concurrent writes.

Default recommendation:

1 worker container
2 concurrent uploads

⸻

32. Database Migration Strategy

Alembic must control all schema changes.

Rules:

* Never modify production-like databases manually.
* Every model change requires a migration.
* Migrations must support upgrade.
* Downgrade should be provided when safe.
* Destructive schema changes require backup guidance.
* Startup applies pending migrations before readiness.
* Schema version must be visible through a diagnostic endpoint.

Migration naming example:

20260718_001_create_initial_schema
20260720_002_add_worker_heartbeat

⸻

33. Data Retention

Initial retention policy:

* Migration history: retained indefinitely.
* Audit events: retained indefinitely.
* Failed exports: may be cleaned after a configured period.
* Generated CSV files: configurable expiration.
* Temporary files: deleted after completion, cancellation or expiration.
* Expired sessions: periodically removed.
* Revoked credentials: encrypted tokens removed or nullified.

Future privacy controls may allow users to export and delete local data.

⸻

34. Backup Requirements

A backup should include:

* SQLite database;
* WAL-consistent state;
* generated reports when desired;
* schema version;
* application version.

OAuth tokens remain encrypted in the backup.

The encryption key is not stored with the backup.

A backup without the encryption key cannot restore OAuth access, which is an intentional security property.

⸻

35. Sensitive Data Classification

Highly Sensitive

refresh tokens
access tokens
session tokens
client secret
encryption keys

Sensitive

email addresses
file names
folder paths
Google resource IDs
migration history
error context

Non-Sensitive Operational Data

aggregate counts
application version
job status
schema version
duration metrics

Sensitive data must be minimized in logs and API payloads.

⸻

36. API Serialization Rules

Database models must not be returned directly through the API.

Use explicit response DTOs.

API responses must exclude:

* encrypted token fields;
* token expiry implementation details when unnecessary;
* internal storage paths;
* raw job payloads;
* internal error traces;
* session token hashes;
* worker lease internals.

Example user response:

{
  "id": "user-uuid",
  "email": "user@example.com",
  "display_name": "User",
  "google_connected": true
}

⸻

37. Index Strategy

Indexes should support the main operations.

Recommended indexes:

users.google_subject
user_sessions.session_token_hash
user_sessions.expires_at
app_albums.user_id
migrations.user_id
migrations.status
migrations.created_at
migration_folders.migration_id
migration_items.migration_folder_id
migration_items.status
migration_items.google_drive_file_id
jobs.status + jobs.available_at
jobs.lease_expires_at
audit_events.migration_id
audit_events.created_at
exports.user_id
exports.migration_id

Avoid excessive indexes in SQLite because every index increases write cost.

⸻

38. Initial SQLAlchemy Modules

Recommended organization:

backend/app/infrastructure/database/
├── base.py
├── session.py
├── types.py
├── models/
│   ├── user.py
│   ├── user_session.py
│   ├── oauth_credential.py
│   ├── app_album.py
│   ├── migration.py
│   ├── migration_folder.py
│   ├── migration_item.py
│   ├── job.py
│   ├── worker.py
│   ├── audit_event.py
│   ├── export.py
│   └── application_setting.py
└── repositories/
    ├── user_repository.py
    ├── migration_repository.py
    ├── album_repository.py
    ├── job_repository.py
    └── audit_repository.py

Domain entities should not depend directly on SQLAlchemy models.

Mapping may be explicit or carefully separated through repository implementations.

⸻

39. Repository Interfaces

Recommended domain or application interfaces:

UserRepository
OAuthCredentialRepository
AlbumRepository
MigrationRepository
MigrationFolderRepository
MigrationItemRepository
JobRepository
WorkerRepository
AuditEventRepository
ExportRepository
SettingsRepository

Examples of expected methods:

get_by_id
get_for_user
create
update
list_by_status
claim_next_job
release_expired_lease
append_audit_event
recalculate_migration_totals

Repository methods must enforce user ownership where applicable.

⸻

40. Data Model Acceptance Criteria

The data model is considered complete when:

* All entities have Alembic migrations.
* Foreign key enforcement is active.
* SQLite WAL mode is configured.
* User data is isolated.
* OAuth tokens are encrypted.
* Session tokens are hashed.
* Migration states are explicit.
* File-level progress is persistent.
* Upload and cleanup have separate states.
* Job leases survive worker restarts.
* Audit events are append-only.
* Retry counters and errors are stored.
* Album identifiers are persisted.
* Dry run snapshots are retained.
* Unsupported files can be reported.
* Aggregate counters can be reconciled.
* Database data survives container recreation.
* Schema changes are managed by Alembic.
* No sensitive token field is exposed through API schemas.
* Critical state transitions are covered by automated tests.

⸻

41. Initial Data Model Decisions

Adopted for MVP

* SQLite with WAL mode.
* UUID internal identifiers.
* SQLAlchemy 2.
* Alembic migrations.
* Persistent database volume.
* Encrypted OAuth tokens.
* Hashed session tokens.
* Persistent database-backed job queue.
* Explicit migration and item states.
* Separate upload and Drive cleanup states.
* Append-only audit events.
* Local idempotency based on Drive identifiers and version metadata.
* Aggregate counters with reconciliation support.

Deferred

* PostgreSQL.
* Redis.
* Distributed locks.
* Multiple worker containers.
* Full data deletion workflow.
* Historical media synchronization.
* Global duplicate detection.
* Event sourcing.
* External analytics database.
* Cloud backup automation.

These features must only be introduced when justified by future project requirements.