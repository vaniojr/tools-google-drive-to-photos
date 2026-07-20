# 07 - Implementation Roadmap
# Google Drive → Google Photos Migrator
**Version:** 1.0  
**Status:** Draft  
**Development Strategy:** Incremental delivery  
**Primary Goal:** Build a reliable MVP without implementing the entire system at once
---
# 1. Purpose
This document defines the implementation roadmap for the Google Drive → Google Photos Migrator.
The roadmap organizes development into sequential phases with:
- clear objectives;
- defined deliverables;
- acceptance criteria;
- technical validation;
- documentation updates;
- explicit stop points for review.
The project must be implemented one phase at a time.
No later phase should begin before the current phase is:
- implemented;
- tested;
- documented;
- reviewed;
- approved.
---
# 2. Roadmap Principles
The development process must follow these principles:
1. Build the smallest useful foundation first.
2. Validate Google API capabilities before depending on them.
3. Prioritize safety over speed.
4. Persist state before executing destructive operations.
5. Keep every phase independently testable.
6. Avoid premature scalability.
7. Keep Docker working from the beginning.
8. Update documentation after every phase.
9. Stop after each phase and wait for approval.
10. Do not implement features outside the approved phase.
---
# 3. Phase Overview
```text
Phase 0 — Project Foundation
Phase 1 — Authentication and User Session
Phase 2 — Google Drive Explorer
Phase 3 — Migration Draft and Inventory
Phase 4 — Dry Run
Phase 5 — Google Photos Album Creation
Phase 6 — Media Upload Pipeline
Phase 7 — Validation and Drive Cleanup
Phase 8 — Retry, Recovery and Cancellation
Phase 9 — Progress, History and Reports
Phase 10 — Hardening and MVP Release

⸻

4. Phase 0 — Project Foundation

Objective

Create the technical foundation required for all future development.

No Google integration should be implemented in this phase.

⸻

Scope

* Repository structure
* Docker Compose
* Frontend skeleton
* Backend skeleton
* Worker skeleton
* SQLite integration
* Alembic setup
* Basic health checks
* Logging foundation
* Environment configuration
* Test infrastructure
* Code quality tools

⸻

Backend Deliverables

* FastAPI application
* /health/live
* /health/ready
* SQLAlchemy configuration
* SQLite connection
* Initial Alembic migration, creating the `workers` table (DEC-036)
* Shared configuration module
* Structured logging
* Basic exception handling
* Test setup with pytest

⸻

Frontend Deliverables

* React + TypeScript + Vite
* Tailwind CSS
* React Router
* Initial layout
* Placeholder dashboard
* API client
* Health status display
* Vitest configuration
* React Testing Library configuration

⸻

Worker Deliverables

* Worker process starts in Docker
* Worker ID generation
* Worker heartbeat, persisted to the `workers` table (DEC-036)
* Worker healthcheck command reading the persisted heartbeat (DEC-037)
* Graceful shutdown
* Placeholder job polling loop

⸻

Docker Deliverables

* compose.yaml
* compose.dev.yaml
* Frontend Dockerfile
* Backend Dockerfile
* Shared backend image for worker
* Named volumes
* Internal network
* Health checks
* .dockerignore
* .env.example

⸻

Documentation Deliverables

Update:

* 03-arquitetura.md
* 04-docker.md
* 05-modelo-dados.md
* 07-roadmap.md
* CLAUDE.md

Only if implementation decisions differ from the documented design.

⸻

Acceptance Criteria

* docker compose up --build starts all services.
* Frontend opens on http://localhost:3000.
* Backend opens on http://localhost:8000.
* OpenAPI is available on /docs.
* Liveness endpoint returns success.
* Readiness endpoint validates SQLite.
* Worker starts and writes heartbeat information.
* SQLite data persists after container recreation.
* Backend tests run inside Docker.
* Frontend tests run inside Docker.
* Linting runs inside Docker.
* No Google API integration exists yet.
* Documentation is synchronized.

⸻

Stop Condition

Stop development after Phase 0.

Present:

* implemented structure;
* Docker status;
* test results;
* known issues;
* documentation changes.

Wait for approval before Phase 1.

⸻

5. Phase 1 — Authentication and User Session

Objective

Implement secure Google OAuth authentication and local user sessions.

⸻

Scope

* Google OAuth 2.0
* User creation
* User login
* User logout
* OAuth token encryption
* Local session management
* Session validation
* Token refresh foundation
* Multiple-user isolation

⸻

Backend Deliverables

* OAuth login endpoint
* OAuth callback endpoint
* Session endpoint
* Logout endpoint
* User persistence
* OAuth credential persistence
* Token encryption service
* Session token hashing
* Authentication middleware
* Current user dependency
* Authorization ownership checks

⸻

Frontend Deliverables

* Login page
* “Sign in with Google” action
* Authentication callback handling
* Logged-in user display
* Logout action
* Session-expired handling
* Protected routes

⸻

Database Deliverables

Implement tables:

* users
* user_sessions
* oauth_credentials
* application_settings

⸻

Security Deliverables

* OAuth tokens never returned to frontend
* Refresh tokens encrypted
* Session tokens stored only as hashes
* Secrets excluded from logs
* OAuth callback validates state
* Secure cookie configuration
* CORS restricted to configured frontend URL

⸻

Tests

* OAuth callback success
* OAuth callback invalid state
* User creation
* Existing user login
* Session validation
* Logout
* Session expiration
* Token encryption and decryption
* Cross-user access rejection

Google OAuth must be mocked in automated tests.

⸻

Acceptance Criteria

* User can authenticate with Google.
* User is created or updated locally.
* User session persists between page reloads.
* User can log out.
* Expired sessions are rejected.
* OAuth tokens are encrypted in SQLite.
* OAuth tokens do not appear in frontend payloads.
* Multiple users remain isolated.
* Tests pass inside Docker.
* Documentation is updated.

⸻

Stop Condition

Stop after authentication is fully functional and tested.

Do not implement Drive browsing yet.

⸻

6. Phase 2 — Google Drive Explorer

Objective

Allow authenticated users to browse and select Google Drive folders.

⸻

Scope

* Google Drive API adapter
* Root folder listing
* Lazy loading
* Breadcrumb navigation
* Folder search
* Multiple selection
* Drag-ready folder representation

Files should not yet be migrated.

⸻

Backend Deliverables

* Drive connector interface
* Google Drive adapter
* Folder list endpoint
* Folder children endpoint
* Folder search endpoint
* OAuth token refresh integration
* Drive error normalization
* User ownership enforcement

⸻

Frontend Deliverables

* Drive explorer panel
* Folder tree
* Lazy loading
* Expand and collapse
* Breadcrumb
* Search
* Single selection
* Multiple selection
* Keyboard selection behavior
* Loading and error states

⸻

Tests

* Root folder listing
* Child folder listing
* Empty folder
* Pagination
* Permission errors
* Token refresh
* Rate limit normalization
* User isolation
* Frontend selection behavior
* Frontend folder search

Google Drive must be mocked in automated tests.

⸻

Acceptance Criteria

* Authenticated user can browse Drive folders.
* Folder loading is lazy.
* User can search folders.
* User can select one or multiple folders.
* Folder selection persists in the current interface state.
* Files are not uploaded.
* Subfolder recursion is not performed.
* Google errors are presented safely.
* Tests pass.
* Documentation is updated.

⸻

Stop Condition

Stop after folder browsing and selection work reliably.

Do not create migrations or albums yet.

⸻

7. Phase 3 — Migration Draft and Inventory

Objective

Create migration drafts and analyze selected folders.

⸻

Scope

* Drag and drop interaction
* Migration draft creation
* Persistent inventory jobs
* Direct-child file discovery
* Media classification
* Size calculation
* Unsupported file identification
* Folder and file persistence

⸻

Backend Deliverables

* Create migration draft endpoint
* Inventory job creation
* Job repository
* Worker job claim logic
* Job lease mechanism
* Drive file metadata listing
* Supported-format classification
* Inventory counters
* Audit events
* Migration and item state transitions

⸻

Frontend Deliverables

* Drag selected folders to destination panel
* Create migration draft
* Inventory progress screen
* Folder inventory results
* Unsupported file summary
* Inventory error display

⸻

Database Deliverables

Implement tables:

* migrations
* migration_folders
* migration_items
* jobs
* workers (finalize — created in Phase 0 per DEC-036; add the `current_job_id` foreign key to `jobs` here)
* audit_events

⸻

Rules

* Only files directly inside selected folders are inventoried.
* Subfolders are ignored.
* No Google Photos album is created.
* No file is uploaded.
* No Drive file is trashed.
* Repeated folder selection inside the same migration is rejected.

⸻

Tests

* Migration draft creation
* Multiple folder inventory
* Direct-child files only
* Subfolder exclusion
* Supported photo classification
* Supported video classification
* Unsupported classification
* Job lease recovery
* Worker restart behavior
* Counter reconciliation
* Duplicate folder rejection

⸻

Acceptance Criteria

* User can drag selected folders.
* Migration draft is persisted.
* Inventory runs in worker.
* Files are classified correctly.
* Subfolders are ignored.
* Counts and sizes are persisted.
* Worker restart resumes inventory.
* Unsupported files are recorded.
* No Google Photos resource is created.
* No source file is modified.
* Tests pass.
* Documentation is updated.

⸻

Stop Condition

Stop after inventory produces reliable persistent results.

⸻

8. Phase 4 — Dry Run

Objective

Generate and display a complete migration simulation before execution.

⸻

Scope

* Dry run generation
* Album title planning
* Duplicate title planning
* Estimated media totals
* Unsupported file details
* Warnings
* Manual action requirements
* Confirmation versioning
* User confirmation

⸻

Backend Deliverables

* Dry run generation use case
* Dry run snapshot persistence
* Album title reservation logic
* Duplicate suffix algorithm
* Confirmation endpoint
* Confirmation version validation
* Migration cancellation before execution

⸻

Frontend Deliverables

* Dry run review page
* Folder summary
* Planned album names
* Photo and video counts
* Unsupported file list
* Estimated size
* Warning panel
* Cleanup confirmation
* Confirm button
* Cancel button

⸻

Rules

* Dry run must not modify Google Drive.
* Dry run must not modify Google Photos.
* Every execution requires confirmation.
* Confirmation applies only to the current dry run version.
* A changed inventory pauses only the affected item (`manual_action_required`, `DRIVE_SOURCE_CHANGED_SINCE_CONFIRMATION`); it does not invalidate the rest of the migration's confirmation (DEC-033, see `05-modelo-dados.md` §27).
* A folder without supported media must not plan an album.

⸻

Tests

* Dry run generation
* Duplicate album naming
* Empty supported-media folder
* Unsupported file display
* Snapshot versioning
* Invalid confirmation version
* Cancellation
* No external write operations

⸻

Acceptance Criteria

* User can review a complete dry run.
* Planned album names are deterministic.
* Duplicate names receive suffixes.
* Unsupported items are visible.
* Estimated size is visible.
* Cleanup action requires explicit approval.
* Confirming the dry run persists approval.
* Cancelling prevents execution.
* Dry run performs no external writes.
* Tests pass.
* Documentation is updated.

⸻

Stop Condition

Stop after dry run and confirmation are complete.

Do not create albums or upload files yet.

⸻

9. Phase 5 — Google Photos Album Creation

Objective

Create Google Photos albums for confirmed migration folders.

⸻

Scope

* Google Photos adapter
* Application-created album persistence
* Album creation jobs
* Album title conflict handling
* Album creation retry
* Managed album listing

⸻

Backend Deliverables

* Google Photos connector interface
* Google Photos adapter
* Album creation use case
* Album persistence
* Album creation job
* Album status transitions
* Managed album list endpoint
* Album creation audit events

⸻

Frontend Deliverables

* Google Photos managed-album panel
* Album creation progress
* Album creation error display
* Retry album creation
* Album metadata display

⸻

Database Deliverables

Implement or finalize:

* app_albums
* migration folder album relationship

⸻

Rules

* Only confirmed migrations may create albums.
* Only folders with supported files create albums.
* The application displays only albums it created.
* Existing persisted album IDs must be reused during retries.
* Album creation success must be persisted immediately.
* Media upload is not implemented in this phase.
* Retry in this phase is automatic-only (job queue backoff, ambiguous-
  timeout reconciliation). A user-triggered "Retry" action is Phase 8's
  scope, consistent with that phase owning "Retry, Recovery and
  Cancellation" (DEC-056).

⸻

Tests

* Album creation
* Duplicate title handling
* Album persistence
* Retry after timeout
* Reuse persisted album
* Managed album listing
* Cross-user album isolation
* Empty folder behavior

⸻

Acceptance Criteria

* Confirmed folder creates one album.
* Folder without supported media creates no album.
* Duplicate titles receive suffixes.
* Created album ID is persisted.
* Retry does not create unnecessary duplicates.
* Frontend shows application-managed albums.
* No media upload occurs.
* Tests pass.
* Documentation is updated.

⸻

Stop Condition

Stop after album creation is stable and auditable.

⸻

10. Phase 6 — Media Upload Pipeline

Objective

Upload supported media files to Google Photos and associate them with the correct albums.

⸻

Scope

* Drive file download or streaming
* Temporary file management
* Upload token request
* Media item creation
* Album association
* File-level state persistence
* Controlled concurrency
* Transient retry

Drive cleanup remains disabled in this phase.

⸻

Backend and Worker Deliverables

* File processing job
* Drive download stream
* Temporary storage manager
* Photos byte upload
* Media item creation
* Album association
* Upload checkpoint persistence
* Upload error normalization
* Retry with backoff
* Upload concurrency control

⸻

Frontend Deliverables

* File-level progress
* Folder progress
* Overall progress
* Current operation
* Upload errors
* Retry action for failed uploads

⸻

Rules

* Every file is uploaded again when included in a new migration.
* Retry within the same migration must not duplicate a persisted successful item.
* Upload token alone is not success.
* Media item ID must be persisted.
* Original Drive file remains untouched.
* Unsupported files remain skipped.
* Large files must not be loaded fully into memory.

⸻

Tests

* Photo upload
* Video upload
* Album association
* Upload token failure
* Media item creation failure
* Network timeout
* Rate limit retry
* Worker restart after upload
* Persisted success skip
* Temporary file cleanup
* Concurrent upload limit

⸻

Acceptance Criteria

* Supported photos upload successfully.
* Supported videos upload successfully.
* Media items are associated with the correct album.
* Media item IDs are persisted.
* Retry skips already persisted success.
* Worker restart resumes safely.
* Temporary files are cleaned.
* Drive originals remain unchanged.
* Progress is visible.
* Tests pass.
* Documentation is updated.

⸻

Stop Condition

Stop after uploads are stable.

Do not trash Drive files yet.

⸻

11. Phase 7 — Validation and Drive Cleanup

Objective

Complete the safe migration flow by validating persisted uploads and moving source files to Drive Trash.

⸻

Scope

* Final upload confirmation
* Critical persistence transaction
* Drive trash operation
* Cleanup-specific retry
* Cleanup failure state
* Explicit destructive confirmation enforcement

⸻

Backend and Worker Deliverables

* Upload validation use case
* Confirmation persistence transaction
* Cleanup job
* Drive trash adapter operation
* Cleanup retry
* Cleanup audit events
* uploaded_cleanup_failed state
* Cleanup reconciliation

Addendum (post-approval, real-account validation, 2026-07-19): the
selected Drive folder itself is also moved to Trash once every item
inside it finishes cleanly — classified under Change Control (SS18) as a
current-phase requirement altering scope, approved by the user before
implementation. Only trashed when the folder reached `completed` (never
`partially_completed`) and a fresh Drive listing confirms it is genuinely
empty of both files and subfolders at that moment — see DEC-065 for the
full safety reasoning (trashing a non-empty folder would drag along
unsupported files or un-inventoried subfolders this application never
touched).

⸻

Rules

The required order is:

Media item created
↓
Media item ID persisted
↓
Audit event committed
↓
Drive source moved to Trash

The application must never:

Trash source
↓
Persist upload later

Cleanup retry must not upload the media again.

⸻

Frontend Deliverables

* Cleanup progress
* Uploaded-but-not-cleaned status
* Cleanup retry action
* Manual action instructions
* Clear destructive-action warning

⸻

Tests

* Successful upload and cleanup
* Local persistence failure before cleanup
* Drive trash failure
* Cleanup retry only
* Permission denied
* Missing source file
* Worker crash before cleanup
* Worker crash after external trash response
* No repeated media upload

⸻

Acceptance Criteria

* Cleanup starts only after local upload confirmation.
* Drive file is moved to Trash, not permanently deleted.
* Cleanup failure does not repeat upload.
* Cleanup retry is isolated.
* Audit trail records every cleanup result.
* Explicit user confirmation is enforced.
* Interrupted cleanup can be reconciled.
* Tests pass.
* Documentation is updated.

⸻

Stop Condition

Stop after the complete migration safety chain is validated.

⸻

12. Phase 8 — Retry, Recovery and Cancellation

Objective

Make the migration process resilient to failures and interruptions.

⸻

Scope

* Single-item retry
* Folder retry
* Migration retry
* Automatic transient retry
* Exponential backoff
* Job lease recovery
* Docker restart recovery
* Cancellation
* Reconciliation jobs
* Manual action states

⸻

Backend Deliverables

* Retry endpoints
* Cancellation endpoint
* Retry eligibility rules
* Backoff scheduling
* Lease expiration recovery
* Migration reconciliation
* Folder reconciliation
* Item reconciliation
* Cancellation state transitions

⸻

Worker Deliverables

* Stop claiming work after cancellation request
* Finish or checkpoint atomic operations
* Recover expired jobs
* Skip completed items
* Retry only failed stage
* Preserve external success

⸻

Frontend Deliverables

* Retry single file
* Retry folder
* Retry migration
* Cancel migration
* Recovery status
* Manual action panel
* Retry eligibility explanation

⸻

Tests

* Retry upload failure
* Retry cleanup failure
* Retry album creation failure
* Completed item skipped
* Folder retry
* Migration retry
* Cancellation before upload
* Cancellation during upload
* Worker crash
* Docker restart
* Expired lease recovery
* Retry exhaustion

⸻

Acceptance Criteria

* User can retry one file.
* User can retry one folder.
* User can retry the entire migration.
* Completed steps are not repeated.
* Automatic retry uses backoff.
* Cancellation stops new work.
* Worker restart resumes safely.
* Docker restart preserves progress.
* Exhausted items become manual-action or failed.
* Tests pass.
* Documentation is updated.

⸻

Stop Condition

Stop after failure recovery scenarios are demonstrated.

⸻

13. Phase 9 — Progress, History and Reports

Objective

Complete the operational user experience and audit visibility.

⸻

Scope

* Server-Sent Events
* Real-time progress
* Migration history
* Migration details
* Error panel
* Unsupported file panel
* CSV exports
* Dashboard
* Worker status
* Audit timeline

⸻

Backend Deliverables

* SSE endpoint
* Migration progress endpoint
* Migration history endpoint
* Migration detail endpoint
* Audit timeline endpoint
* Export generation
* Secure export download
* Dashboard summary endpoint

⸻

Frontend Deliverables

* Overall progress
* Folder progress
* File progress
* Migration history
* Migration details
* Error panel
* Unsupported file panel
* Audit timeline
* CSV download
* Dashboard metrics
* Worker health indicator

⸻

Database Deliverables

Implement or finalize:

* exports
* export cleanup rules
* dashboard queries

⸻

Export Types

* Unsupported files
* Failed items
* Manual actions
* Migration summary
* Audit summary

⸻

Tests

* SSE authorization
* Progress event delivery
* Reconnection behavior
* History isolation
* Export ownership
* CSV contents
* Dashboard counters
* Audit timeline ordering
* Expired export behavior

⸻

Acceptance Criteria

* Progress updates in near real time.
* User can review migration history.
* User can open migration details.
* Errors are classified and visible.
* Unsupported files are visible.
* CSV reports can be generated.
* Exports are user-isolated.
* Dashboard displays useful metrics.
* Audit events are visible but immutable.
* Tests pass.
* Documentation is updated.

⸻

Phase 9 Addendum

Server-Sent Events and the SSE endpoint listed above under Scope/Backend
Deliverables were deliberately deferred (DEC-070) — the user chose to keep
REST polling for this phase rather than build a new connection-lifecycle
concern (auth over long-lived connections, reconnection, backpressure)
without a concrete gap it closes yet. Every other deliverable — migration
history, migration details, error/unsupported panels, CSV exports (five
types, worker-generated, self-scheduling expiry per DEC-071), dashboard
summary, worker status, audit timeline — is implemented, tested and
documented as scoped.

⸻

Stop Condition

Stop after the complete user workflow is visible and auditable.

⸻

14. Phase 10 — Hardening and MVP Release

Objective

Prepare the application for reliable local use.

⸻

Scope

* Full regression testing
* Security review
* API-limit validation
* Performance validation
* Large-file tests
* Recovery tests
* Docker cleanup
* Documentation completion
* Backup and restore
* Release checklist

⸻

Security Review

Validate:

* OAuth state protection
* Token encryption
* Session security
* User isolation
* Secret handling
* Log redaction
* Export authorization
* Internal path protection
* CORS configuration
* No frontend token exposure

⸻

Reliability Review

Validate:

* Worker crash recovery
* Backend restart recovery
* Docker restart recovery
* SQLite lock handling
* Rate limit handling
* Network interruption
* Temporary disk exhaustion
* Duplicate retry prevention
* Cleanup safety
* Counter reconciliation

⸻

Performance Review

Test:

* Large folders
* Large media files
* Multiple folders
* Upload concurrency
* Temporary storage limits
* Browser rendering with many files
* SSE event frequency
* SQLite write contention

⸻

Documentation Deliverables

Finalize:

* 01-product.md
* 02-requisitos.md
* 03-arquitetura.md
* 04-docker.md
* 05-modelo-dados.md
* 06-fluxos.md
* 07-roadmap.md
* 08-testes.md
* 09-google-api.md
* CLAUDE.md
* PROMPT.md
* README.md
* .env.example

⸻

Operational Deliverables

* Startup instructions
* OAuth setup instructions
* Backup instructions
* Restore instructions
* Troubleshooting guide
* Log inspection commands
* Data reset warning
* Known limitations
* Release notes

⸻

Acceptance Criteria

* All automated tests pass.
* Full workflow works from login to cleanup.
* Restart recovery is validated.
* No completed item is duplicated during retry.
* Source cleanup occurs only after persisted success.
* OAuth tokens remain encrypted.
* Secrets do not appear in logs.
* Docker starts from a clean clone.
* Backup and restore are tested.
* Google API limitations are documented.
* Known limitations are documented.
* MVP release checklist is approved.

⸻

Stop Condition

The MVP is considered ready only after explicit approval of the release checklist.

⸻

15. Suggested Milestones

Milestone 1
Phases 0–2
Foundation, authentication and Drive browsing
Milestone 2
Phases 3–4
Inventory and Dry Run
Milestone 3
Phases 5–7
Album creation, upload and safe cleanup
Milestone 4
Phases 8–9
Recovery, history and reports
Milestone 5
Phase 10
MVP hardening and release

⸻

16. Priority Classification

Must Have for MVP

* Docker environment
* Authentication
* Multi-user isolation
* Drive folder browsing
* Multiple folder selection
* Inventory
* Dry run
* Album creation
* Upload
* Validation
* Drive Trash cleanup
* Retry
* Worker recovery
* Migration history
* Error reporting
* Unsupported-file reporting
* Audit trail

⸻

Should Have for MVP

* Drag and drop
* File-level progress
* CSV exports
* Dashboard
* SSE updates
* Worker health display
* Backup documentation

⸻

Could Have After MVP

* Dark mode
* Advanced filtering
* Search inside history
* Configurable report retention
* Production-like local profile
* Rich performance metrics
* Migration scheduling
* Improved preview thumbnails

⸻

Explicitly Deferred

* Recursive folder migration
* Full Google Photos library browsing
* Duplicate detection
* Cloud deployment
* PostgreSQL
* Redis
* Multiple worker containers
* Mobile application
* Synchronization
* OneDrive
* Dropbox
* NAS
* Amazon Photos
* AI classification
* Face recognition

⸻

17. Phase Completion Checklist

Every phase must complete this checklist:

Implementation

* Approved scope implemented.
* No future-phase feature added.
* Business rules respected.
* Error handling implemented.
* Security reviewed.

Tests

* Unit tests pass.
* Integration tests pass.
* Relevant frontend tests pass.
* Relevant recovery tests pass.
* Docker test commands pass.

Documentation

* Related Markdown files reviewed.
* Changed decisions documented.
* Environment variables documented.
* API changes documented.
* Known limitations documented.

Docker

* Images build successfully.
* Services start successfully.
* Health checks pass.
* Volumes persist correctly.
* No secret is embedded in images.

Review

* Summary of changes produced.
* Test evidence produced.
* Known issues listed.
* Development stopped.
* Approval requested.

⸻

18. Change Control

Any new requirement discovered during implementation must be classified as:

Defect
Clarification
Current-phase requirement
Future-phase enhancement
Out-of-scope request

Rules:

* Defects may be fixed inside the current phase.
* Clarifications may update documentation.
* Current-phase requirements require explicit approval when they alter scope.
* Future enhancements must be added to the roadmap.
* Out-of-scope requests must not be implemented silently.

⸻

19. Technical Decision Control

When implementation reveals a conflict with documentation:

1. Stop the affected implementation.
2. Record the conflict.
3. Validate the official API or library behavior.
4. Propose alternatives.
5. Update the documentation after approval.
6. Continue only after the decision is clear.

Claude must not invent unsupported Google API capabilities.

⸻

20. Definition of MVP Complete

The MVP is complete when an authenticated user can:

Open the application
↓
Browse Google Drive
↓
Select one or more folders
↓
Drag folders to the migration area
↓
Run inventory
↓
Review Dry Run
↓
Confirm migration and cleanup
↓
Create Google Photos albums
↓
Upload supported media
↓
Persist upload confirmation
↓
Move originals to Drive Trash
↓
Retry failures safely
↓
Review history and reports

The workflow must survive:

* backend restart;
* worker restart;
* Docker restart;
* temporary network interruption;
* Google rate limiting;
* individual upload failure;
* individual cleanup failure.

⸻

21. Final Roadmap Decisions

Adopted

* Ten sequential implementation phases.
* Mandatory review between phases.
* Docker from Phase 0.
* Google API integration introduced gradually.
* Destructive cleanup introduced only after upload persistence is stable.
* Recovery implemented before final reporting.
* Documentation updated continuously.
* No all-at-once implementation.

Deferred

* Calendar estimates.
* Fixed delivery dates.
* Team allocation.
* Story point estimation.
* Sprint structure.
* Cloud release planning.
* Additional providers.
* Post-MVP commercial roadmap.

These items may be added later without changing the implementation sequence defined in this document.