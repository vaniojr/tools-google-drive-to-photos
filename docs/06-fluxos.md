# 06 - Application Workflows

# Google Drive → Google Photos Migrator

**Version:** 1.0  
**Status:** Draft

---

# 1. Purpose

This document defines every workflow executed by the application.

Unlike the data model and architecture documents, this file describes **how the system behaves** from the user's perspective and how internal components interact during each operation.

Every workflow should be deterministic, auditable and recoverable.

---

# 2. Workflow Principles

Every workflow follows the same principles:

- User confirmation before destructive actions
- Persist state before external cleanup
- Recover from interruptions
- Retry only safe operations
- Never lose execution history
- Never expose sensitive information

---

# 3. Authentication Workflow

## Objective

Authenticate a Google account and authorize access to:

- Google Drive
- Google Photos

---

## Flow

```text
User

↓

Click "Sign in with Google"

↓

Backend generates OAuth URL

↓

Browser redirects to Google

↓

User grants permissions

↓

Google redirects to Backend

↓

Backend validates authorization code

↓

Backend receives tokens

↓

Encrypt tokens

↓

Store credentials

↓

Create session

↓

Redirect user to Dashboard
```

---

## Failure Cases

- User cancels login
- Invalid authorization code
- Missing permissions
- Expired authorization
- Google unavailable

No local user session should be created if authentication fails.

---

# 4. Application Startup Workflow

```text
Docker Compose

↓

Backend starts

↓

Run Alembic migrations

↓

SQLite ready

↓

Worker starts

↓

Frontend starts

↓

User opens application

↓

Backend validates session

↓

Dashboard loads
```

---

# 5. Browse Google Drive Workflow

```text
User

↓

Open Drive Explorer

↓

Backend requests folders

↓

Google Drive API

↓

Return folder tree

↓

Frontend displays folders
```

Lazy loading should be used.

Subfolders are requested only when expanded.

---

# 6. Folder Selection Workflow

The user may:

- Click
- CTRL/CMD Click
- SHIFT Select
- Drag multiple folders

Selected folders become the migration source.

No API call is made yet.

---

# 7. Drag & Drop Workflow

```text
Select folders

↓

Drag

↓

Drop on Photos Panel

↓

Create Migration Draft

↓

Queue Inventory Job
```

Dropping folders does **not** immediately start uploads.

---

# 8. Inventory Workflow

Purpose:

Analyze every selected folder.

```text
Migration Draft

↓

Worker

↓

Google Drive

↓

Read files

↓

Classify media

↓

Calculate size

↓

Detect unsupported files

↓

Persist results

↓

Update migration
```

Inventory never uploads files.

---

# 9. Dry Run Workflow

After inventory completes:

```text
Migration

↓

Generate Dry Run

↓

Frontend displays

Albums

Photos

Videos

Unsupported files

Warnings

Estimated size

↓

User reviews
```

Dry Run modifies only the local database.

No Google Photos changes occur.

---

# 10. Confirmation Workflow

The user chooses:

```
Confirm
```

or

```
Cancel
```

If cancelled:

Migration status becomes

```
cancelled
```

No uploads occur.

---

# 11. Migration Execution Workflow

```text
User confirms

↓

Create execution jobs

↓

Worker starts

↓

Create Album

↓

Upload media

↓

Validate

↓

Persist

↓

Move source to Trash

↓

Update progress

↓

Repeat
```

---

# 12. Album Creation Workflow

```text
Folder

↓

Generate album name

↓

Check duplicates

↓

Google Photos

↓

Album created

↓

Persist album

↓

Continue
```

If album creation fails:

- retry
- record error
- stop folder execution

---

# 13. Duplicate Album Workflow

If:

```
Japan
```

already exists

Create:

```
Japan (2)
```

If necessary:

```
Japan (3)
```

Continue until available.

---

# 14. File Processing Workflow

Each file is processed independently.

```text
Ready

↓

Download

↓

Upload Bytes

↓

Create Media Item

↓

Persist Success

↓

Trash Original

↓

Completed
```

---

# 15. Unsupported File Workflow

```text
Discovered

↓

Unsupported

↓

Record reason

↓

Appear in report

↓

Remain in Drive
```

Unsupported files never block the migration.

---

# 16. Upload Workflow

```text
Download File

↓

Upload Bytes

↓

Receive Upload Token

↓

Create Media Item

↓

Receive Media Item ID

↓

Persist
```

The Upload Token is temporary.

The permanent identifier is the Media Item ID.

---

# 17. Validation Workflow

Upload is considered successful only after:

```text
Media Item created

↓

Persisted locally

↓

Audit recorded
```

