# TASKS.md

# Google Drive → Google Photos Migrator

Project Status: 🟡 Phase 10 in progress (security fixes + documentation done; performance, backup/restore, E2E and live-API validation still pending)

Current Phase: Phase 10 - Hardening and MVP Release

---

# Overall Progress

| Phase | Status |
|---------|--------|
| Phase 0 - Project Foundation | ✅ Approved |
| Phase 1 - Authentication | ✅ Approved |
| Phase 2 - Google Drive Explorer | ✅ Approved |
| Phase 3 - Migration Draft & Inventory | ✅ Approved |
| Phase 4 - Dry Run | ✅ Approved |
| Phase 5 - Google Photos Album Creation | ✅ Approved |
| Phase 6 - Upload Pipeline | ✅ Approved |
| Phase 7 - Validation & Drive Cleanup | ✅ Approved |
| Phase 8 - Retry, Recovery and Cancellation | ✅ Approved |
| Phase 9 - Progress, History and Reports | ✅ Approved |
| Phase 10 - Hardening & MVP Release | 🟡 In Progress |

---

# Phase 0 — Project Foundation

Status: ✅ Approved

## Documentation

- [x] Product
- [x] Requirements
- [x] Architecture
- [x] Docker
- [x] Data Model
- [x] Flows
- [x] Roadmap
- [x] Tests
- [x] Google API
- [x] Coding Standards

## Repository

- [x] Initialize Git
- [x] Create README
- [x] Create CLAUDE.md
- [x] Create TASKS.md
- [x] Configure .gitignore
- [x] Create .env.example

## Backend

- [x] Create FastAPI project
- [x] Configure project structure
- [x] Configure dependency injection
- [x] Configure SQLAlchemy
- [x] Configure Alembic
- [x] Configure Settings
- [x] Health endpoint

## Frontend

- [x] Create React project
- [x] Configure Tailwind
- [x] Configure React Router
- [x] Configure TanStack Query
- [x] Configure Layout
- [x] Health page

## Worker

- [x] Worker module (`backend/app/worker/`, shares the backend image — DEC-031)
- [x] Worker bootstrap
- [x] Worker heartbeat (persisted to `workers` table — DEC-036)
- [x] Worker healthcheck command (reads heartbeat from SQLite — DEC-037)

## Database

- [x] SQLite configuration
- [x] Initial migration (creates `workers` table — DEC-036)
- [x] Alembic version tracking confirmed (`alembic_version`, no custom table — DEC-038)

## Docker

- [x] Docker Compose
- [x] Backend Dockerfile (reused by worker via `command:` override — DEC-031)
- [x] Frontend Dockerfile
- [x] Volumes
- [x] Networks
- [x] Healthchecks (including worker heartbeat check — DEC-037)

## Logging

- [x] Structured logging
- [x] Correlation ID

## Tests

- [x] Backend test structure (pytest, 11 tests: unit + integration)
- [x] Frontend test structure (Vitest + React Testing Library, 5 tests)
- [ ] Playwright (deferred — no critical user workflow exists yet to cover end-to-end)
- [ ] First CI validation (no CI pipeline file created yet — deferred, see Known Issues below)

## Acceptance

- [x] docker compose up works
- [x] Frontend starts
- [x] Backend starts
- [x] Worker starts
- [x] SQLite initializes
- [x] Health checks OK

---

# Phase 1 — Authentication

Status: ✅ Approved