Only then may cleanup begin.

---

# 18. Cleanup Workflow

```text
Uploaded

↓

Move Drive file to Trash

↓

Success

↓

Completed
```

If cleanup fails:

```text
uploaded_cleanup_failed
```

The upload is **not** repeated.

## 18.1 Folder-Level Cleanup (DEC-065)

Once every item in a folder finishes cleanly (`status == "completed"`, never
`partially_completed`, which by definition left something in Drive on
purpose), the selected Drive folder itself is also moved to Trash — not
just its files:

```text
Folder reaches "completed"

↓

Fresh Drive listing of the folder's direct children

↓

Listing is empty?
  Yes → move folder to Trash → mark trashed_at
  No  → leave folder in Drive (source_folder_trash_skipped_not_empty)
```

The fresh listing exists because this application's inventory only ever
looks at direct children (07-roadmap.md Phase 3) — a subfolder would never
appear in `migration_items` at all, and a file could have been added to the
Drive folder after confirmation. Trashing a non-empty folder would also
drag along any unsupported files still inside it, breaking the guarantee
that unsupported files remain in Google Drive (09-google-api.md §82).

---

# 19. Retry Workflow

Retry only executes failed steps, and always at the level requested — a
single file, a whole folder (every eligible item in it), or the entire
migration (every eligible folder) — per FR-016 (07-roadmap.md Phase 8).

Example:

Upload failed

↓

Retry upload

Cleanup failed

↓

Retry cleanup only

Album already exists

↓

Reuse stored Album ID

Retry never reuses the old terminal `Job` row — it always creates a brand
new one, so the original attempt's outcome stays in history (DEC-068,
FR-017/BR-009).

## 19.1 Manual Action Retry (DEC-068)

`manual_action_required` items (the Critical Ambiguity Window, DEC-058 —
Google Photos returned an error but the media item may have actually been
created) are retryable, but never automatically:

```text
User clicks "Review"

↓

Disclosed risk message: retrying could create a duplicate

↓

User clicks "Retry anyway"

↓

Same retry path as any other failed item
```

There is no correlation-search API to safely auto-resolve this ambiguity
(DEC-058), so the disclosed-risk confirmation is the accepted mitigation
rather than a silent automatic retry.

---

# 20. Worker Recovery Workflow

If Worker crashes:

```text
Restart

↓

Recover jobs

↓

Read leases

↓

Resume unfinished work
```

Completed items are skipped.

---

# 21. Docker Restart Workflow

```text
Docker stops

↓

SQLite persists

↓

Docker starts

↓

Worker resumes

↓

Migration continues
```

No migration should restart from zero.

---

# 22. Cancellation Workflow

```text
User clicks Cancel

↓

No new jobs

↓

Current atomic task finishes

↓

Migration

↓

Cancelled
```

Already completed uploads remain valid.

---

# 23. OAuth Token Refresh Workflow

```text
API request

↓

Token expired

↓

Refresh token

↓

Google

↓

New token

↓

Encrypt

↓

Update database

↓

Continue request
```

If refresh fails:

User must authenticate again.

---

# 24. Progress Update Workflow

Worker

↓

Database

↓

Backend

↓

REST (polled by the frontend on a fixed interval)

↓

Frontend

↓

Update progress bars

**Server-Sent Events were deferred past Phase 9 (DEC-070)** — the diagram
above used to show SSE as the delivery mechanism; polling already meets
"near real time" for this MVP's acceptance criteria, and any future SSE
addition must keep this REST path working as a fallback (08-testes.md §27).

---

# 25. Export Workflow

```text
User requests CSV

↓

Create "pending" export row + queue generate_export job (never generated
inline in the request/response cycle — DEC-071)

↓

Worker generates the file, neutralizing every cell against CSV injection
(08-testes.md §28)

↓

Persist metadata, mark "ready"

↓

Download available

↓

Export queues its own expire_export job (available_at = expires_at) —
self-scheduling expiry, no separate cleanup scheduler component (DEC-071)

↓

expire_export job deletes the file, marks the row "expired"
```

Supported exports:

- Unsupported files
- Failed items
- Manual actions
- Migration summary
- Audit summary

---

# 26. Audit Workflow

Every important event creates an immutable record.

Actually wired `event_type` values (DEC-061 deliberately scoped this to the
Phase 7 safety chain plus Phase 8's retry/cancel events — not the full
vocabulary this document originally sketched, e.g. `user_logged_in` or
`oauth_connected` are not written by any phase yet):

```text
item_upload_started

item_media_created

item_confirmation_persisted

source_trashed

source_cleanup_failed

source_folder_trashed

source_folder_trash_skipped_not_empty

source_folder_cleanup_failed

item_retry_requested

folder_retry_requested

migration_retry_requested

migration_cancel_requested
```

Audit records are never edited. Every migration's full timeline is
readable via `GET /api/migrations/{id}/audit-timeline` (07-roadmap.md
Phase 9), newest first, paginated.

## 26.1 Migration History & Review Workflow (Phase 9)

```text
User opens /migrations

↓

GET /api/migrations (newest first, paginated)

↓

User clicks a migration

↓

/migrations/:id — same MigrationStatusView used right after creating a
migration, plus:
  - Error panel (GET .../review-items?kind=errors)
  - Unsupported file panel (GET .../review-items?kind=unsupported)
  - CSV reports (see Export Workflow above)
  - Audit timeline (see Audit Workflow above)
```

Unlike the per-folder file list (Phase 6), the error/unsupported panels
scan every folder of the migration at once — the user never has to expand
each folder individually to find what needs attention.

## 26.2 Dashboard & Worker Status Workflow (Phase 9)

```text
Dashboard loads

↓

GET /api/dashboard/summary — total/active migrations, albums created,
files/bytes migrated, items needing attention (scoped to the caller's own
data, aggregated directly from the migrations table's roll-up columns —
never re-derived from migration_items)

↓

GET /api/workers — every worker's registered status and heartbeat
freshness, using the same staleness threshold as the Docker healthcheck
(DEC-037), rendered as a badge in the app header
```

---

# 27. Error Workflow

Whenever an error occurs:

```text
Detect

↓

Classify

↓

Persist

↓

Notify user

↓

Determine retry
```

Every error receives:

- Code
- Message
- Timestamp
- Entity
- Retry classification

---

# 28. Session Expiration Workflow

```text
Request

↓

Session expired

↓

Redirect login

↓

Authenticate

↓

Resume
```

No migration data is lost.

---

# 29. Logout Workflow

```text
Logout

↓

Destroy session

↓

Keep OAuth

↓

Redirect Login
```

Optional future feature:

Disconnect Google Account.

---

# 30. Disconnect Google Workflow (Future)

```text
Disconnect

↓

Revoke OAuth

↓

Delete credentials

↓

Invalidate session

↓

Return Login
```

Migration history remains.

---

# 31. Temporary File Workflow

```text
Download

↓

Store temp

↓

Upload

↓

Delete temp file

↓

Next file
```

Temporary files must never accumulate indefinitely.

---

# 32. Migration State Machine

The diagrams in this section are simplified illustrations. `05-modelo-dados.md` §13, §14 and §15 are the canonical source for every state name (see DEC-032); this document must not introduce alternate names.

```text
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
```

Alternative paths:

```text
running

↓

partially_completed

running

↓

cancellation_requested

↓

cancelled

running

↓

failed
```

---

# 33. Item State Machine

State names match `05-modelo-dados.md` §15 exactly.

```text
discovered

↓

ready

↓

queued

↓

downloading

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
```

Alternative — unsupported file:

```text
discovered

↓

unsupported
```

Alternative — cleanup failure (see DEC-033 for the related "source changed after confirmation" rule):

```text
uploaded

↓

trashing_source

↓

uploaded_cleanup_failed
```

---

# 34. Worker State Machine

```text
starting

↓

idle

↓

processing

↓

idle

↓

stopping

↓

stopped
```

---

# 35. End-to-End Workflow

```text
Login

↓

Browse Drive

↓

Select folders

↓

Drag to Photos

↓

Inventory

↓

Dry Run

↓

Confirm

↓

Create Albums

↓

Upload Media

↓

Validate

↓

Trash Originals

↓

Generate Report

↓

History Updated
```

---

# 36. Failure Recovery Matrix

| Failure | Recovery |
|----------|----------|
| Backend restart | Resume from database |
| Worker restart | Resume leased jobs |
| Docker restart | Resume migration |
| Network timeout | Retry |
| Google rate limit | Backoff + Retry |
| Upload failure | Retry upload |
| Cleanup failure | Retry cleanup only |
| Session expiration | Reauthenticate |
| Album exists | Create numbered album |
| Unsupported file | Skip and report |

---

# 37. Success Criteria

The workflow implementation is complete when:

- Authentication succeeds.
- Inventory works independently.
- Dry Run never changes Google resources.
- Confirmation is mandatory.
- Uploads are resumable.
- Cleanup happens only after validation.
- Worker recovers after restart.
- Retry never duplicates completed work.
- Progress updates in real time.
- History remains consistent.
- Audit events are immutable.
- Docker restart never loses migration state.
- Every workflow is covered by automated tests.