- [x] Google OAuth (identity scopes only — openid/email/profile, DEC-042)
- [x] Session Management (opaque token + SHA-256 hash, DEC-044)
- [x] Cookie Authentication (httponly, samesite=lax; Secure deferred with HTTPS, 04-docker.md SS33)
- [x] Token Encryption (Fernet via `cryptography`, DEC-040)
- [x] Token Refresh (port + real/fake adapter implemented; no caller yet — first real
      call site arrives with Phase 2's Drive API usage)
- [x] Logout
- [x] Multi-user (isolated users/sessions/credentials, tested)
- [x] Authentication Tests (51 backend tests; Google OAuth mocked via FakeGoogleOAuthAdapter)

Acceptance

- [x] User login (validated with a fake Google adapter in tests, and with a real
      Google Cloud project + real account in Phase 2's manual validation)
- [x] Session restored (session cookie + /api/auth/session)
- [x] Logout
- [x] Refresh token implemented and wired to real callers (`GoogleAccessTokenService`,
      used by every Drive endpoint in Phase 2); expiry/refresh logic covered by 5
      unit tests against a fake adapter — an actual live-expired-token refresh has
      not yet been manually observed against real Google (would require waiting out
      a real token's ~1h lifetime)

---

# Phase 2 — Google Drive Explorer

Status: ✅ Approved

- [x] Google Drive API adapter (real + fake; full `drive` scope — DEC-019)
- [x] OAuth token refresh integration (`GoogleAccessTokenService`, 09-google-api.md §19)
- [x] Drive error normalization (DRIVE_PERMISSION_DENIED, DRIVE_FILE_NOT_FOUND,
      GOOGLE_RATE_LIMITED, DRIVE_REQUEST_FAILED, AUTH_REAUTHENTICATION_REQUIRED)
- [x] User ownership enforcement (per-user access token isolation, tested)
- [x] Pagination (pageToken/nextPageToken)
- [x] Backend tests (16 new: 5 unit + 11 integration; 69/69 backend tests passing)
- [x] Folder Browser (nested expand/collapse tree, `DriveFolderTree` + `DriveFolderNode` — DEC-046)
- [x] Folder Search (`DriveSearchPanel`, flat results, own pagination)
- [x] Breadcrumb navigation (`DriveBreadcrumb`, client-derived ancestor path — DEC-046)
- [x] Lazy Loading (each node fetches its own children only once expanded)
- [x] Multiple Selection (click / ctrl·cmd click / shift range — `driveSelection.ts`,
      unit-tested in isolation per CLAUDE.md Frontend Rules)
- [x] Drag-ready folder rows (native HTML5 `draggable`/`onDragStart`; react-dnd itself
      deferred to Phase 3, when an actual drop target exists)
- [x] Connect Google Drive prompt (`ConnectDrivePrompt`, shown when `driveConnected` is false)
- [x] Frontend tests (20 new: 12 unit for selection logic + 8 integration for the
      explorer; 32/32 frontend tests passing)
- [ ] Manual validation in a real browser against the user's live, fully-scoped
      Google account (see Known Issues — this requires the user, not just automated tests)

Note: the roadmap's "Folder list endpoint" and "Folder children endpoint"
(07-roadmap.md §6) were consolidated into a single `GET /api/drive/folders?parentId=`
endpoint (defaults to `root`) instead of two separate routes (DEC-045).

Acceptance

- [x] Browse folders (confirmed by the user in a real browser against their
      live Drive account)
- [x] Select folders (click, ctrl/cmd+click, shift range — automated tests)
- [x] Multiple folders (automated tests)
- [x] Drag folders (confirmed working end-to-end into the Phase 3 Photos Panel)

Backlog (deferred, not part of any approved phase yet)

- [ ] Show a file count next to each folder in the tree (e.g. "Trips (42)").
      Drive API v3 has no "count only" endpoint — getting a count means
      listing the folder's files (paginated), so doing this for every
      visible tree row would add real extra API calls just for browsing.
      If picked up later: count only on expand (not the whole tree at once),
      cache the result, and cap at one page with a "42+" style label instead
      of paginating purely to get an exact count. Raised by the user
      2026-07-19 while reviewing Phase 3 in the browser.

---

# Phase 3 — Migration Draft & Inventory

Status: ✅ Approved

- [x] Migration entity (full documented schema — DEC-047-adjacent, same
      full-schema-now approach as `workers` in Phase 0)
- [x] Folder entity (`migration_folders`, one row per selected Drive folder)
- [x] File entity (`migration_items`, one row per discovered file)
- [x] Job entity + `jobs` table (generic across every job_type; Phase 3 only
      writes `inventory_migration`); `workers.current_job_id` FK finalized
      (07-roadmap.md Phase 3 Database Deliverables)
- [x] Inventory Worker (real polling/claim/heartbeat/retry loop replacing
      the Phase 0 heartbeat-only placeholder; atomic conditional-UPDATE job
      claiming, 10-coding-standards.md SS13.2)
- [x] One inventory job per selected folder, not per migration (DEC-047)
- [x] MIME Validation (metadata-only classification: Drive-reported
      mimeType + extension + size + canDownload — no download/content-
      signature check, that is Phase 6's job; RAW formats routed to
      manual_review_required per documented ambiguity — DEC-049)
- [x] Unsupported Files (compatibility_status classification, persisted per item)
- [x] Counters (folder-level and migration-level, recomputed from
      migration_items/migration_folders — 05-modelo-dados.md SS26)
- [x] Persistence (incremental — committed after each Drive page,
      09-google-api.md SS26; idempotent upsert by (folder, drive_file_id)
      so retries/worker restarts never duplicate rows)
- [x] Drag and drop: Photos Panel drop target (native HTML5, no react-dnd —
      DEC-048), consuming the payload Phase 2's Drive Explorer rows produce
- [x] Migration draft creation (`POST /api/migrations`) + progress polling
      (`GET /api/migrations/{id}`, `useMigration` — no SSE until Phase 9,
      DEC-050)
- [x] Backend tests (56 new: unit — classification, retry policy, job
      repository incl. concurrent-claim, create-draft, inventory-folder,
      process-inventory-job incl. lease-loss scenarios — + integration API
      tests; 146/146 backend tests passing)
- [x] Frontend tests (9 new: PhotosPanel drop/error states, MigrationStatusView
      progress/results/failure/loading states; 51/51 frontend tests passing)
- [x] Manual validation in a real browser against the user's live Drive
      account (confirmed: dragged a real folder onto the Photos Panel,
      migration draft created, worker inventoried it, results displayed)

Acceptance

- [x] Inventory completed (automated: direct-children-only, pagination,
      idempotent re-run, multi-folder rollup to `ready_for_confirmation`;
      confirmed live against a real Drive folder)
- [x] Unsupported files listed (compatibility_status persisted per item,
      summarized in the results view)
- [x] Counters correct (folder and migration level, covered by tests)
- [x] Confirmed end-to-end in a real browser against real Drive data

---

# Phase 4 — Dry Run

Status: ✅ Approved

- [x] Dry Run API (`POST /api/migrations/{id}/dry-run`, `POST .../confirm`,
      `POST .../cancel`; reads only Phase 3's already-persisted inventory,
      no Drive/Photos call — roadmap Rule: "must not modify Google Drive/Photos")
- [x] Summary (planned album titles, per-folder supported/unsupported counts,
      warnings — extends the Phase 3 results view rather than duplicating it)
- [x] Estimated Upload Size (`total_bytes` rollup, already computed in Phase 3)
- [x] Album Preview (`plan_album_titles`: "Japan" → "Japan (2)" → "Japan (3)"
      per DEC-012/08-testes.md SS6; 500-char limit with suffix reservation
      per 09-google-api.md SS40; duplicate detection scoped to the current
      migration only, never the user's Photos library — DEC-051)
- [x] Confirmation Dialog (cleanup checkbox defaulting to the dry run's
      value, explicit per 05-modelo-dados.md SS21 Safety Rule; confirmation
      version validated — Rule 6, 08-testes.md SS7)
- [x] Cancel button, visible from `draft` through `ready_for_confirmation`,
      not just at the review step (DEC-052; Phase 8 handles cancellation
      once a migration is `confirmed`/executing)
- [x] Regression fix: a migration cancelled while a folder was still being
      inventoried is no longer overwritten back to `ready_for_confirmation`
      once that folder's job finishes (`InventoryFolderUseCase._maybe_finalize_migration`
      now re-checks the migration's live status first)
- [x] Backend tests (33 new: album naming incl. Unicode/truncation/edge
      cases, dry run generation, confirm incl. version-mismatch and
      no-dry-run-yet, cancel at every cancellable stage, the cancellation
      race regression test, API integration tests; 179/179 backend tests passing)
- [x] Frontend tests (7 new: auto-generates dry run, shows planned titles/
      warnings, confirms with current version + cleanup choice, shows
      confirmed/cancelled messages, cancel button visibility and click,
      Confirm button hidden when nothing is supported, Cancel/Start-a-new-
      migration button relationship below; 58/58 frontend tests passing)
- [x] UX refinement from initial manual browser check: the user found that
      (a) after clicking "Cancel migration" the Drop Folders zone would not
      accept a new drag, and (b) "Confirm migration" and "Start a new
      migration" had no defined relationship — a migration could be left
      dangling (neither confirmed nor cancelled) by jumping straight to
      "Start a new migration". Fixed in `MigrationStatusView.tsx`: Cancel's
      `onSuccess` now returns to the drop zone directly (fixes the drag
      bug); "Start a new migration" cancels the current migration first
      when it is still in a cancellable status, and only resets directly
      once the migration is already confirmed/cancelled/failed; "Confirm
      migration" is replaced by an explanatory message when
      `supportedFileCount` is 0, since there is nothing to confirm.
- [x] Manual validation in a real browser against the user's live Drive
      account (2026-07-19): dragged a real folder ("09-04 - festa - bali hai",
      49 files: 48 supported / 1 unsupported) onto the Photos Panel, dry run
      review showed correct planned album name, counts, warning for the
      unsupported file, and estimated size; user exercised Confirm, Cancel,
      and Start-a-new-migration and confirmed all three behave as expected

Acceptance

- [x] No external write (no Drive or Google Photos call anywhere in this
      phase's code paths — confirmed by test coverage using no live adapters,
      and by manual browser validation)
- [x] Confirmation required (execution — Phase 5+ — cannot begin without a
      `confirmed` migration; nothing in this phase creates execution jobs)

---

# Phase 5 — Google Photos Album Creation

Status: ✅ Approved

- [x] Google Photos connector (`GooglePhotosPort`, real `GooglePhotosAdapter` +
      `FakeGooglePhotosAdapter`, mirroring the Drive adapter pattern —
      09-google-api.md SS68.2): `create_album`, `list_app_created_albums`
- [x] Connect Photos OAuth flow (`GET /api/auth/google/connect-photos`,
      requesting `photoslibrary.appendonly` +
      `photoslibrary.readonly.appcreateddata` together; `photosConnected` in
      `GET /api/auth/session` — DEC-055)
- [x] `app_albums` table (Alembic migration, incl. the FK on
      `migration_folders.target_album_id` prepared without a constraint
      since Phase 3 — DEC-036-style precedent)
- [x] Confirming a migration now immediately queues execution: one
      `create_album` job per folder with a planned album (title locked in
      from the confirmed dry-run snapshot, DEC-054), migration moves
      `confirmed` → `queued` in the same call, superseding Phase 4's stub
      that stopped at `confirmed` (DEC-053)
- [x] Folder without supported media never gets a `create_album` job
      (`no_supported_media` status, roadmap Rule)
- [x] Album creation (`CreateAlbumUseCase` + `ProcessCreateAlbumJobUseCase`,
      mirroring `InventoryFolderUseCase`/`ProcessInventoryJobUseCase`'s
      job-lifecycle/business-logic split)
- [x] Duplicate album names: seeded both within one dry run (Phase 4,
      unchanged) and now also across past migrations, via existing
      `app_albums.source_drive_folder_name` values fed into
      `plan_album_titles` (DEC-051, now implemented)
- [x] Album persistence (`app_albums`, unique per user + Google Photos
      album ID; `migration_folders.target_album_id`/`target_album_title`
      linked on success)
- [x] Album creation retry: automatic only, via the existing job queue
      (`attempt_count`/backoff); reuses a persisted album id, and
      reconciles an ambiguous creation timeout by listing app-created
      albums and matching by planned title, skipping any candidate already
      locally linked to a different folder (09-google-api.md SS72). No
      user-facing "Retry" action yet — deferred to Phase 8 (DEC-056)
- [x] Managed album listing (`GET /api/albums`, `AlbumsPanel` — only
      albums this application created, never the user's whole library,
      09-google-api.md SS56)
- [x] Frontend: `ConnectPhotosPrompt` (gates the Confirm button in the dry
      run review and appears again in execution progress if Photos gets
      disconnected), `ExecutionProgress` (per-folder album status once
      `queued`/`running`), `AlbumsPanel` on the dashboard
- [x] Backend tests (37 new: `CreateAlbumUseCase` incl. timeout
      reconciliation and the "don't steal an already-claimed album" case,
      `ProcessCreateAlbumJobUseCase` job-lifecycle/retry/backoff, updated
      `ConfirmMigrationUseCase`/`GenerateDryRunUseCase` tests, albums API
      integration incl. cross-user isolation, Connect Photos session
      flow; 196/196 backend tests passing)
- [x] Frontend tests (9 new: Connect Photos gating in the dry-run review,
      execution progress display, `AlbumsPanel` states; 63/63 frontend
      tests passing)
- [x] Manual validation in a real browser against the user's live Google
      Photos account (2026-07-19): dragged a real folder into a migration,
      confirmed it, and confirmed the album was created — both in the
      dashboard's "Your Google Photos albums" panel and directly in the
      user's real Google Photos account (empty, as expected — upload is
      Phase 6). Surfaced and resolved one operational gap along the way
      (see Known Issues: Google Photos Library API had to be enabled in
      Google Cloud Console) and confirmed the automatic job-retry mechanism
      (DEC-056) recovered on its own once that was fixed, with no manual
      job intervention needed.

Acceptance

- [x] Album created (automated: `CreateAlbumUseCase` tests against the fake
      adapter; confirmed live against the user's real Google Photos account)
- [x] Duplicate names resolved (within one migration since Phase 4, and now
      across past migrations via `app_albums` seeding — DEC-051; confirmed
      live that two migrations of the same folder each still succeed, even
      when — as in this validation — both happened to plan the same
      unsuffixed title because neither album existed yet when either dry
      run was generated; this is expected best-effort behavior per
      09-google-api.md SS58, not a defect)

---

# Phase 6 — Upload Pipeline

Status: ✅ Approved (2026-07-19, after two rounds of real-account manual
validation and three defect fixes — see Known Issues)

- [x] Drive download (`GoogleDrivePort.download_file`, real adapter streams via
      `httpx.stream` + `alt=media`, real + fake adapters — 09-google-api.md
      SS31)
- [x] Temporary storage (`TemporaryStorageManager`: internal filenames are
      always `{migration_id}/{item_id}.tmp`, never the Drive-reported
      filename, so a malicious/unexpected name never reaches the
      filesystem path; `MAX_TEMP_STORAGE_GB` capacity check; deleted in a
      `finally` block after every attempt, success or failure — DEC-022)
- [x] Photos upload — both raw (`upload_bytes`) and resumable
      (`start_resumable_upload` + `upload_resumable_chunk`, chunked by
      `X-Goog-Upload-Chunk-Granularity`), switching at
      `PHOTOS_RESUMABLE_UPLOAD_THRESHOLD_MB`; resumable protocol verified
      against Google's official guide before implementation
      (09-google-api.md SS45.1) since the project doc only said "supports
      resumable uploads" without detail
- [x] Upload token (kept in worker memory only, never persisted — matches
      09-google-api.md SS44)
- [x] Media item creation (`create_media_item`, serialized per user via an
      in-process lock registry — DEC-059/09-google-api.md SS75); ambiguous
      failures go straight to `manual_action_required` with no
      reconciliation attempt, unlike albums (DEC-058)
- [x] Progress (`RecalculateUploadProgressUseCase` rolls item counts up to
      folder/migration counters, same recompute-not-trust-increments
      pattern as Phase 3's inventory rollup; per-file progress via a
      separate lazy-loaded `GET /api/migrations/{id}/folders/{folderId}/items`
      endpoint, never inlined on the main polling response)
- [x] Persistence (`google_photos_media_item_id`/`google_photos_product_url`
      persisted on success; item stops at `status = "uploaded"` — moving
      the Drive source to Trash is Phase 7's job, not this one's)
- [x] Worker concurrency: up to `UPLOAD_CONCURRENCY` jobs claimed and run
      concurrently via `asyncio.gather`, each on its own DB session
      (DEC-057) — the worker's single-job-at-a-time loop from Phases 3–5
      is now a bounded-concurrency batch loop
- [x] Checksum/size verification against Drive-reported metadata when
      available; absence of MD5 does not invalidate an otherwise-good
      download (09-google-api.md SS33)
- [x] Backend tests (37 new: `TemporaryStorageManager` incl. malicious-name
      safety and capacity limits, `ProcessMediaItemUseCase` incl. raw +
      resumable upload, checksum mismatch, the ambiguous-vs-certain media
      item failure distinction, idempotency, temp file cleanup on success
      and failure, the real-vs-internal album id regression, `on_checkpoint`
      firing; `ProcessMediaItemJobUseCase` job-lifecycle/retry/backoff;
      items API integration incl. cross-user isolation; worker
      batch-claiming concurrency bound; the media-item-count recompute
      regression; 225/225 backend tests passing)
- [x] Frontend tests (1 new: per-file "View files" expand/collapse backed
      by the lazy-loaded items endpoint; updated execution-progress
      messaging to reflect upload progress instead of album-creation
      progress; 64/64 frontend tests passing)
- [x] Manual validation in a real browser against the user's live Google
      Drive and Google Photos accounts — a first attempt (2026-07-19)
      surfaced two real defects (SQLite lock contention from long-held
      transactions, and `create_media_item` called with the wrong album
      id); a second attempt with a fresh migration, after fixing both,
      uploaded all 48 items correctly and the real Google Photos album
      matched, but the dashboard's album panel under-counted (24 instead
      of 48) due to a lost-update bug in the first fix's own
      `media_item_count` increment — see Known Issues. All three fixed,
      confirmed correct (48/48) after re-check; approved by the user.

Acceptance

- [x] Images uploaded (automated: `ProcessMediaItemUseCase` tests against
      fake adapters for both raw and resumable paths; pending live-account
      validation)
- [x] Videos uploaded (same code path as images — MIME type only changes
      which Photos endpoint validation branch applies; not yet exercised
      against a real video file live)
- [x] Media IDs persisted (`google_photos_media_item_id` verified in tests;
      confirmed by test coverage)

---

# Phase 7 — Validation & Drive Cleanup

Status: ✅ Approved (2026-07-19, after two rounds of real-account manual
validation — the second confirming DEC-065's source-folder cleanup
addition)

- [x] Audit trail (new `audit_events` table/entity/repository, append-only —
      DEC-061; wired for exactly the events the safety chain needs:
      `item_upload_started`/`item_media_created`/`item_confirmation_persisted`
      added additively to the already-approved Phase 6
      `ProcessMediaItemUseCase`, plus new `source_trashed`/
      `source_cleanup_failed` in the Phase 7 cleanup use cases)
- [x] Drive Trash operation (`GoogleDrivePort.trash_file`/`get_file_metadata`,
      verified against Google's official Drive API guide before
      implementation — 09-google-api.md SS34.1: `PATCH .../files/{id}` with
      `{"trashed": true}`, distinct from permanent `files.delete`)
- [x] Critical persistence transaction — the required order (media item
      created -> ID persisted -> audit event committed -> Drive source
      moved to Trash) is enforced by `ProcessMediaItemUseCase` committing
      `item_confirmation_persisted` right after `mark_uploaded`, and by
      `CleanupDriveItemUseCase` re-validating that event exists (plus
      `is_cleanup_enabled`, a persisted media item id) before ever calling
      Drive — never trusting the caller/job alone (09-google-api.md SS35)
- [x] Cleanup job (new `cleanup_drive_item` job type, queued by
      `ProcessMediaItemUseCase` right after a successful upload whenever
      `migration.is_cleanup_enabled`; skipped straight to `completed` when
      cleanup was not approved)
- [x] Cleanup retry — automatic only this phase (DEC-063, mirroring
      DEC-056): `ProcessCleanupDriveItemJobUseCase` reuses the existing
      job `attempt_count`/`max_attempts`/backoff mechanism; a manual retry
      action is Phase 8's job
- [x] Cleanup failure state (`uploaded_cleanup_failed`, set only once the
      job's own retries are exhausted — the upload itself is never
      repeated; `AppAlbum`/folder/migration counters already prove this
      via `SUCCESSFULLY_UPLOADED_ITEM_STATUSES`, DEC-064)
- [x] Cleanup reconciliation — an ambiguous (timeout/5xx) `trash_file`
      result is resolved via `get_file_metadata` (09-google-api.md SS36)
      before deciding retry vs. success; the Photos upload is never
      repeated either way
- [x] Explicit destructive-action confirmation enforcement — already
      captured at confirmation time since Phase 4/5
      (`Migration.is_cleanup_enabled`); this phase only ever acts on it,
      never assumes a default
- [x] Folder/migration completion — `RecalculateUploadProgressUseCase`
      extended to advance `MigrationFolder`/`Migration.status` to
      `completed`/`partially_completed` once every item finishes
      processing (recomputed from `migration_items`, never incremented —
      same SS26 rule already used for the upload counters)
- [x] Source folder cleanup (DEC-065, added after the first real-account
      validation round below found the selected Drive folder itself was
      left behind): new `cleanup_drive_folder` job, queued only when a
      folder reaches `completed` and cleanup is enabled; `trashed_at` only
      set once `CleanupDriveFolderUseCase` reconfirms the folder is
      genuinely empty via a fresh Drive listing taken immediately before
      the destructive call — never trusting the folder's own `completed`
      status alone, since that only reflects this application's own
      records, not what may have been added to Drive since, or what a
      never-inventoried subfolder might still contain
- [x] Frontend — cleanup/completion status labels
      (`trashing_source`/`completed`/`uploaded_cleanup_failed`,
      `partially_completed`), a terminal-state execution summary (the
      migration view no longer goes blank once `queued`/`running` ends),
      a `cleanupFailedCount` warning banner, and a clear destructive-action
      notice next to the cleanup checkbox before confirmation
- [x] Backend tests (46 new: `CleanupDriveItemUseCase` incl. the SS35
      precondition checks, ambiguous-result reconciliation both ways,
      permission-denied/not-found propagation, idempotency;
      `ProcessCleanupDriveItemJobUseCase` job-lifecycle/retry/backoff/
      exhaustion incl. the `source_cleanup_failed` audit event and
      `on_checkpoint` firing; dedicated `RecalculateUploadProgressUseCase`
      coverage for folder/migration terminal-status transitions, the
      completed-file-count-doesn't-regress regression, and the new
      folder-cleanup-job queueing gate; `CleanupDriveFolderUseCase` incl.
      both safety-check-fails-open cases (leftover file, leftover
      subfolder), idempotency, ambiguous-result reconciliation;
      `ProcessCleanupDriveFolderJobUseCase` job-lifecycle/exhaustion;
      `ProcessMediaItemUseCase` extended for the audit-event wiring and
      the cleanup-enabled/disabled branch; 265/265 backend tests passing)
- [x] Frontend tests (3 new: destructive-action warning visibility,
      completed and partially-completed terminal messaging incl. the
      `cleanupFailedCount` banner; 67/67 frontend tests passing — no
      frontend surface for folder-level trash status yet, see Suggestions)
- [x] Manual validation in a real browser against the user's live Google
      Drive and Google Photos accounts — two rounds (2026-07-19). The
      first confirmed files and the album/photos migrated correctly to
      Google Photos, but surfaced the folder-left-behind gap closed by
      DEC-065; the second, on a fresh migration, confirmed the selected
      Drive folder itself now also moves to Trash. Approved by the user.

Acceptance

- [x] No cleanup before validation (enforced by
      `CleanupDriveItemUseCase`'s own precondition re-check, not just by
      caller discipline — regression-tested)
- [x] Drive Trash working against the fake adapter (automated) and against
      the user's real account for both files/album and the source folder
      (DEC-065), confirmed on a second real-account validation round

---

# Phase 8 — Retry, Recovery and Cancellation

Status: ✅ Approved (2026-07-20, after real-account manual validation of
retry at all three levels and cancellation during a real upload)

- [x] Foundational bugfix (DEC-066, found while designing retry, not a new
      feature): `job_repository.py`'s terminal-status set now includes
      `"failed"` — previously a permanently exhausted job stayed eligible
      for `claim_next` forever (its lease is always cleared on failure,
      terminal or not), silently defeating `max_attempts`. Also
      `MigrationItem.mark_failed()` now sets `is_retryable=True` (FR-016
      requires ordinary failures be retryable; `manual_action_required`
      alone keeps `is_retryable=False`, per its own ambiguity risk)
- [x] Retry file/folder/migration (FR-016, 08-testes.md SS22) —
      `RetryMigrationItemUseCase` (single source of truth for eligibility
      and job-type decisions), `RetryMigrationFolderUseCase` (delegates
      per eligible item; retries album creation itself, reusing the
      already-known title, when the album never got created),
      `RetryMigrationUseCase` (delegates per eligible folder). Always
      creates a brand-new `Job` row rather than reviving the old
      terminal one, preserving retry history (FR-017, BR-009).
      `uploaded_cleanup_failed` items are never reset to `ready` — only
      the cleanup step repeats (05-modelo-dados.md SS15)
- [x] Manual action retry (DEC-068, per the user's explicit choice):
      `manual_action_required` items are retryable through the same
      endpoint, but the frontend's manual action panel requires an
      explicit "Retry anyway" click behind a disclosed duplicate-media
      risk message first — there is no correlation-search API to safely
      auto-resolve the Critical Ambiguity Window (DEC-058)
- [x] Cancellation during execution (DEC-067, 06-fluxos.md SS22): a
      `queued`/`running` migration now requests cancellation
      (`cancellation_requested`) instead of being rejected outright;
      `claim_next` stops claiming any job (old or newly queued) for that
      migration immediately, while whatever is already `leased`/`running`
      finishes its current atomic step; finalizes to the real terminal
      `cancelled` once nothing is left in flight — checked immediately in
      `CancelMigrationUseCase` and again after every job the worker
      finishes (`worker/main.py::_finalize_cancellation_if_idle`)
- [x] Worker/Docker restart recovery — investigated rather than rebuilt:
      already fully covered by the pre-existing lease-expiration reclaim
      mechanism (`claim_next`) plus every use case already being
      re-entrant regardless of an item/folder's current status
      (Phases 6-7's `on_checkpoint` design); confirmed against
      08-testes.md SS24's own description of this recovery path
- [x] Reconciliation jobs — deliberately not built this phase (DEC-069):
      no concrete gap was found that lease-expiration recovery doesn't
      already cover; the documented `reconcile_migration` job type stays
      unimplemented pending a real case that needs it
- [x] Audit events: `item_retry_requested`, `folder_retry_requested`,
      `migration_retry_requested`, `migration_cancel_requested` (the last
      was already documented since Phase 0 but never actually emitted
      until now)
- [x] Frontend — retry buttons on migration/folder rows and inline on
      eligible files; a manual action review step for
      `manual_action_required` items with the disclosed risk message;
      "Cancel migration" now also shows (as "Cancelling…", disabled) once
      `queued`/`running`/`cancellation_requested`
- [x] Backend tests (36 new: job-repository regression for the
      exhausted-job reclaim bug and the new migration-cancellation
      exclusion/in-flight-check methods; `RetryMigrationItemUseCase`/
      `RetryMigrationFolderUseCase`/`RetryMigrationUseCase` incl.
      eligibility rules, album-creation-retry, reopening terminal
      folders/migrations, ownership isolation; `CancelMigrationUseCase`'s
      new request/finalize paths incl. the audit event;
      `_finalize_cancellation_if_idle` incl. the still-in-flight case;
      integration tests for all three new retry endpoints; 301/301
      backend tests passing)
- [x] Frontend tests (5 new: cancellation-in-progress messaging, the
      three retry-button flows, the manual-action risk-disclosure flow;
      67/67 -> 72/72 frontend tests passing)
- [x] Manual validation in a real browser against the user's live Google
      Drive and Google Photos accounts (2026-07-20) — confirmed retry at
      all three levels and cancellation during a real upload. Approved by
      the user.

Acceptance

- [x] Retry works (automated against fake adapters at all three levels;
      confirmed against real accounts)
- [x] Recovery works (already covered by the pre-existing lease mechanism,
      confirmed rather than rebuilt — see DEC-069)
- [x] Cancellation works (automated, incl. the in-flight-job case;
      confirmed against a real upload in progress)

---

# Phase 9 — Dashboard & Reports

Status: ✅ Approved (2026-07-20)

- [x] Server-Sent Events deliberately deferred (DEC-070, per the user's
      explicit choice) — every Phase 9 read (history, review items, audit
      timeline, exports, dashboard, worker health) is plain paginated REST,
      same polling model as Phases 3-8
- [x] Migration history (FR-017): `MigrationRepository.list_by_user_id`
      (newest-first, paginated) + `ListMigrationsUseCase` +
      `GET /api/migrations`; frontend `MigrationHistoryPage` at the new
      `/migrations` route, linking each row to `/migrations/:id`
- [x] Migration details: new `MigrationDetailPage` at `/migrations/:id`
      (React Router now actually used beyond `/` and `/login`) renders the
      existing `MigrationStatusView` plus the new review/export/audit
      panels below it — `PhotosPanel`'s own inline just-created view is
      left as-is (already proven, lower regression risk than rewriting it)
- [x] Error panel / Unsupported file panel:
      `MigrationItemRepository.list_by_migration_id_and_statuses` (cross-folder
      join, paginated) + `GetMigrationReviewItemsUseCase` +
      `GET /api/migrations/{id}/review-items?kind=errors|unsupported`;
      frontend `ReviewItemsPanel`
- [x] Audit timeline: `AuditEventRepository.list_by_migration_id` (newest
      first, paginated) + `GetAuditTimelineUseCase` +
      `GET /api/migrations/{id}/audit-timeline`; frontend
      `AuditTimelinePanel`
- [x] CSV exports (DEC-071) — five types (`unsupported_files_csv`,
      `failed_items_csv`, `manual_actions_csv`, `migration_summary_csv`,
      `audit_summary_csv`): new `exports` table/model/entity/repository;
      `RequestExportUseCase` (creates a `pending` row + queues
      `generate_export`), `GenerateExportUseCase` (worker-side CSV
      generation via `app/application/services/csv_export.py`, which
      neutralizes every cell against CSV injection per 08-testes.md SS28 —
      `=`/`+`/`-`/`@` prefixes get a leading `'`), `ExpireExportUseCase`
      (idempotent; deletes the file, marks `expired`); self-scheduling
      expiry — `GenerateExportUseCase` queues its own `expire_export` job
      with `available_at = expires_at`, no separate cleanup scheduler
      component; `ProcessGenerateExportJobUseCase`/
      `ProcessExpireExportJobUseCase` wired into the worker;
      `GET/POST /api/migrations/{id}/exports`,
      `GET /api/migrations/{id}/exports/{exportId}/download` (ownership
      validated before download, per 05-modelo-dados.md SS20); frontend
      `ExportsPanel` (request buttons + status + download link, polling
      while any export is `pending`/`generating`)
- [x] Dashboard summary: `MigrationRepository.get_dashboard_totals_for_user`
      (single aggregate query over the roll-up columns, never
      re-derived from `migration_items`) + `GetDashboardSummaryUseCase` +
      `GET /api/dashboard/summary`; frontend `DashboardSummaryCards` on
      `DashboardPage`
- [x] Worker status: new read-only `Worker` domain entity +
      `WorkerRepository`/`SqlAlchemyWorkerRepository` (writes stay on the
      existing raw `WorkerModel` access in `app/worker/heartbeat.py`,
      unchanged since Phase 0/DEC-036) + `GetWorkerHealthUseCase` (same
      staleness threshold as the Docker healthcheck, DEC-037) +
      `GET /api/workers`; frontend `WorkerHealthBadge` in the app header
- [x] Backend tests (57 new: `list_migrations`, `get_migration_review_items`,
      `get_audit_timeline`, `request_export`, `generate_export` (all 5 CSV
      types + the CSV-injection-neutralization case), `expire_export`,
      `process_generate_export_job`, `process_expire_export_job`,
      `list_exports`, `get_export_for_download`, `get_dashboard_summary`,
      `get_worker_health`, plus integration tests for every new endpoint;
      369/369 backend tests passing)
- [x] Frontend tests (28 new: `MigrationHistoryPage`, `MigrationDetailPage`
      (routed, with `useParams`), `ReviewItemsPanel`, `AuditTimelinePanel`,
      `ExportsPanel`, `DashboardSummaryCards`, `WorkerHealthBadge`, plus
      URL-building unit tests for the new API client functions; 72/72 ->
      100/100 frontend tests passing)
- [x] Manual validation and user approval (2026-07-20): "Validado."

Acceptance

- [x] History available (`/migrations` list + `/migrations/:id` detail,
      both backed by real paginated endpoints)
- [x] CSV generated (all 5 types, worker-generated, injection-neutralized,
      user-isolated, self-expiring)
- [x] Confirmed against a real account

---

# Phase 10 — Hardening & MVP

Status: 🟡 In progress — security fixes + documentation pass done
(2026-07-20); backup/restore, Playwright E2E and dedicated live-API/
performance validation intentionally not started this pass (user chose to
scope this session to security + documentation first)

## Security

- [x] Security review — full audit against 07-roadmap.md Phase 10's
      Security Review and Reliability Review checklists (20 items): 18
      PASS with direct code/test evidence, 2 PARTIAL (log redaction was
      convention-only; HTTP-level rate-limit handling doesn't honor
      `Retry-After` and has 3 dead settings)
- [x] Dependency scan — `npm audit` (frontend): 0 vulnerabilities.
      `pip-audit` (backend, run ephemerally, not added as a project
      dependency): found `cryptography` 43.0.3 (6 known CVEs — the library
      encrypting OAuth tokens at rest) and `pytest` 8.4.2 (1 known CVE)
      both blocked from patching by their own version ceilings. Fixed:
      `cryptography` bumped to `>=48.0.1,<49.0`, `pytest` to
      `>=9.0.3,<10.0` — re-ran `pip-audit`: "No known vulnerabilities
      found." Full backend suite re-verified green after both bumps (no
      breaking API changes hit — `TokenEncryptionService` only uses the
      stable, unchanged `Fernet` class)
- [x] Secret scan — repo-wide grep for hardcoded secret patterns (API
      keys, OAuth token prefixes, PEM headers): no hits outside test
      fixtures/placeholders. `.env` confirmed untracked; `.env.example`
      only has placeholders
- [x] Log redaction — was convention-only (no enforced filter); added a
      defense-in-depth redaction pass in `JSONFormatter` matching
      well-known secret shapes (Google OAuth token prefixes, `Bearer
      <token>`, `access_token=`/`client_secret=`/etc. query params) across
      every string value in the payload, including the exception
      traceback — 7 new regression tests
- [x] HTTP-level Google API retry (`GOOGLE_MAX_RETRIES` etc., DEC-039) —
      found to be dead/unread configuration during the audit. Deliberately
      **not implemented** this pass rather than rushed: `GooglePhotosAdapter
      .create_media_item` must never be transparently auto-retried
      (DEC-058's Critical Ambiguity Window — a blind retry there risks a
      duplicate media item with no reconciliation API to detect it), so a
      safe implementation needs a per-endpoint idempotency review this
      hardening pass did not have scope for. Documented as DEC-072
      (Pending) rather than silently removing the settings or silently
      leaving the gap undocumented

## Documentation

- [x] README.md rewritten to reflect the actual current feature set,
      tech stack, Google Cloud setup steps and project status (was still
      describing "Fase 0 — Nenhuma integração... existe ainda")
- [x] `docs/09-google-api.md` — added a new §90.1 "Real Google API
      Validation Log" formalizing every real-account finding already made
      ad-hoc across Phases 5-9 (the Photos API enablement gotcha, the two
      real upload bugs and the counter-regression bug found during Phase 6
      validation, the folder-not-trashed gap from Phase 7/DEC-065, retry/
      cancellation confirmed in Phase 8) per 08-testes.md §33's
      requirement; added an "Implementation status (DEC-072)" note next
      to the retry settings
- [x] `docs/02-requisitos.md` — FR-019 (CSV Export) and FR-020 (Dashboard)
      reconciled with what was actually built and approved in Phase 9
      (5 canonical export types per 05-modelo-dados.md §20; the dashboard
      summary's actual 6 metrics, not the richer Drive/Photos breakdown
      originally sketched)
- [x] `docs/03-arquitetura.md` / `docs/04-docker.md` — the `REST / SSE`
      architecture diagrams and §15 "Event Flow" corrected to note SSE was
      deferred (DEC-070); §12 "Domain Modules" updated to include Exports
      and Dashboard/Audit, which Phase 9 added
- [x] `docs/06-fluxos.md` — Progress Update Workflow corrected (no SSE);
      Export Workflow updated to all 5 types plus the self-scheduling
      expiry design (DEC-071); Cleanup Workflow gained a §18.1 for
      folder-level trashing (DEC-065); Retry Workflow gained a §19.1 for
      the manual-action disclosed-risk path (DEC-068); Audit Workflow's
      example event list replaced with the actual wired `event_type`
      values (DEC-061 scoped this deliberately); added §26.1/§26.2 for
      the Phase 9 history/review-panel and dashboard/worker-status flows,
      which had no workflow documentation at all before this pass

## Reliability — found and fixed live (unplanned, 2026-07-20)

- [x] Worker crash-recovery safety net (DEC-073) — while validating this
      phase's other work, the user's own real two-folder migration
      surfaced a genuine bug: concurrent `inventory_migration` jobs hit
      real SQLite writer contention exceeding `busy_timeout`, and the
      resulting raw `OperationalError` was uncaught, crashing the entire
      worker process repeatedly (the new worker-health badge correctly
      showed "Worker issue" — its first real-world save). Fixed by
      wrapping every job's dispatch in `_run_one` with a recovery handler
      that treats any unexpected exception as an ordinary retryable job
      failure instead of a process crash. 2 new regression tests
      (`test_worker_crash_recovery.py`); the user's live migration
      recovered automatically once the fix was deployed (63/63 files
      inventoried correctly across both folders, reached
      `ready_for_confirmation`)
- [x] Cross-folder Error panel retry UX (DEC-074) — while using the app
      further, the user hit a real `manual_action_required` item
      (Google Photos `409` from `create_media_item`) surfaced in the
      Phase 9 Error panel and found no way to retry it — that panel had
      been built read-only. Fixed by exporting `ItemRow` (the same
      retry/disclosed-risk component the per-folder file list already
      uses) and reusing it in `ReviewItemsPanel` instead of a second,
      parallel read-only rendering; `ItemRow` also now always shows the
      error message for ordinary failures, not just `manual_action_required`.
      `useRetryMigrationItem` now invalidates both review-item query kinds
      so a retried item disappears from the Error panel without a manual
      refresh. Frontend tests: `ReviewItemsPanel.test.tsx` grew from 3 to
      5 (added retry + disclosed-risk-confirmation cases); 102/102
      frontend tests passing
- [x] Per-folder file list 200-item hard cap (DEC-075) — the user's
      280-file real folder ("2004-09-17 - niver eduarda - der") silently
      showed only its first 200 files in "View files," with no way to see
      the rest (Phase 6's `useMigrationItems` always requested a fixed
      `{ limit: 200 }`, even though the backend endpoint already supports
      pagination). Fixed with a "Load more files" button that re-requests
      a larger page (200 → 400 → 600 → ...) whenever a full page comes
      back, reusing the same "a full page came back, so there may be
      more" heuristic already used for Drive folder browsing elsewhere in
      this app. New regression test in `MigrationStatusView.test.tsx`;
      103/103 frontend tests passing
- [x] Drive folder/file listing had no defined order (DEC-076) — the user
      reported a year's worth of dated Drive folders showing in no
      discernible order while browsing. `files.list` requests now send
      `orderBy=name_natural` (a documented Drive API v3 value, sorts
      alphabetically but compares numeric substrings by value — friendlier
      for date-prefixed folder names than plain `name`); the fake adapter
      now sorts to match, so tests exercise the same contract. New
      regression test in `test_drive_folders.py`; 379/379 backend tests
      passing

## Not started this pass

- [ ] Performance review (large folders/files, concurrency, SQLite
      contention) — no dedicated load testing done yet
- [ ] Backup and restore (`make backup`/`make restore`) — documented in
      `04-docker.md` §26 as an "expected future command" but never
      implemented; still a real gap
- [ ] End-to-End tests (Playwright) — adopted as a testing decision
      (`08-testes.md` §56) but zero implementation exists; a large,
      separately-scoped addition (new framework, fake-Google E2E
      environment, 8 documented core scenarios)
- [ ] Dedicated live Google API validation session against a fresh test
      account (separate from the ad-hoc validation already logged in
      `09-google-api.md` §90.1)
- [ ] Release checklist / MVP approval / `v1.0.0` tag

---

# Known Decisions

## Confirmed

- [x] Docker First
- [x] SQLite
- [x] FastAPI
- [x] React
- [x] Worker
- [x] Local execution
- [x] Dry Run
- [x] Move source to Drive Trash
- [x] Ignore subfolders
- [x] Multiple folder selection
- [x] Full `drive` scope over `drive.file` (empirically validated against a real
      account — POC showed `drive.file` has no visibility into pre-existing
      folders; DEC-019 accepted)
- [x] Google Picker not adopted — full custom explorer chosen instead (DEC-029 rejected)

## Pending Validation

- [ ] Album duplicate strategy with live API
- [ ] Upload concurrency tuning
- [ ] Album creation timeout reconciliation (09-google-api.md SS72) against
      a real, slow/unreliable network condition — only exercised against the
      fake adapter so far
- [ ] Resumable upload against a real large file (verified protocol details
      in 09-google-api.md SS45.1, but the chunked flow has only been
      exercised against the fake Photos adapter so far)
- [ ] Real-world `UPLOAD_CONCURRENCY` tuning against actual Drive/Photos
      rate limits (DEC-057 implements the mechanism; the default of 2 has
      not been load-tested)

---

# Known Issues

- Found live during Phase 10 hardening (2026-07-20), via the user's own real
  migration of two Google Drive folders: concurrent `inventory_migration`
  jobs (`UPLOAD_CONCURRENCY=2`) occasionally hit genuine SQLite
  writer-vs-writer contention exceeding `busy_timeout` (5s), raising a raw
  `sqlite3.OperationalError("database is locked")` that nothing caught —
  crashing the entire worker process repeatedly (visible to the user as
  the migration stuck at "0 of 2 done" and the worker-health badge showing
  "Worker issue"). Fixed (DEC-073): `_run_one` now catches any unexpected
  exception and recovers the single affected job as a normal retry/failure
  instead of crashing the whole process. The underlying SQLite write
  contention itself is not "fixed" (a real constraint of file-based SQLite
  under concurrent writers) — only the worker's failure to handle it
  gracefully. The user's live migration recovered on its own once the fix
  was deployed, reaching `ready_for_confirmation` with 63/63 files
  inventoried correctly across both folders.
- `GoogleAccessTokenService`'s refresh path is covered by unit tests against a
  fake adapter, and is now wired to every real Drive endpoint (folder browsing
  and inventory alike), but an actual live-expired-token refresh has not been
  manually observed against real Google (would require waiting out a real
  token's ~1h lifetime).
- RAW photo formats (cr2, nef, arw, dng, orf, raf, rw2, cr3) are classified as
  `manual_review_required` rather than `supported_photo`, since
  09-google-api.md only documents "Some RAW formats" without an exhaustive
  list (DEC-049). Not a bug — a deliberate, documented conservative choice.
- The Google Photos Library API must be individually enabled in Google Cloud
  Console (APIs & Services), separately from OAuth scope consent
  (09-google-api.md SS4 step 2). During Phase 5's manual validation, the
  correct scopes were already granted to the stored OAuth credential, but
  every Photos API call still failed with `403 Forbidden` until this project
  setting was turned on — an easy thing to miss since Drive calls keep
  working fine without it. Once enabled, the already-queued/retry-scheduled
  `create_album` jobs succeeded automatically on their next scheduled retry
  with no manual intervention, confirming DEC-056's automatic-retry design
  works as intended.
- The worker process does not hot-reload: it is a long-running Python
  process (`python -m app.worker.main`), not a dev server with file
  watching. After changing worker-related code (new job types, new use
  cases, new imports), `docker compose restart worker` is required before
  the new code takes effect — this was hit during Phase 5's manual
  validation (the worker kept logging `unknown_job_type` for `create_album`
  jobs until restarted). The backend (FastAPI/uvicorn) picks up changes
  automatically in dev mode; the worker does not.
- Once every eligible item finishes uploading, the migration stays in
  `running` with nothing further happening — Drive cleanup (moving
  originals to Trash) is Phase 7's job, not this one's, regardless of
  whether the user enabled cleanup. This is an accepted, temporary
  consequence of incremental delivery, not a bug — the frontend's
  `ExecutionProgress` shows "Upload complete. Moving originals to Google
  Drive Trash arrives in a later phase." once every item is done.
- `workers.current_job_id` can only ever reflect one of the concurrently
  running jobs now that the worker processes up to `UPLOAD_CONCURRENCY`
  jobs at once (DEC-057) — a known, accepted reporting imprecision on a
  column nothing else depends on for correctness.
- Media item creation ambiguity (a failure at or after `create_media_item`)
  has only been exercised against the fake Photos adapter's simulated
  timeout, never a real uncertain network condition against live Google
  Photos. The `manual_action_required` outcome and its distinction from a
  certain, retryable failure (DEC-058) are covered by automated tests, but
  the real API's actual behavior in this exact window is unconfirmed.
- Three defects surfaced during Phase 6's first two rounds of real-account
  manual validation and were fixed before re-validating (07-roadmap.md
  Change Control: defects are fixed inside the current phase):
  - Real migration creation failed with `sqlite3.OperationalError:
    database is locked`. Root cause: `ProcessCreateAlbumJobUseCase`/
    `ProcessMediaItemJobUseCase` held one uncommitted SQLite write
    transaction open across their *entire* Drive/Photos network work
    (several real round-trips), which — combined with Phase 6's new
    worker concurrency (DEC-057) — meant two concurrent jobs, or a job and
    an unrelated backend request, would contend for SQLite's single
    write lock for far longer than `busy_timeout` (5s). Fixed by adding an
    `on_checkpoint` hook (mirroring `InventoryFolderUseCase`'s `on_progress`
    from Phase 3), wired to `session.commit()`, called right after marking
    a job running and after each subsequent state transition — releasing
    the lock in small increments instead of holding it for the whole job.
    Regression-tested (`test_on_checkpoint_fires_after_marking_running_
    and_after_each_state_transition`, `test_on_checkpoint_fires_after_
    marking_running_and_before_the_photos_call`).
  - Every real `create_media_item` call failed with a genuine
    `400 Bad Request`. Root cause: `ProcessMediaItemUseCase` passed
    `folder.target_album_id` (our own internal `app_albums.id`) directly
    as Google's `albumId`, instead of resolving it to
    `AppAlbum.google_photos_album_id` first. The fake Photos adapter never
    validated `album_id`, so no test caught this — the fake now rejects an
    unrecognized `album_id` (mirroring Google's real rejection), and a
    dedicated regression test
    (`test_creates_the_media_item_using_the_real_google_photos_album_id`)
    asserts the real Google id is used, not the internal one. Also found
    while investigating: `AppAlbum.media_item_count` was never
    incremented on a successful upload (always showed 0 in the dashboard's
    albums panel regardless of real upload success) — fixed by adding
    `AppAlbum.record_media_item_added()`.
  - A second real-account validation (a fresh migration, after the two
    fixes above) uploaded all 48 items correctly and the album appeared
    in Google Photos with all 48 items, but the dashboard's "Your Google
    Photos albums" panel showed only 24. Root cause: the
    `record_media_item_added()` fix above was itself an in-place
    `self.media_item_count += 1`, which directly violates this project's
    own documented rule that upload counters are derived data, recomputed
    from `migration_items` rather than incrementally trusted
    (05-modelo-dados.md SS26, already followed correctly by
    `RecalculateUploadProgressUseCase` for folder/migration counters).
    Under Phase 6's worker concurrency (DEC-057), two `process_media_item`
    jobs for the same album run in separate DB sessions; each read the
    same stale count and wrote back the same `+1`, permanently losing
    updates. Fixed by replacing it with `AppAlbum.apply_media_item_count()`,
    which sets the count from the folder's just-recomputed
    `completed_file_count` instead of incrementing — self-healing on every
    subsequent item the same way the folder/migration counters already
    are. The already-corrupted `media_item_count` value for the affected
    album was repaired directly in the database (recomputed from its
    folder's `completed_file_count`, 24 → 48) since it does not self-heal
    once no more items are queued for that folder. Regression-tested
    (`test_media_item_count_reflects_all_uploaded_items_in_the_folder`).
  - All three were caught only by real-account manual testing, not the
    fake-adapter test suite that gated approval so far — a reminder that
    "all automated tests pass" does not substitute for the live validation
    step this project's workflow already requires before approving a
    phase.
- Phase 7's first real-account manual validation (2026-07-19) confirmed
  files and the album/photos migrated correctly to Google Photos, but the
  selected Drive folder itself remained in Drive after all its files were
  moved to Trash. This was not a defect against the originally documented
  Phase 7 scope (05-modelo-dados.md never modeled folder-level trashing —
  confirmed by a documentation check before touching any code, per
  07-roadmap.md SS18 Change Control), but a genuine gap the user asked to
  close. Implemented as an addition (DEC-065): the folder is now also
  moved to Trash, but only once it reaches `status == "completed"` *and* a
  fresh Drive listing taken immediately before the destructive call
  confirms it is still genuinely empty of both files and subfolders —
  anything else (a file added after confirmation, or a subfolder Phase 3's
  inventory never even looks at) leaves the folder untouched rather than
  risk silently trashing content the user was told would remain in Drive
  (09-google-api.md SS82 "Unsupported files remain in Google Drive").
  Regression-tested including both safety-check-fails-open cases.
- While planning Phase 8's retry mechanism (2026-07-20), found that
  `job_repository.py`'s terminal-status set never included `"failed"` —
  since `Job.record_failure()` always clears `lease_expires_at`
  regardless of whether the job is being scheduled for retry or has
  truly exhausted `max_attempts`, a permanently-failed job stayed
  eligible for `claim_next` and would have been silently reclaimed and
  reprocessed forever on the next poll, defeating `max_attempts`
  entirely. Never manifested in practice or in any prior test, since
  nothing had previously called `claim_next` again after a job's natural
  exhaustion. Fixed (DEC-066) and regression-tested
  (`test_claim_next_never_claims_a_terminal_job` parametrized to include
  `"failed"`).

---

# Next Action

➡️ Phase 9 (Progress, History and Reports) was validated against a real
browser by the user and approved ("Validado.") on 2026-07-20.

➡️ Phase 10 (Hardening and MVP Release) is now in progress. The user chose
to scope this first pass to security fixes and documentation only (not
backup/restore, not Playwright E2E, not a dedicated performance/live-API
session — see the "Prioridade" question asked at the start of this phase).
Completed this pass: a full 20-item security/reliability audit against
07-roadmap.md's checklists (18 PASS, 2 fixed — see Phase 10 section
above); `cryptography` and `pytest` bumped past 7 known CVEs found via
`pip-audit`; a defense-in-depth log-redaction filter added; the dead
`GOOGLE_MAX_RETRIES`-family settings investigated and deliberately left
unimplemented rather than risk reintroducing the duplicate-media bug
DEC-058 already fixed once (documented as DEC-072); README.md rewritten;
`09-google-api.md` gained a formal Real Google API Validation Log (§90.1)
covering every real-account finding from Phases 5-9; `02-requisitos.md`,
`03-arquitetura.md`, `04-docker.md` and `06-fluxos.md` all had stale/
inaccurate SSE, export, cleanup, retry and audit-event content corrected
against what was actually built. While validating this pass, the user's
own real two-folder migration hit a genuine live bug — the worker crashed
repeatedly under real SQLite writer contention between two concurrent
`inventory_migration` jobs, visible as "Worker issue" on the new Phase 9
health badge and the migration stuck at "0 of 2 done." Diagnosed and fixed
live (DEC-073): the worker now recovers any unexpected exception as an
ordinary job retry instead of crashing the whole process. Deployed;
the user's migration recovered on its own and reached
`ready_for_confirmation` with 63/63 files inventoried correctly. Later in
the same migration, the user also hit a real `manual_action_required`
item with no way to retry it from the Phase 9 Error panel (built
read-only) — fixed live (DEC-074) by reusing the per-folder file list's
retry/disclosed-risk `ItemRow` component there instead of a second,
parallel read-only rendering. The same real migration also surfaced a
third gap: a 280-file folder silently capped at 200 files shown in "View
files," with no way to reach the rest — fixed live (DEC-075) with a "Load
more files" button. A fourth, separate report — Drive folders browsing
in no discernible order — was fixed with `orderBy=name_natural` on every
Drive listing call (DEC-076). 379/379 backend tests and 103/103 frontend
tests pass, plus lint/format/typecheck/build, all inside Docker.

Still open for a future Phase 10 pass (not started, by the user's own
scoping choice, not an oversight): performance/load testing, `make
backup`/`make restore`, the Playwright E2E suite, a dedicated live Google
API validation session, and the final release checklist/`v1.0.0` tag.

No other phase may start before Phase 10 is fully validated and approved
— but Phase 10 itself may continue across multiple sessions given its
scope, per the user's own sequencing choice.