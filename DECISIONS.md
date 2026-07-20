# DECISIONS.md

# Google Drive → Google Photos Migrator

This document records every important technical and product decision made during the project.

Its purpose is to preserve the reasoning behind decisions and avoid revisiting previously approved topics.

Whenever a significant decision changes, this document must be updated.

---

# Status Legend

| Status | Meaning |
|----------|---------|
| ✅ Accepted | Approved and adopted |
| 🟡 Pending | Under evaluation |
| ❌ Rejected | Explicitly rejected |
| 🔄 Superseded | Replaced by another decision |

---

# DEC-001

## Title

Documentation First

## Status

✅ Accepted

## Decision

All development must be driven by documentation before implementation.

## Reason

Reduces ambiguity and prevents architectural drift.

## Impact

- Predictable implementation
- Easier maintenance
- Better AI assistance

---

# DEC-002

## Title

Docker First

## Status

✅ Accepted

## Decision

The project must always run using Docker Compose.

No undocumented local setup is allowed.

## Reason

Ensures reproducibility.

## Impact

Every developer runs the exact same environment.

---

# DEC-003

## Title

Backend Technology

## Status

✅ Accepted

## Decision

Backend will use:

- Python
- FastAPI
- SQLAlchemy
- Alembic

## Reason

Simple, modern, excellent Google API ecosystem.

---

# DEC-004

## Title

Frontend Technology

## Status

✅ Accepted

## Decision

Frontend uses:

- React
- TypeScript
- Vite
- TailwindCSS

## Reason

Fast development and maintainability.

---

# DEC-005

## Title

Database

## Status

✅ Accepted

## Decision

SQLite.

## Reason

Local application.

No external database required.

Future migration to PostgreSQL should remain possible.

---

# DEC-006

## Title

Worker Process

## Status

✅ Accepted

## Decision

Uploads execute inside a dedicated worker.

## Reason

Long-running uploads must not block HTTP requests.

---

# DEC-007

## Title

Authentication

## Status

✅ Accepted

## Decision

Google OAuth handled exclusively by the backend.

## Reason

Improves security.

Frontend never receives OAuth tokens.

---

# DEC-008

## Title

Google Photos Strategy

## Status

✅ Accepted

## Decision

Only albums created by this application will be displayed.

## Reason

Compatible with Google Photos API restrictions introduced in 2025.

---

# DEC-009

## Title

Source Cleanup

## Status

✅ Accepted

## Decision

Source files are moved to Google Drive Trash.

Never permanently deleted.

## Reason

Allows recovery.

Reduces risk.

---

# DEC-010

## Title

Upload Confirmation

## Status

✅ Accepted

## Decision

Drive cleanup only happens after:

- upload completed
- media item created
- media item persisted
- audit persisted

## Reason

Guarantees recovery.

---

# DEC-011

## Title

Folder Mapping

## Status

✅ Accepted

## Decision

One Google Drive folder creates one Google Photos album.

## Reason

Simple mental model.

---

# DEC-012

## Title

Duplicate Album Names

## Status

✅ Accepted

## Decision

Duplicate names become:

Japan

Japan (2)

Japan (3)

...

## Reason

Preserves user expectations.

---

# DEC-013

## Title

Subfolders

## Status

✅ Accepted

## Decision

Subfolders are ignored in the MVP.

## Reason

Reduces complexity.

Future enhancement.

---

# DEC-014

## Title

Dry Run

## Status

✅ Accepted

## Decision

Every migration must support Dry Run.

## Reason

Allows safe validation.

---

# DEC-015

## Title

Retry Strategy

## Status

✅ Accepted

## Decision

Retry only failed items.

Never repeat successful uploads.

## Reason

Avoid duplicates.

---

# DEC-016

## Title

History

## Status

✅ Accepted

## Decision

Every migration is permanently recorded.

## Reason

Auditability.

---

# DEC-017

## Title

Project Architecture

## Status

✅ Accepted

## Decision

Clean Architecture.

## Reason

Maintainability.

Scalability.

Testing.

---

# DEC-018

## Title

Testing Strategy

## Status

✅ Accepted

## Decision

Every feature must include automated tests.

## Reason

Regression prevention.

---

# DEC-019

## Title

Google Drive Scope

## Status

✅ Accepted

## Decision

Use the full `https://www.googleapis.com/auth/drive` scope (`GOOGLE_DRIVE_SCOPE_MODE=full_drive`), not `drive.file`.

## Reason

Resolved via the Phase 2 Decision Gate POC (`09-google-api.md` §14), run against a real account: with only `drive.file` granted, `files.list` on `'root' in parents` returned an **empty result**, even though the test account has real folders. This empirically confirms `drive.file` gives the app no visibility into a user's pre-existing Drive structure — it only sees files/folders the app itself created or that were explicitly opened through a picker-style flow. The product's documented Drive Explorer (`01-product.md`: persistent tree, lazy loading, search, drag & drop over the user's existing folders) requires free browsing of that structure, which `drive.file` cannot provide. Least privilege remains preferable in the abstract, but is not achievable here without changing the product design (see DEC-029). Risk is mitigated by staying in OAuth "Testing" status (DEC-035), which avoids the verification/security-assessment burden `drive`'s "restricted" classification would otherwise add.

## Impact

`app/infrastructure/config/settings.py` defaults `google_drive_scope_mode` to `"full_drive"`. `.env` / `.env.example` updated. The Google Cloud OAuth consent screen ("Data Access") must have the `drive` scope added, separate from `drive.file`.

---

# DEC-020

## Title

Upload Strategy

## Status

✅ Accepted

## Decision

Google Photos upload:

1. Upload bytes

2. Receive upload token

3. Create media item

## Reason

Required by Google API.

---

# DEC-021

## Title

Streaming

## Status

✅ Accepted

## Decision

Large files must be streamed.

Never fully loaded into memory.

## Reason

Performance.

---

# DEC-022

## Title

Temporary Files

## Status

✅ Accepted

## Decision

Temporary files are deleted immediately after processing.

## Reason

Avoid unnecessary disk usage.

---

# DEC-023

## Title

Multi-user

## Status

✅ Accepted

## Decision

Application supports multiple users.

Each migration is isolated.

## Reason

Future scalability.

---

# DEC-024

## Title

Project Scope

## Status

✅ Accepted

## Decision

Application is local-first.

Cloud deployment is outside MVP.

---

# DEC-025

## Title

Development Process

## Status

✅ Accepted

## Decision

Roadmap phases are mandatory.

The next phase cannot begin until the current one is approved.

---

# DEC-026

## Title

Shared Drive Support

## Status

🟡 Pending

## Decision

Deferred beyond MVP unless explicitly requested. If implemented later, requires `supportsAllDrives`, `includeItemsFromAllDrives` and `corpora=drive` parameters plus dedicated permission handling (see `09-google-api.md` §27).

## Reason

Adds membership, permission and ownership complexity not required for the initial single/small multi-user MVP.

---

# DEC-027

## Title

Resumable Upload Threshold

## Status

✅ Accepted

## Decision

Files at or above 50 MB use resumable upload; smaller files use raw upload.

```dotenv
PHOTOS_RESUMABLE_UPLOAD_THRESHOLD_MB=50
```

## Reason

Matches Google's guidance that images above 50 MB may see degraded performance with raw upload. The value is a tunable environment variable, not an architectural constraint, and may be revised after real-world upload testing without any code change.

## Impact

No code depends on the literal number, only on the environment default.

---

# DEC-028

## Title

Upload Concurrency

## Status

✅ Accepted

## Decision

```dotenv
UPLOAD_CONCURRENCY=2
```

Applies to concurrent Drive downloads and concurrent Photos byte uploads per user. Media item creation (`batchCreate`) remains serialized (one at a time) per user regardless of this value.

## Reason

Conservative default consistent with SQLite single-writer concurrency limits (`05-modelo-dados.md` §31) and Google's recommendation to serialize media item creation per user (`09-google-api.md` §75). Tunable via environment variable; revisit after load testing in Phase 10.

## Impact

No code depends on the literal number, only on the environment default.

---

# DEC-029

## Title

Google Picker Viability

## Status

❌ Rejected

## Decision

Not adopted. The custom Drive Explorer keeps its originally documented design (persistent panel, lazy-loaded tree, search, drag & drop) instead of switching to a Google Picker modal.

## Reason

DEC-019's empirical test resolved the question this decision existed to answer: the product's UX is achievable using the full `drive` scope, so there is no need to trade it for Picker's more constrained, modal-based selection flow. Revisit only if a future phase needs to reduce the OAuth scope footprint (e.g. before any public/verified release).

## Impact

None on current implementation. No Picker integration planned.

---

# DEC-030

## Title

Future PostgreSQL Migration

## Status

🟡 Pending / Deferred

## Decision

Not implemented in the MVP. The data model and repository interfaces must avoid SQLite-specific behavior that would block a future migration.

## Reason

SQLite is sufficient for a local, single/small-multi-user MVP. PostgreSQL is only justified by future scalability needs outside the current scope.

---

# DEC-031

## Title

Repository Folder Structure

## Status

✅ Accepted

## Decision

`worker/` is a module inside `backend/` (`backend/app/worker/`), not a top-level sibling of `backend/` and `frontend/`. There is no top-level `docker/` or `scripts/` folder in the MVP, and no top-level `database/` folder — SQLite lives exclusively in the named Docker volume `app_db`, never bind-mounted into the repository. `03-arquitetura.md` §11 is the single authoritative repository tree; `10-coding-standards.md` §4 must mirror it exactly instead of maintaining an independent copy.

## Reason

`04-docker.md` §6.2 already establishes that the worker reuses the backend's Docker image to avoid duplicated dependencies. Nesting `worker/` inside `backend/` reflects that shared-image reality in the code layout. A prior documentation review found `03-arquitetura.md` and `10-coding-standards.md` describing two different trees (worker location, extra top-level folders), which would have caused rework once Phase 0 implementation started.

## Impact

`10-coding-standards.md` §4 updated to match `03-arquitetura.md` §11. `TASKS.md` Phase 0 checklist updated to drop the separate "Worker Dockerfile" and "Worker project" items.

---

# DEC-032

## Title

Canonical State Machine Source

## Status

✅ Accepted

## Decision

`05-modelo-dados.md` §13 (migration status), §14 (folder status) and §15 (item status) are the single source of truth for state names. `06-fluxos.md` §32–34 show simplified illustrative diagrams only and must use the same state names, with an explicit pointer back to `05-modelo-dados.md`.

## Reason

A prior documentation review found `06-fluxos.md` using different state names for the same transitions (e.g. `uploading` vs `uploading_bytes`, `persisted` vs `persisting_confirmation` / `uploaded`). Implementing enums from the wrong document would require renaming states, tests and documentation later.

## Impact

`06-fluxos.md` §32–34 updated to use the exact state names from `05-modelo-dados.md`.

---

# DEC-033

## Title

Inventory Changed After Confirmation

## Status

✅ Accepted

## Decision

When a source file's Drive version or checksum changes after dry-run confirmation, only the affected `migration_item` is paused: it transitions to `manual_action_required` with error code `DRIVE_SOURCE_CHANGED_SINCE_CONFIRMATION`. Unaffected items and the overall migration confirmation are **not** invalidated. The user reviews and explicitly re-triggers inventory/confirmation for the affected item or folder.

## Reason

Reconciles three different descriptions of this rule previously found in `05-modelo-dados.md` §27, `07-roadmap.md` (Phase 4) and `09-google-api.md` §32. Item-level pausing avoids discarding already-confirmed work on unaffected files, unlike whole-migration invalidation, while still requiring explicit confirmation before touching a changed source, unlike silently processing a stale snapshot. Reuses the existing `manual_action_required` state instead of introducing a new one, per `10-coding-standards.md` §41.

## Impact

`05-modelo-dados.md` §27 and §28 (new error code), `07-roadmap.md` Phase 4 rules, and `09-google-api.md` §32 updated to state this single policy.

---

# DEC-034

## Title

Pinned Runtime Versions

## Status

✅ Accepted

## Decision

Backend: Python 3.13 (`python:3.13-slim`). Frontend: Node.js 22 LTS (`node:22-alpine`).

## Reason

`04-docker.md` and `10-coding-standards.md` previously showed different example Python versions (3.13 vs 3.12). Python 3.13 was already used in the concrete Dockerfile example and is adopted as the pinned version. Node 22 LTS was already consistent across documents and is simply confirmed.

## Impact

`10-coding-standards.md` §7.1 updated to match `04-docker.md`.

---

# DEC-035

## Title

OAuth Verification Posture for MVP

## Status

✅ Accepted

## Decision

The Google Cloud project remains in OAuth "Testing" publishing status for the entire MVP. Only explicitly added test users may authenticate. Google verification and any security assessment are explicitly deferred and out of scope until public distribution is considered.

## Reason

Reduces the practical urgency of the `drive` vs `drive.file` scope decision (DEC-019). Least privilege remains the preferred engineering practice, but verification/assessment cost is not an immediate blocker as long as the app never leaves Testing mode. Consistent with DEC-024 (local-first, MVP scope).

## Impact

No code impact. Documents the operating boundary so public OAuth verification is not attempted prematurely.

---

# DEC-036

## Title

`workers` Table Timing

## Status

✅ Accepted

## Decision

The `workers` table (`05-modelo-dados.md` §18) is created in Phase 0, via its own Alembic migration, instead of being deferred to Phase 3. `current_job_id` is a nullable column without a foreign key until Phase 3 introduces the `jobs` table, at which point a follow-up migration adds the constraint.

## Reason

Phase 0's own acceptance criteria (`07-roadmap.md`) require the worker to "write heartbeat information" and SQLite data to "persist after container recreation." A real `workers` table gives Phase 0 a genuine end-to-end proof of the Alembic + SQLAlchemy + Docker volume pipeline instead of an empty first migration or a log-only heartbeat.

## Impact

`07-roadmap.md` Phase 0 and Phase 3 deliverables updated; `TASKS.md` Phase 0 Database checklist updated.

---

# DEC-037

## Title

Worker Health Check Mechanism

## Status

✅ Accepted

## Decision

The worker exposes no HTTP port. Its Docker health check runs a CLI command (e.g. `python -m app.worker.healthcheck`) that reads its own row's `last_heartbeat_at` from the `workers` table and exits 0 when the heartbeat is within `WORKER_HEALTH_TIMEOUT_SECONDS`, exits 1 otherwise.

## Reason

`04-docker.md` §16.3 left the mechanism unspecified ("may call an internal command"). A concrete, SQLite-backed check is consistent with the worker having no public port (§6.3) and reuses the same `workers` table from DEC-036.

## Impact

`04-docker.md` worker service example updated with a `healthcheck` block; `07-roadmap.md` Phase 0 Worker deliverables updated.

---

# DEC-038

## Title

"Version Table" Clarification

## Status

✅ Accepted

## Decision

No custom schema-version table is introduced for the MVP. Alembic's own automatically managed `alembic_version` table is sufficient, exposed through the readiness/diagnostic endpoint when needed.

## Reason

`TASKS.md`'s Phase 0 checklist item "Version table" was ambiguous — it could have implied a custom entity that does not exist anywhere in `05-modelo-dados.md`'s entity list. Clarifying now avoids building an unnecessary table.

## Impact

`TASKS.md` checklist wording updated.

---

# DEC-039

## Title

Retry Counter Naming

## Status

✅ Accepted

## Decision

`MAX_RETRIES` and `GOOGLE_MAX_RETRIES` are distinct and both are kept:

- `MAX_RETRIES` — maximum retry attempts for a job/migration item as a whole (business-level retry, tracked via `attempt_count`).
- `GOOGLE_MAX_RETRIES` — maximum HTTP-level retry attempts, with exponential backoff, for a single outbound call to a Google API within one job execution attempt.

## Reason

The two variables have similar names but operate at different layers. A prior documentation review flagged this as a likely source of confusion during implementation.

## Impact

`04-docker.md` and `09-google-api.md` updated with a clarifying note next to both variables.

---

# DEC-040

## Title

Token Encryption Library

## Status

✅ Accepted

## Decision

Use the `cryptography` package (Fernet symmetric authenticated encryption) to encrypt `access_token` and `refresh_token` before persistence, keyed by `TOKEN_ENCRYPTION_KEY`.

## Reason

`09-google-api.md` §18 requires encryption before storage; the Python standard library has no safe primitive for this. `cryptography` is the de facto standard in the Python ecosystem (used by Django, requests, paramiko, etc.), actively maintained, and Fernet's API handles nonce/IV generation and integrity checking automatically, avoiding common misuse pitfalls of hand-rolled AES. Evaluated against `PyNaCl` (also solid) and chose `cryptography` for its wider ecosystem presence. Approved explicitly by the user before adding (CLAUDE.md Dependency Rules).

## Impact

New dependency in `backend/pyproject.toml`. `app/infrastructure/security/token_encryption.py`.

---

# DEC-041

## Title

Identity Verification Approach

## Status

✅ Accepted

## Decision

Obtain the authenticated user's identity (`sub`, `email`, `email_verified`, `name`, `picture`) by calling Google's UserInfo endpoint (`GET https://openidconnect.googleapis.com/v1/userinfo`) with the access token, instead of decoding/verifying the `id_token` JWT.

## Reason

This is a direct, authenticated HTTPS call to Google made server-to-server right after the token exchange (same trust level as the token endpoint response itself), so it does not need JWT signature verification to be trustworthy. It requires no new dependency (`httpx` is already approved), whereas verifying the `id_token` properly would need the official `google-auth` library (JWKS fetching, issuer/audience/expiry checks) — a dependency that would not be reused anywhere else, since `09-google-api.md` consistently designs the Drive and Photos adapters around plain HTTP calls via `httpx`, not Google's client SDKs. Approved explicitly by the user before choosing over `google-auth` (CLAUDE.md Dependency Rules).

## Impact

No `id_token` parsing code. `app/integrations/google/oauth_adapter.py` calls the UserInfo endpoint after token exchange.

---

# DEC-042

## Title

Phase 1 OAuth Scope Boundary

## Status

✅ Accepted

## Decision

Phase 1 requests only `openid email profile`. Drive and Photos scopes are not requested until Phase 2 (Drive) and Phase 5 (Photos), per the incremental-authorization design in `09-google-api.md` §16.

## Reason

`09-google-api.md` §14 ties the Drive scope choice (`drive` vs `drive.file`, DEC-019) to a decision gate explicitly scheduled before Phase 2, not Phase 1. Requesting Drive/Photos scopes now would front-run that unresolved decision and violate the "no Google integration beyond the current phase" boundary that `07-roadmap.md` sets for each phase.

## Impact

`GoogleOAuthPort.build_authorization_url` only accepts the identity scope set in Phase 1; Drive/Photos scopes are added when those phases implement their own "Connect Drive" / "Connect Photos" flows.

---

# DEC-043

## Title

OAuth Consent Prompt Behavior

## Status

✅ Accepted

## Decision

Every login request includes `access_type=offline` and `prompt=consent`, unconditionally, for the MVP.

## Reason

`09-google-api.md` §9 warns against applying `prompt=consent` blindly on every login, since it repeats the consent screen unnecessarily — but avoiding that requires knowing whether a given login is a first-time authorization *before* the user's identity is known, which only becomes available after the token exchange completes. A "smart retry" (attempt without `prompt=consent`; only re-request with it if no refresh token comes back and none is stored) is the documented ideal but adds meaningful complexity for an edge case that mainly affects UX polish, not correctness. For a single/few-user local MVP, always showing the consent screen is an acceptable, explicit trade-off; guaranteeing a refresh token every time is more important than avoiding an extra click.

## Impact

Simpler login flow. Candidate for revisiting with a smart-retry strategy in Phase 10 (Hardening) if the repeated consent screen becomes a real complaint.

---

# DEC-044

## Title

SESSION_SECRET Is Reserved, Not Consumed

## Status

✅ Accepted

## Decision

`SESSION_SECRET` stays declared in `.env.example` and `04-docker.md` but is not read by any Phase 1 code. Sessions use an opaque, high-entropy random token (`secrets.token_urlsafe`) whose SHA-256 hash is stored and compared server-side — not a signed token — so there is nothing for a signing secret to protect.

## Reason

A signing secret matters for stateless signed tokens (e.g. a signed cookie or JWT session), where you must verify the token was not forged without a database round-trip. The chosen design (05-modelo-dados.md SS10: `session_token_hash`) already requires a database lookup to validate every session, and the token has 256 bits of entropy — adding a pepper on top would not meaningfully change the threat model, only add an unused configuration knob.

## Impact

`04-docker.md` SS14.3 documents this explicitly so the empty variable is not mistaken for an oversight. If a future phase introduces signed, stateless tokens, `SESSION_SECRET` is already reserved for that.

---

# DEC-045

## Title

One Endpoint Serves Both Root Listing and Folder Children

## Status

✅ Accepted

## Decision

`07-roadmap.md` Phase 2 lists "Folder list endpoint" and "Folder children endpoint" as separate backend deliverables. Both are implemented as a single route, `GET /api/drive/folders?parentId=`, defaulting `parentId` to `root` (09-google-api.md's Drive root alias) when omitted.

## Reason

Listing a folder's direct children and listing the root's direct children are the same Google Drive operation (`files.list` with `'{parentId}' in parents`) differing only in which id is supplied. A second route would duplicate the handler, the use case call, and the response shape for no behavioral difference — DRY/KISS (CLAUDE.md Coding Principles) favor the single parameterized endpoint.

## Impact

`ListDriveFoldersUseCase` and `GET /api/drive/folders` (backend/app/api/drive.py) serve both the initial tree render and every lazy-loaded expansion. No frontend impact: `useDriveFolderChildren(parentId)` already calls the same endpoint regardless of whether `parentId` is `root` or a subfolder.

---

# DEC-046

## Title

Drive Explorer Navigation: Nested Expand/Collapse Tree, Client-Derived Breadcrumb

## Status

✅ Accepted

## Decision

The Drive Explorer panel is a nested tree with per-node expand/collapse (not a single-pane drill-down view). The breadcrumb shows the ancestor path of the most recently clicked folder, built entirely from client-side tree state (the chain of folders the user expanded to reach it) rather than from a new backend "resolve path" endpoint.

## Reason

`06-fluxos.md` §5–6 describes lazy loading in terms of "expanded" nodes and the roadmap lists "Expand and collapse" as its own deliverable distinct from "Folder tree" — vocabulary that only makes sense for a nested tree, not a drill-down single-pane explorer (which would "open" a folder, not "expand"/"collapse" it). Given the tree pattern, a breadcrumb has no persistence-of-context purpose it doesn't already get from indentation, except as a "where am I" anchor for the currently selected node in a long expanded tree — which the frontend can already compute for free: each recursive node already carries its own ancestor chain as a prop. Resolving a path for an arbitrary folder id (e.g. from a flat search result) would instead require new backend scope — walking `parents` recursively across several API calls — which is not justified for an MVP breadcrumb.

## Impact

Search results (`DriveSearchPanel`) intentionally render without a breadcrumb, since no ancestor data exists for a folder the user has not browsed to in the tree. `frontend/src/features/drive/DriveBreadcrumb.tsx` only ever receives a path built from tree ancestors passed down through `DriveFolderNode`. Revisit if a later phase needs to show a search result's location without requiring the user to browse there first — that would need a dedicated path-resolution endpoint.

---

# DEC-047

## Title

One Inventory Job Per Folder, Not One Per Migration

## Status

✅ Accepted

## Decision

Creating a migration draft enqueues one `inventory_migration` job per selected folder, not a single job covering the whole migration.

## Reason

`05-modelo-dados.md` §17 already documents `jobs.migration_folder_id` as its own FK, separate from `migration_id` — a strong signal the schema was designed for folder-level granularity. Per-folder jobs also let folders fail and retry independently (07-roadmap.md Phase 3 lists "Multiple folder inventory" as its own test case), and match the atomic per-folder counters already in `migration_folders`.

## Impact

`CreateMigrationDraftUseCase` loops over selected folders creating one `MigrationFolder` + one `Job` per folder. `InventoryFolderUseCase.execute()` operates on exactly one folder per call. The parent `migrations` row's aggregate counters are rolled up (not incrementally trusted) once every sibling folder reaches a terminal inventory state — see `InventoryFolderUseCase._maybe_finalize_migration`.

---

# DEC-048

## Title

Photos Panel Drop Target Uses Native HTML5 Drag-and-Drop, Not react-dnd

## Status

✅ Accepted

## Decision

`PhotosPanel` implements the drop target with plain `onDragOver`/`onDrop` handlers, reading `event.dataTransfer`. `react-dnd` is not added as a dependency.

## Reason

Phase 2 already made the Drive Explorer's rows natively draggable (`draggable`/`onDragStart`) without adding `react-dnd`, deferring the decision to "when an actual drop target exists" (Phase 2 report). That drop target has now arrived, and the app still only needs one simple drop zone — no multi-backend support (mouse vs touch), no sortable lists, no nested drag contexts. `react-dnd` earns its complexity when an app has several interacting drag surfaces; this one has exactly one source type and one destination. Adding a new dependency requires justification per CLAUDE.md's Dependency Rules, and none of `react-dnd`'s actual capabilities are needed here.

## Impact

`PhotosPanel.tsx` implements `onDragOver` (calls `preventDefault`, sets `dropEffect = 'copy'`) and `onDrop` (parses the JSON payload `DriveExplorer` already writes to `dataTransfer` in `onDragStart`). Revisit only if a later phase needs a second, meaningfully different drag surface (e.g. reordering items within a list) where rolling native handlers by hand would start duplicating `react-dnd`'s own logic.

---

# DEC-049

## Title

RAW Photo Formats Are Classified as `manual_review_required`, Not `supported_photo`

## Status

✅ Accepted

## Decision

Files with a recognized RAW camera extension (cr2, cr3, nef, arw, dng, orf, raf, rw2) are classified as `manual_review_required` during inventory, never as confidently `supported_photo`, even though Google's own documentation says photo uploads include "Some RAW formats."

## Reason

CLAUDE.md's Google API Rules require never assuming undocumented behavior, and `09-google-api.md` §51 documents RAW support only as "Some RAW formats" — without naming which ones. Guessing a specific list and labeling matches as confidently `supported_photo` would mean asserting Google API behavior nothing in the docs actually confirms. Routing them to the already-documented `manual_review_required` classification instead avoids both false confidence and outright rejection, deferring the judgment call to the user without needing a live-API validation pass first.

## Impact

`app/domain/file_classification.py`'s `RAW_EXTENSIONS` set and its handling are called out explicitly in the module docstring as the one place this module does not fully trust the documented format list. Revisit if a future phase runs live-API validation (08-testes.md §33 "Real Google API Validation") that confirms specific RAW extensions upload successfully — at that point they could move to `PHOTO_EXTENSIONS`.

---

# DEC-050

## Title

Migration Progress Is Polled, Not Pushed

## Status

✅ Accepted

## Decision

The frontend's `useMigration` hook polls `GET /api/migrations/{id}` on a fixed interval (via TanStack Query's `refetchInterval`) while a migration is still `inventory_queued`/`inventory_running`, and stops polling once it reaches `ready_for_confirmation` or `failed`. No SSE or WebSocket connection is used.

## Reason

`07-roadmap.md` explicitly reserves real-time progress delivery for Phase 9 ("Progress, History and Reports"). Introducing SSE/WebSocket infrastructure now would mean building and then likely reworking it once Phase 9 defines the real event model, and polling is already an established pattern in this codebase (health checks since Phase 0 use the same `refetchInterval` approach).

## Impact

`frontend/src/features/migrations/useMigrations.ts`. Revisit when Phase 9 introduces its progress-delivery mechanism — `useMigration` is a small, self-contained hook, so swapping its transport later does not require changing `MigrationStatusView` or `PhotosPanel`.

---

# DEC-051

## Title

Album Duplicate-Title Detection Is Scoped to the Current Migration Only

## Status

✅ Accepted

## Decision

`plan_album_titles` (dry run generation) checks for duplicate folder names only among the folders being planned in the same call — never against previously created albums, and never against the user's wider Google Photos library.

## Reason

For Phase 4, there is nothing else to check against: `app_albums` does not exist until Phase 5, so no history of app-created albums exists yet. More importantly, `09-google-api.md` §39 states this as permanent policy, not a temporary Phase 4 gap: "the application must not claim to detect conflicts against every user-created album in Google Photos" — duplicate detection is limited to albums known to or accessible by the application. Once Phase 5 introduces `app_albums`, that becomes the additional scope to check against — the user's full library never becomes fair game.

## Impact

`app/domain/album_naming.py`. When Phase 5 lands, `GenerateDryRunUseCase` will need to also seed `plan_album_titles`'s starting counts from the user's existing `app_albums` titles (not just the current migration's folders) — the function's signature (a list of names in, a list of titles out) already accommodates this by prepending known existing titles to the input list without needing to change its logic.

---

# DEC-052

## Title

Cancellation Before Confirmation Only — Mid-Execution Cancellation Is Phase 8

## Status

✅ Accepted

## Decision

`CancelMigrationUseCase` allows cancelling a migration in `draft`, `inventory_queued`, `inventory_running`, or `ready_for_confirmation`. Once `confirmed`, cancellation is rejected (`MIGRATION_NOT_CANCELLABLE`).

## Reason

`07-roadmap.md`'s phase overview names Phase 8 "Retry, **Recovery and Cancellation**" — explicitly separate from Phase 4's Dry Run. Every status Phase 4's cancel allows is non-destructive (inventory only reads Drive metadata; nothing has been uploaded or trashed), so cancelling there is a plain status change. Cancelling *during* execution (Phase 5+) is a fundamentally different problem: it has to coordinate with in-flight jobs, partially-created albums, and partially-uploaded items without leaving orphaned external state — that coordination is exactly what Phase 8 is scoped to build.

## Impact

`app/domain/entities.py`'s `Migration.can_be_cancelled()`. Phase 8 will need its own, more careful cancellation path for `confirmed`/`queued`/`running` migrations — it should not simply extend `can_be_cancelled()`'s status set, since a confirmed migration's cancellation has real external-state implications this method's current callers (a plain, unconditional status flip) do not handle.

---

# DEC-053

## Title

Confirmation Immediately Queues Execution (Phase 5)

## Status

✅ Accepted

## Decision

`ConfirmMigrationUseCase` — which through Phase 4 stopped at `status = "confirmed"` — now creates one `create_album` job per folder with a planned album (read from the confirmed dry-run snapshot, skipping folders with no planned album) and moves the migration straight to `status = "queued"` within the same call. `confirmed` is still assigned in-memory as an intermediate step but is no longer the value persisted/returned to the API caller.

## Reason

The Phase 4 code carried its own comment flagging this as provisional: "creating execution jobs is Phase 5+'s job, not this one's." `07-roadmap.md` Phase 5 requires album creation to begin once a migration is confirmed. This follows the same precedent already set by `CreateMigrationDraftUseCase`, which returns `inventory_queued`, not `draft`, after synchronously creating its jobs — confirming a migration now behaves symmetrically.

## Impact

`ConfirmMigrationUseCase` gained `migration_folder_repository`, `job_repository` and `application_settings_repository` dependencies. Phase 4's existing tests asserting `status == "confirmed"` after confirmation were updated to assert `"queued"` (`test_confirms_queues_execution_and_records_the_final_cleanup_choice`, `test_confirm_queues_execution_and_records_cleanup_choice`) — this is the anticipated evolution the Phase 4 comment called out, not a regression. `MigrationStatusView.tsx`'s dead `status === "confirmed"` branch was removed from the frontend accordingly.

---

# DEC-054

## Title

Album Title Locked In at Confirmation Time From the Dry-Run Snapshot

## Status

✅ Accepted

## Decision

The album title used at album-creation time is copied onto `migration_folders.target_album_title` at confirmation, read from the already-confirmed `dry_run_snapshot` — never recomputed at album-creation time.

## Reason

DEC-033 established that the confirmed snapshot, not a live recomputation, is authoritative for execution. Recomputing the planned title when the `create_album` job actually runs (which may be seconds or hours after confirmation) could silently produce a different title than the one the user reviewed and approved, e.g. if another migration created an album in the meantime and shifted the duplicate-suffix sequence.

## Impact

`ConfirmMigrationUseCase` parses `migration.dry_run_snapshot` and calls `MigrationFolder.queue_album_creation(target_album_title=...)` for each eligible folder before creating its job. `CreateAlbumUseCase` trusts `folder.target_album_title` as given and never calls `plan_album_titles` itself.

---

# DEC-055

## Title

Connect Photos OAuth Flow Mirrors Connect Drive

## Status

✅ Accepted

## Decision

`GET /api/auth/google/connect-photos` requests both `photoslibrary.appendonly` and `photoslibrary.readonly.appcreateddata` together in one incremental-authorization step, mirroring `connect-drive`'s pattern (DEC-042). `photosConnected` is added to `GET /api/auth/session` alongside `driveConnected`.

## Reason

`09-google-api.md` SS12.2 already establishes the read scope as load-bearing, not optional, for this phase — it backs managed album listing and the album-creation timeout reconciliation flow (SS72) — so there is no reason to stagger it into a separate, later authorization step.

## Impact

`app/integrations/google/scopes.py` adds `PHOTOS_SCOPES`. `ConnectPhotosPrompt.tsx` mirrors `ConnectDrivePrompt.tsx`, shown wherever the frontend needs Photos access it does not yet have (the dry-run confirm step, and the execution-progress view if the connection is lost).

---

# DEC-056

## Title

Phase 5 Retry Is Automatic-Only; User-Triggered Retry Stays in Phase 8

## Status

✅ Accepted

## Decision

Album creation failures are retried only automatically through the existing job queue (`attempt_count`/backoff), reusing a persisted album id or reconciling an ambiguous creation timeout (`09-google-api.md` SS72) when possible. No user-facing "Retry" button or endpoint is added in this phase, despite `07-roadmap.md` Phase 5 listing "Album creation retry" / "Retry album creation" among its deliverables.

## Reason

Confirmed explicitly with the user before implementation. DEC-052 already drew the line that user-triggered retry/recovery mechanics for confirmed/executing migrations belong to Phase 8 ("Retry, Recovery **and Cancellation**"), precisely because coordinating a manual retry with in-flight jobs is its own scoped problem. Adding a manual retry endpoint now would front-run that phase's design. The roadmap's "retry" items for Phase 5 are satisfied by the automatic job-level mechanism, which is core to correctness (reusing a persisted album, never re-uploading/re-creating blindly) independent of whether a manual trigger exists yet.

## Impact

No retry endpoint exists for albums yet. The frontend (`ExecutionProgress` in `MigrationStatusView.tsx`) only displays a folder's album status, including `failed`; it offers no retry action. Revisit when Phase 8 defines its general retry endpoints — album creation retry should reuse that same mechanism rather than getting a bespoke one now.

---

# DEC-057

## Title

Worker Concurrency Is In-Process `asyncio`, Not Multiple Containers

## Status

✅ Accepted

## Decision

The worker's poll loop now claims up to `UPLOAD_CONCURRENCY` jobs per tick and processes them concurrently with `asyncio.gather`, each on its own DB session opened from `session_factory`. The claim step itself stays sequential (`claim_next`'s atomic conditional `UPDATE` is called once per job), so a batch smaller than the requested concurrency just means fewer jobs were available.

## Reason

`05-modelo-dados.md` SS31 and DEC-028 already specify "1 worker container, 2 concurrent uploads" — concurrency was always meant to live inside one process, not across multiple worker containers (explicitly deferred, DEC-024/`07-roadmap.md` "Explicitly Deferred: Multiple worker containers"). `asyncio.gather` over independently-claimed jobs, each with its own session, achieves this without introducing threads, multiprocessing, or a second worker image.

## Impact

`app/worker/main.py`'s `_claim_and_process_one` was replaced with `_claim_and_process_batch`. `workers.current_job_id` (a single nullable FK) can only ever reflect one of the concurrently-running jobs — a known, accepted reporting imprecision (see Known Issues in TASKS.md), not a correctness issue, since nothing else depends on that column being exhaustive.

---

# DEC-058

## Title

Media Item Creation Ambiguity Goes Straight to Manual Review — No Reconciliation Attempted

## Status

✅ Accepted

## Decision

Unlike album creation (DEC-051/`09-google-api.md` SS72, which reconciles an ambiguous timeout by listing app-created albums and matching by planned title), an ambiguous failure calling `mediaItems:batchCreate` moves the `migration_item` straight to `manual_action_required`. No search-and-reuse attempt is made.

## Reason

`09-google-api.md`'s documented Photos operations (SS68.2) include no way to look up a media item by client-side correlation (filename, checksum, upload token) after the fact — only listing app-created albums exists for that purpose, and it is album-specific. Guessing at such a lookup would violate the Google API Rules ("never assume undocumented behavior"). SS71 ("Critical Ambiguity Window") is explicit that when reconciliation isn't possible, the item must go to `manual_action_required` rather than risk a duplicate upload via blind retry.

## Impact

`ProcessMediaItemUseCase` catches `TemporaryProviderError` specifically around the `create_media_item` call and resolves it locally (sets `manual_action_required`, returns normally) instead of letting it propagate as a job failure — from the job queue's perspective this is a completed job, not a failed one, since there is nothing further to automatically retry. A `PermanentProviderError` from the same call (a certain, explicit "not created" response from Google) is treated differently: it propagates and gets the ordinary job-level retry/backoff treatment, since no ambiguity exists there.

---

# DEC-059

## Title

Per-User Media Creation Serialization Uses an In-Process Lock Registry

## Status

✅ Accepted

## Decision

A module-level `dict[user_id, asyncio.Lock]` (`app/worker/media_creation_locks.py`) serializes calls to `create_media_item` per user, growing for the worker process's lifetime with no eviction policy.

## Reason

`09-google-api.md` SS75 requires waiting for one `batchCreate` request to finish before starting the next for the same user, even though downloads and byte uploads may run concurrently (DEC-057). An in-process lock is sufficient because the worker is single-container by design (DEC-024); a database-backed distributed lock would only be justified if multiple worker containers were in scope, which they explicitly are not for the MVP. Unbounded dict growth is an accepted simplification at this project's single/small-multi-user scale (DEC-023) — an eviction policy would be premature complexity.

## Impact

`ProcessMediaItemUseCase` takes a `media_creation_lock_provider` callable so tests can inject a lock without depending on the module-level registry.

---

# DEC-060

## Title

Distinct Connect/Read/Write HTTP Timeouts Now Actually Applied

## Status

✅ Accepted

## Decision

The shared `httpx.AsyncClient` used by both the backend and the worker now builds an `httpx.Timeout` from `GOOGLE_CONNECT_TIMEOUT_SECONDS` / `GOOGLE_READ_TIMEOUT_SECONDS` / `GOOGLE_UPLOAD_TIMEOUT_SECONDS`, replacing a flat `GOOGLE_HTTP_TIMEOUT_SECONDS = 15.0` constant that had applied uniformly to every Google call (OAuth, Drive listing, and now Drive downloads and Photos uploads alike) since Phase 1.

## Reason

These three settings were already declared in `.env.example` since Phase 5 (marked "not consumed until Phase 5/6 — placeholders only") but never wired into `Settings` or the HTTP client. A flat 15-second timeout is fine for short listing calls but would abort any real Drive download or Photos upload of a large video almost immediately — a latent correctness gap that Phase 6 is the first phase to actually exercise.

## Impact

`app/infrastructure/config/settings.py` gained `google_connect_timeout_seconds`, `google_read_timeout_seconds`, `google_upload_timeout_seconds` (plus the already-declared-but-unused `google_retry_base_seconds`/`google_retry_max_seconds`/`google_max_retries`, `photos_resumable_upload_threshold_mb`, `photos_media_create_batch_size`, and `upload_concurrency`, all previously missing from `Settings` despite being in `.env.example`). `app/main.py` and `app/worker/main.py` both build the same `httpx.Timeout` from these settings instead of a hardcoded constant.

---

# DEC-061

## Title

Audit Events Scoped to the Phase 7 Safety Chain Only

## Status

✅ Accepted

## Decision

`audit_events` (05-modelo-dados.md SS19) is implemented now — table, domain entity, append-only repository — but only five event types are actually written this phase: `item_upload_started`, `item_media_created`, `item_confirmation_persisted` (all three added, additively, to the already-approved Phase 6 `ProcessMediaItemUseCase`), plus `source_trashed` and `source_cleanup_failed` (new, in Phase 7's own cleanup use cases). The full event_type vocabulary the data model documents (`user_logged_in`, `oauth_connected`, `migration_created`, ...) is intentionally left unwired.

## Reason

The data model has documented `audit_events` since Phase 0, but no phase through Phase 6 ever implemented it — a real documentation/implementation gap only surfaced while planning Phase 7, since 09-google-api.md SS35 lists "upload audit event exists" as an explicit, load-bearing precondition before any Drive Trash call. Retrofitting every historical event type into Phases 0-6's use cases now would be unplanned rework outside this phase's approved scope (CLAUDE.md: "implement only the current approved phase"). The five events wired here are exactly the ones the Phase 7 safety chain (roadmap: "media item created -> ID persisted -> audit event committed -> Drive source moved to Trash") depends on.

## Impact

New `migrations/versions/20260719_38d619948bf9_add_audit_events_table.py`, `app/domain/entities.py::AuditEvent` (frozen dataclass, no mutation methods), `app/domain/repositories.py::AuditEventRepository` (`append`/`exists_for_item` only — no update/delete, by design), `app/infrastructure/database/models/audit_event.py`, `app/infrastructure/database/repositories/audit_event_repository.py`. Revisit event-type coverage the next time any of Phases 0-6's own use cases are substantively revisited.

---

# DEC-062

## Title

`persisting_confirmation` Item Status Not Reinstated Into the Already-Approved Phase 6 Flow

## Status

✅ Accepted

## Decision

05-modelo-dados.md SS15 documents `media_item_created -> persisting_confirmation -> uploaded` as three distinct item statuses. Phase 6 (already approved) collapsed the middle one, going straight from `media_item_created` to `uploaded`. Phase 7 does not reopen Phase 6 to add it back. Instead, the `item_confirmation_persisted` audit event written right after `mark_uploaded` (DEC-061) is the durable, query-able marker Phase 7's Drive Trash precondition (SS35 "audit success record exists") actually depends on — not the transient item `status` column.

## Reason

`persisting_confirmation` describes a single fast local DB write, not a real network round-trip — there is no meaningful crash window where re-adding this status would improve recoverability beyond what the existing `on_checkpoint` commit already provides. Reopening an already-approved, already-manually-validated phase for a cosmetic status label would violate this project's Change Control discipline for no functional gain. The user confirmed this exact trade-off before Phase 7 implementation began.

## Impact

None to existing code. Documented here so the deviation from the literal SS15 state list is traceable and intentional, not an oversight.

---

# DEC-063

## Title

Drive Cleanup Retry Is Automatic-Only in Phase 7

## Status

✅ Accepted

## Decision

`cleanup_drive_item` jobs use only the existing generic job `attempt_count`/`max_attempts`/backoff mechanism (`ProcessCleanupDriveItemJobUseCase`, mirroring `ProcessMediaItemJobUseCase`). No manual "retry cleanup" UI action is introduced this phase. An item whose automatic retries are exhausted settles in `uploaded_cleanup_failed` and stays there until Phase 8.

## Reason

Same scope boundary as DEC-056 (Phase 5's album-creation retry): 07-roadmap.md assigns "Retry, Recovery and Cancellation" to Phase 8, not Phase 7. The upload itself is never at risk either way — `uploaded_cleanup_failed` items keep their persisted Google Photos media item; only the Drive-side cleanup step is retryable, and only automatically, until Phase 8 adds a manual action. The user confirmed this scope before implementation began.

## Impact

`app/application/use_cases/process_cleanup_drive_item_job.py` is the only place a `uploaded_cleanup_failed` transition happens. The frontend surfaces `migration.cleanupFailedCount` as a passive warning, not an actionable retry button.

---

# DEC-064

## Title

Upload-Success Counters Recompute Over a Status Set, Not a Single Status

## Status

✅ Accepted

## Decision

`MigrationFolder.completed_file_count`/`Migration.completed_file_count`/`processed_bytes` are now derived from `SUCCESSFULLY_UPLOADED_ITEM_STATUSES` (`uploaded`, `trashing_source`, `completed`, `uploaded_cleanup_failed`) instead of `status == "uploaded"` alone.

## Reason

Phase 6 defined "completed" as `status == "uploaded"`, the pipeline's terminal state at the time. Phase 7 extends the pipeline past `uploaded` into cleanup, so counting only that exact status would make the progress UI regress — an item that finished uploading would appear to un-complete the moment its cleanup job started. All four statuses represent "the media is safely in Google Photos," which is what this counter has always meant to communicate to the user; only the (separate) `cleanup_failed_count` communicates cleanup-specific problems.

## Impact

`app/infrastructure/database/repositories/migration_item_repository.py::sum_uploaded_size_bytes` and `app/application/use_cases/recalculate_upload_progress.py` both changed. Regression-tested (`test_completed_file_count_does_not_regress_as_an_item_moves_into_cleanup`).

---

# DEC-065

## Title

Selected Drive Folder Itself Is Also Trashed, Only When Provably Empty

## Status

✅ Accepted

## Decision

Beyond Phase 7's originally documented scope (moving individual **files** to Drive Trash), the selected Drive **folder** itself is now also moved to Trash — but only when both of these hold at the moment of the destructive call:

1. `MigrationFolder.status == "completed"` (never `partially_completed`, which by definition means an unsupported, failed, or cleanup-failed item was deliberately left behind); and
2. a **fresh** Drive listing (`list_files` + `list_folders` on the folder's id, called immediately before `trash_file`) confirms it is genuinely empty of both files and subfolders right now.

If either check fails, the folder is left in Drive untouched — never treated as an error, just recorded via a `source_folder_trash_skipped_not_empty` audit event. New `MigrationFolder.trashed_at` column (05-modelo-dados.md SS14); new `cleanup_drive_folder` job type, queued by `RecalculateUploadProgressUseCase` right when a folder reaches `completed` and `migration.is_cleanup_enabled`; new `CleanupDriveFolderUseCase`/`ProcessCleanupDriveFolderJobUseCase`, mirroring the item-level cleanup pair. Reuses the existing `trash_file`/`get_file_metadata` operations unchanged — Drive treats a folder as just another `file` resource (09-google-api.md SS34.1 "Folders Are Files, Too").

## Reason

The user reported after real-account validation that the migrated Drive folder was left behind even though every file inside it, and the album/photos in Google Photos, migrated successfully. Before implementing, a documentation check (per 07-roadmap.md SS18 Change Control) confirmed this was never specified anywhere — `migration_folders` had no trash-tracking column at all, unlike `migration_items`, and every cleanup rule in the docs is scoped to "file(s)"/"source(s)", never "folder."

That same check surfaced a real safety risk with the naive version of this feature: Google Drive trashing a folder trashes its contents by inheritance. Two documented guarantees would silently break if the folder were trashed without the fresh-listing check: (a) 09-google-api.md SS82's explicit promise that "unsupported files remain in Google Drive" — trashing the parent would drag any still-present unsupported file along with it; (b) 07-roadmap.md Phase 3's rule that only direct children are ever inventoried — a subfolder inside the migrated folder was never even looked at by this application, and trashing the parent would destroy it too, sight unseen. The `status == "completed"` check alone only proves what this application's own records show; it cannot prove nothing else was added to the Drive folder out-of-band after inventory (DEC-033's same "source changed after confirmation" concern) or that a subfolder was never there in the first place. The fresh listing closes both gaps. This was presented to the user as a Change Control decision (classified as a current-phase requirement altering scope) with three options; the safest one — never trash unless provably empty — was chosen explicitly before implementation began.

## Impact

New files: `app/application/use_cases/cleanup_drive_folder.py`, `app/application/use_cases/process_cleanup_drive_folder_job.py`, migration `20260719_37371ec41e12_add_trashed_at_to_migration_folders.py`. `RecalculateUploadProgressUseCase` gained `JobRepository`/`ApplicationSettingsRepository`/`default_max_attempts` dependencies to queue the new job type. `FakeGoogleDriveAdapter.trash_file`/`get_file_metadata` extended to also resolve folder ids (previously file-id-only, which would have made every fake-adapter test for this feature fail). Regression-tested including the two safety-check-fails-open cases (leftover file, leftover subfolder).

---

# DEC-066

## Title

Exhausted Jobs Are Now Truly Terminal; Ordinary Upload Failures Are Retryable

## Status

✅ Accepted

## Decision

Two related fixes made while building Phase 8's retry mechanism:

1. `job_repository.py`'s `_TERMINAL_STATUSES` now includes `"failed"` (previously only `("completed", "cancelled")`).
2. `MigrationItem.mark_failed()` now sets `is_retryable=True` (previously hardcoded `False`).

## Reason

(1) is a latent bug, not a new feature: `claim_next`'s eligibility check was `status.notin_(_TERMINAL_STATUSES) AND lease_expires_at is null-or-expired`. `Job.record_failure()` clears `lease_expires_at` unconditionally, even on the branch that sets `status = "failed"` after exhausting `max_attempts`. Since `"failed"` was never in `_TERMINAL_STATUSES`, a permanently exhausted job satisfied every remaining eligibility condition and would be silently reclaimed and reprocessed on the very next poll — attempt_count climbing past `max_attempts` forever, with no test ever having exercised "call `claim_next` again after natural exhaustion" to catch it. This was found while designing Phase 8's retry semantics, which depend on `"failed"` being a real, stable rest state a user then explicitly acts on — not something silently retried forever behind their back.

(2) `mark_failed()`'s `is_retryable=False` was a reasonable placeholder through Phases 6-7 (no retry mechanism existed yet to use it), but directly contradicts FR-016 ("Retry must be available for: Single file, Folder, Entire migration") now that Phase 8 provides one. `manual_action_required` keeps `is_retryable=False` — that one is deliberately not auto-retryable due to the Critical Ambiguity Window (DEC-058); see DEC-068 for how it's still user-retryable through a different, explicit path.

## Impact

`app/infrastructure/database/repositories/job_repository.py`, `app/domain/entities.py::MigrationItem.mark_failed`. Regression-tested (`test_claim_next_never_claims_a_terminal_job` parametrized to include `"failed"`).

---

# DEC-067

## Title

Cancellation During Execution: Request First, Finalize Once Idle

## Status

✅ Accepted

## Decision

A migration in `queued`/`running` can now be cancelled too (07-roadmap.md Phase 8, 06-fluxos.md SS22), but not immediately the way a pre-confirmation draft is (DEC already established in Phase 3/4). `CancelMigrationUseCase` instead calls `Migration.request_cancellation()`, setting `status = "cancellation_requested"`. From that instant:

* `JobRepository.claim_next` excludes every job (pending or not-yet-created) whose migration is `cancellation_requested`/`cancelled`, via a subquery against `migrations.status` — "no new jobs are claimed" holds for old and freshly-queued-by-an-in-flight-job work alike.
* Anything already `leased`/`running` is left alone to finish its current atomic step ("current atomic task finishes" — 06-fluxos.md SS22) rather than being aborted mid-way.
* The migration only becomes the real terminal `cancelled` once `JobRepository.has_in_flight_jobs_for_migration` returns false — checked immediately inside `CancelMigrationUseCase` (covers "nothing was in flight at request time," finalizing synchronously in the same call) and again after every job the worker finishes (`worker/main.py::_finalize_cancellation_if_idle`, covers "something was in flight, now it's done").

`has_in_flight_jobs_for_migration` deliberately only counts `leased`/`running` jobs, not `pending`/`retry_scheduled` ones — those are permanently inert the moment `claim_next` starts excluding them, and waiting on them would leave a migration stuck in `cancellation_requested` forever.

## Reason

06-fluxos.md SS22 and 08-testes.md SS23 both explicitly require cancellation to work "during upload"/"during cleanup", not just pre-confirmation — the existing Phase 3/4 `CancelMigrationUseCase` docstring itself flagged this as "a different, harder problem the roadmap reserves for Phase 8." The two-mechanism split (claim-time exclusion + in-flight-count finalization) avoids needing a heavier coordination primitive (e.g. cooperative cancellation tokens passed into every use case) — every job type already checkpoints incrementally (`on_checkpoint`, Phases 6/7), so letting an in-flight job simply run to its own natural completion is both simpler and already safe.

## Impact

New `Migration.request_cancellation()`/`can_request_cancellation()` methods; new `JobRepository.has_in_flight_jobs_for_migration`; `claim_next`'s eligibility query gained a migration-status subquery; `worker/main.py` gained `_finalize_cancellation_if_idle`, called after every job regardless of type. `CancelMigrationUseCase` gained a `JobRepository` dependency. Two pre-existing tests whose premise was "a `queued`/confirmed migration can never be cancelled" were updated to reflect the new intended behavior rather than preserved as regressions (their original assertion directly contradicted this phase's approved scope).

---

# DEC-068

## Title

Retry Always Creates a New Job; Manual-Action Retry Is User-Triggered With Disclosed Risk

## Status

✅ Accepted

## Decision

Three new use cases — `RetryMigrationItemUseCase`, `RetryMigrationFolderUseCase` (delegates to the item one per eligible item), `RetryMigrationUseCase` (delegates to the folder one per eligible folder) — implement FR-016. Rules:

* Eligible item statuses: `failed`, `uploaded_cleanup_failed`, and — per explicit user choice during planning — `manual_action_required`. `unsupported`/`completed`/any in-flight status are rejected (`MIGRATION_ITEM_NOT_RETRYABLE`).
* `failed`/`manual_action_required` items are reset to `ready` (`mark_ready`) and get a fresh `process_media_item` job — the whole download/upload/create-media-item sequence restarts, matching 08-testes.md SS22 "failed upload retries upload."
* `uploaded_cleanup_failed` items are **not** reset — 05-modelo-dados.md SS15's "a retry in this state must only repeat the cleanup step" — a fresh `cleanup_drive_item` job re-enters `CleanupDriveItemUseCase`, which is already re-entrant regardless of the item's current status (Phase 7).
* Retry never mutates the old, already-terminal `Job` row — it always creates a brand-new one, preserving the failed attempt's own history for later audit/export (FR-017 "History must include ... Retries", BR-009).
* A folder whose album itself never got created (`target_album_id is None`, `status == "failed"`) is retried by reusing its already-known `target_album_title` (never recomputed — DEC-033) and queuing a fresh `create_album` job, rather than going through the item path at all.
* Retrying an item/folder/migration that had reached a terminal outcome (`completed`/`partially_completed`/`failed`) reopens it (`reopen_for_retry`, back to `processing`/`running`) so a subsequent `RecalculateUploadProgressUseCase` call can re-close it once the retry finishes — otherwise it would stay stuck showing a stale outcome.
* `manual_action_required` retry is exposed through the same endpoint as any other retry, but the frontend's manual action panel requires an extra explicit "Retry anyway" click behind a disclosed-risk message before calling it — chosen over "only allow marking it manually resolved" (the user picked this option explicitly) since there is no correlation-search API to safely auto-resolve the Critical Ambiguity Window (DEC-058), and hiding the retry option entirely would leave the user with no path forward for that item at all.

## Reason

FR-016 requires retry at all three levels; 08-testes.md SS22 specifies the exact per-level rules encoded above. Delegating folder-retry to item-retry and migration-retry to folder-retry (rather than reimplementing eligibility/job-type logic three times) keeps a single source of truth for what "eligible" and "which job type" mean, per CLAUDE.md's no-duplicated-code rule.

## Impact

New: `app/application/use_cases/retry_migration_item.py`, `retry_migration_folder.py`, `retry_migration.py`; new endpoints `POST /api/migrations/{id}/retry`, `POST /api/migrations/{id}/folders/{folderId}/retry`, `POST /api/migrations/{id}/items/{itemId}/retry`; new audit events `item_retry_requested`, `folder_retry_requested`, `migration_retry_requested`. Frontend: retry buttons on migration/folder/item rows, a disclosed-risk confirmation step for `manual_action_required` items.

---

# DEC-069

## Title

No Dedicated Reconciliation Job Type This Phase

## Status

✅ Accepted

## Decision

07-roadmap.md Phase 8 lists "Migration reconciliation", "Folder reconciliation", "Item reconciliation" as Backend Deliverables, and 05-modelo-dados.md documents a `reconcile_migration` job type. Neither is implemented this phase.

## Reason

Investigated before implementing (per 07-roadmap.md SS18/19): worker/Docker-restart recovery is already fully covered by the existing lease-expiration mechanism (`claim_next` reclaims any job whose lease expired, regardless of which worker or container instance calls it next) combined with every use case already being safely re-entrant regardless of an item/folder's current status (Phases 6-7's `on_checkpoint` design). 08-testes.md SS24's own Recovery Tests describe exactly this mechanism ("another worker instance or restarted worker reclaims work") with no separate reconciliation step mentioned. No concrete gap this lease-based recovery fails to cover was identified. Building a distinct job type with no clearly distinct behavior would be speculative scope, not a documented requirement with an actual specification — the user confirmed this narrowing explicitly before implementation began. If a real gap surfaces in practice, it will be handled as a defect against the existing recovery mechanism, per Change Control.

## Impact

None to code. Documented here so the gap between the roadmap's listed deliverable and what was actually built is traceable and intentional.

---

# DEC-070

## Title

Defer Server-Sent Events; Keep REST Polling for Phase 9

## Status

✅ Accepted

## Decision

07-roadmap.md Phase 9 lists an SSE endpoint and "Real-time progress" as Backend/Frontend Deliverables. Neither is implemented this phase — `MigrationStatusView`/`PhotosPanel` continue polling `GET /api/migrations/{id}` on the existing interval established in Phase 3, and every new Phase 9 read (migration history, review-item panels, audit timeline, exports, dashboard, worker health) is a plain paginated REST GET, not a push channel.

## Reason

The user chose this explicitly when asked (three options presented: build SSE now, defer it, or a hybrid). REST polling already satisfies every Phase 9 acceptance criterion that doesn't specifically require sub-second delivery ("Progress updates in near real time" is met by the existing poll interval); nothing in 08-testes.md SS27's SSE-specific test list (SSE authorization, event delivery, reconnection behavior) is required to pass this phase, since none of those tests exist yet. Building an SSE endpoint would add a new connection-lifecycle concern (auth over long-lived connections, reconnection, backpressure) without a concrete user-facing gap it closes right now. 08-testes.md SS27 itself already requires that "the frontend must also be able to refresh state through REST after reconnection" and "SSE must not be the only source of truth" — i.e. even a future SSE implementation is required to keep this REST path working, so nothing built this phase becomes throwaway work later.

## Impact

No SSE endpoint, no `EventSource` client code. `07-roadmap.md`'s Phase 9 SSE deliverable is deferred to a future phase (tracked as a Pending Decision below) rather than silently dropped.

---

# DEC-071

## Title

CSV Export Design: Worker-Generated Files, Self-Scheduling Expiry

## Status

✅ Accepted

## Decision

`POST /api/migrations/{id}/exports` only creates a `pending` `Export` row and queues a `generate_export` job — it never generates the CSV inline in the request/response cycle. The worker's `GenerateExportUseCase` does the actual read + CSV write, then queues its own `expire_export` job with `available_at = expires_at` (rather than a separate periodic sweep/cron component checking for expired exports). `ExpireExportUseCase` deletes the file and marks the row `expired`; it is idempotent (a no-op if the export is no longer `ready`) so a retried or duplicate expiry job can never error.

## Reason

Generating inline would block an HTTP request for however long a large migration's CSV takes to serialize — the same reasoning that already keeps every other multi-step operation (inventory, upload, cleanup) on the job queue rather than in a request handler. For expiry, the user was offered three options — a dedicated background sweep job, a lazy check-on-read, or this self-scheduling design — and chose self-scheduling: it needs no new scheduler/cron primitive (a component this codebase does not otherwise have), yet still reliably removes the file at `expires_at` without depending on the export ever being read again (unlike lazy-check-on-read, which would leave the file on disk indefinitely if no one ever requests it after expiry).

CSV injection protection (08-testes.md SS28) is centralized in one place, `app/application/services/csv_export.py::neutralize_csv_cell`, applied to every cell of every one of the five export types — never left to each export type to remember independently.

## Impact

New: `exports` table/model/entity/repository; `RequestExportUseCase`, `GenerateExportUseCase`, `ExpireExportUseCase`, `ProcessGenerateExportJobUseCase`, `ProcessExpireExportJobUseCase`, `ListExportsUseCase`, `GetExportForDownloadUseCase`; new job types `generate_export`, `expire_export`; new settings `EXPORT_TTL_HOURS`; new endpoints `POST/GET /api/migrations/{id}/exports`, `GET /api/migrations/{id}/exports/{exportId}/download`.

---

# DEC-072

## Title

HTTP-Level Google API Retry Left Unimplemented (Settings Kept, Not Removed)

## Status

🟡 Pending

## Decision

`GOOGLE_RETRY_BASE_SECONDS`, `GOOGLE_RETRY_MAX_SECONDS` and `GOOGLE_MAX_RETRIES` are declared in `Settings` (DEC-039: intended to bound HTTP-level retry-with-backoff for a single outbound call to a Google API, distinct from the job-level `MAX_RETRIES`) but are not read anywhere else in the codebase — found during the Phase 10 hardening audit as unused/dead configuration. They are being **kept, not removed**, and the underlying HTTP-level retry they describe is **not being implemented this phase**.

## Reason

Implementing this safely is not a mechanical "wire up a settings value" change. `GoogleDriveAdapter`/`GooglePhotosAdapter` share one `_raise_for_status` shape across every endpoint, but the endpoints are not uniformly safe to retry transparently at the HTTP layer:

- `GooglePhotosAdapter.create_media_item` is deliberately *never* auto-retried today after a `TemporaryProviderError` — `ProcessMediaItemUseCase` (07-roadmap.md Phase 6) routes it straight to `manual_action_required` instead, specifically because Google's `mediaItems:batchCreate` has a Critical Ambiguity Window (DEC-058): a failure response does not always mean the server-side creation didn't happen, and blindly retrying risks a duplicate media item with no reconciliation API to detect it. A generic HTTP-level retry wrapper added underneath this use case, transparently retrying on 429/5xx before the domain error is even raised, would silently reintroduce exactly the behavior DEC-058 exists to prevent — just one layer lower and harder to see.
- The other endpoints (Drive listing/download/trash, Photos album creation, resumable upload chunks) don't share that specific ambiguity, but confirming each one is genuinely safe to retry (and honoring `Retry-After` correctly, including for the streamed `download_file` call, which cannot simply resume a half-consumed `httpx.stream()` context) requires call-site-by-call-site analysis this hardening pass did not have scope to do carefully.

The existing job-level retry (`compute_backoff_seconds`, exponential backoff with jitter, already used by every `process_*_job.py` use case) already provides real resilience against transient 429/5xx failures today — it just retries a whole job attempt rather than a single HTTP call, which is a real but lower-severity gap than the duplicate-media risk that a rushed fix could introduce. Removing the settings instead of implementing them would silently contradict DEC-039's documented distinction without the same risk analysis, so they stay in place as a documented, deliberate placeholder for this future work.

## Impact

No code change. `.env.example`/`settings.py` keep the three settings, now with this decision as the reason they remain unread. Tracked as a Pending Decision (below) for a future phase that can give the per-endpoint idempotency analysis its own scoped review — most importantly, `create_media_item` must stay excluded from any transparent HTTP-level retry it eventually introduces.

---

# DEC-073

## Title

Worker-Level Crash Recovery Safety Net for Unexpected Exceptions

## Status

✅ Accepted

## Decision

`_run_one` in `app/worker/main.py` now wraps every job's dispatch in a broad `except Exception` handler (`_recover_crashed_job`), rather than letting any exception a `Process*JobUseCase` doesn't itself catch (i.e. anything that isn't an `ApplicationError`) propagate out of `asyncio.gather` uncaught. On catching one, it re-fetches the job fresh from the database (never trusting the crashed in-memory object, since a partially-applied mutation like `mark_running` may have already run before the failing commit) and calls `record_failure` in a new transaction, scheduling an ordinary retry with backoff or marking it `failed` if attempts are exhausted — exactly like any other transient failure.

## Reason

Found via live, real-account usage during Phase 10 hardening, not a test: dropping two Google Drive folders onto the Photos panel queues two `inventory_migration` jobs, processed concurrently (`UPLOAD_CONCURRENCY=2`) via `asyncio.gather`, each committing incrementally per Drive page. Under real network timing, this produced genuine SQLite writer-vs-writer contention that occasionally exceeded the configured `busy_timeout` (5s), raising a raw `sqlite3.OperationalError("database is locked")` from inside `JobRepository.persist_result`. Nothing caught this — it is not an `ApplicationError` — so it propagated out of the entire worker process, crashing it. Docker's `restart: unless-stopped` policy brought the container back, but the crashed job's lease was still valid (not yet expired), so `claim_next` could not reclaim it; the worker sat idle until the lease naturally expired roughly every `JOB_LEASE_SECONDS` (120s), reclaimed the same job, hit the same contention, and crashed again — an effectively permanent stall disguised as "the worker is unhealthy," visible to the user as the new Phase 9 worker-health badge correctly flipping to "Worker issue."

This is a genuine, previously-undiscovered reliability gap distinct from DEC-072 (Google API retry) — it is about the worker's *own* infrastructure-level error handling, not Google API rate limits. The fix does not attempt to eliminate the underlying SQLite contention (a real constraint of file-based SQLite under concurrent writers, not a bug to "fix away") — it ensures that when contention does exceed the busy timeout, exactly one job attempt fails and retries, instead of the entire worker process (and every other job running concurrently with it) crashing.

## Impact

New: `app/worker/main.py::_recover_crashed_job`, `_run_one`/`_run_one_inner` split (the outer function is now the safety-net wrapper). New tests: `tests/unit/test_worker_crash_recovery.py` (2 tests, using `monkeypatch` to force a raw `RuntimeError` from a job-processing function and asserting the job is scheduled for retry — or marked `failed` once attempts are exhausted — rather than the exception propagating). No change to `compute_backoff_seconds`, `record_failure`, or any `Process*JobUseCase`'s own `ApplicationError` handling, which continue to work exactly as before for the errors they already knew about.

---

# DEC-074

## Title

Cross-Folder Review Panels Reuse `ItemRow`'s Retry UX Instead Of Re-Displaying Read-Only

## Status

✅ Accepted

## Decision

`ReviewItemsPanel` (07-roadmap.md Phase 9 "Error panel"/"Unsupported file panel") now renders each item through the same exported `ItemRow` component `MigrationStatusView`'s per-folder file list already uses, rather than a separate read-only row. This means retry (for `failed`/`uploaded_cleanup_failed`) and the disclosed-risk "Review" → "Retry anyway" confirmation (for `manual_action_required`, DEC-068) work identically whether the user reaches an item through the cross-folder Error panel or by expanding a folder's file list. `ItemRow` also now always shows `lastErrorMessage` beneath the row for ordinary error statuses (previously only shown inside the `manual_action_required` disclosure), and `useRetryMigrationItem`'s success handler invalidates both review-item query kinds (`errors`/`unsupported`) via a shared key prefix, so a retried item disappears from the Error panel without a manual refresh.

## Reason

Found via real usage, not a test: the user hit a real `manual_action_required` item (Google Photos returned `409` from `create_media_item`) and reported through the Error panel — built in Phase 9 as read-only — with no way to act on it. The whole stated purpose of this panel (07-roadmap.md Phase 9: "the user never has to expand every folder to find what needs review") is defeated if finding the item there still requires switching to the per-folder view to actually retry it. Reusing `ItemRow` instead of writing a second, parallel retry UI keeps the eligibility rules, risk-disclosure copy, and mutation wiring in exactly one place (CLAUDE.md's no-duplicated-code rule) rather than two implementations that could drift.

## Impact

`app/features/migrations/MigrationStatusView.tsx`: `ItemRow` is now exported and takes an optional `label` override (used to show `"{folderSourceName} / {fileName}"` in the cross-folder context) and always renders `lastErrorMessage` for non-`manual_action_required` error statuses. `ReviewItemsPanel.tsx` rewritten to map each `MigrationReviewItem` onto `ItemRow`'s prop shape instead of a bespoke read-only `<li>`. `useMigrations.ts::useRetryMigrationItem` gained a third cache invalidation (`['migrations', migrationId, 'review-items']` prefix). New/updated frontend tests: `ReviewItemsPanel.test.tsx` gained retry and disclosed-risk-confirmation cases (5 tests total, up from 3).

---

# DEC-075

## Title

Per-Folder File List Gains "Load More Files" Past the 200-Item Page

## Status

✅ Accepted

## Decision

`useMigrationItems` (07-roadmap.md Phase 6 per-file progress) now accepts an explicit `limit` argument (defaulting to `MIGRATION_ITEMS_PAGE_SIZE = 200`, unchanged from before) instead of always hardcoding `{ limit: 200 }`. `FolderExecutionRow` tracks this as local state and shows a "Load more files" button whenever the number of items returned equals the current limit (the same "a full page came back, so there may be more" heuristic this app's own Drive folder browser already uses) — clicking it re-fetches from the start with the limit raised by another page (400, 600, ...) rather than merging separate offset-based pages client-side.

## Reason

Found via real usage: a folder with 280 real files (`2004-09-17 - niver eduarda - der`) silently showed only its first 200 in "View files," with no indication more existed and no way to reach them. The backend endpoint (`GET /api/migrations/{id}/folders/{folderId}/items`) already supports `limit`/`offset` pagination (`MigrationItemRepository.list_by_folder_id_page`) — this was purely a frontend gap: the hook never requested more than one fixed-size page and the UI never offered a way to ask for more.

Re-fetching a larger page from offset 0 (instead of true incremental offset-based "append the next page" pagination) was chosen for simplicity: a migration folder realistically holds hundreds of files, not tens of thousands, so re-fetching everything already seen plus one more page on each click is cheap, and it avoids needing client-side merge logic or worrying about item ordering shifting between fetches. The backend endpoint does not return a total count (unlike every Phase 9 paginated endpoint, which returns `{items, totalCount}`) — adding one now would mean changing an existing, already-shipped Phase 6 response contract, so the same page-size heuristic already established elsewhere in this codebase was reused instead of retrofitting a count.

## Impact

`src/api/queryKeys.ts`: `migrationKeys.items(...)` is now explicitly documented as an invalidation-only prefix; new `migrationKeys.itemsPage(migrationId, folderId, limit)` includes `limit` in the actual query key so different page sizes get distinct cache entries (prefix-matched together on invalidation). `useMigrations.ts::useMigrationItems` gained a `limit` parameter and exports `MIGRATION_ITEMS_PAGE_SIZE`. `MigrationStatusView.tsx::FolderExecutionRow` gained `itemsLimit` state and the "Load more files" button. New regression test in `MigrationStatusView.test.tsx` (200-then-281-item scenario, asserting the second fetch requests `{ limit: 400 }` and the button disappears once fewer than a full page comes back).

---

# DEC-076

## Title

Drive Folder/File Listings Request `orderBy=name_natural`

## Status

✅ Accepted

## Decision

Every Drive `files.list` call (`GoogleDriveAdapter._get`, shared by `list_folders`, `search_folders` and `list_files`) now sends `orderBy=name_natural` — a documented Drive API v3 value. `FakeGoogleDriveAdapter`'s three equivalent methods now `sorted(..., key=lambda x: x.name)` their results to match, so tests exercise the same ordering contract as production.

## Reason

Reported directly by the user: browsing a year of dated Drive folders (e.g. `2004-02-04 - churrasco`, `2004-07-04 - macarronada`, `2004-10-17 - passeio`) showed them in no discernible order — Drive's `files.list` default order is unspecified when `orderBy` is omitted (confirmed via Google's own official API reference — 09-google-api.md §24.1 — not an assumption about undocumented behavior). `name_natural` (rather than plain `name`) was chosen specifically because it compares numeric substrings by value, which suits this app's very common date-prefixed folder-naming pattern better than a purely lexicographic sort would.

This also orders `list_files` (the migration inventory listing) the same way, as a byproduct of sharing the same `_get` helper — a harmless, arguably beneficial side effect, since migration items are already re-sorted by `file_name` at the database query layer once inventoried (`MigrationItemRepository.list_by_folder_id_page`), so this doesn't conflict with anything already relying on insertion order.

## Impact

`app/integrations/google/drive_adapter.py::_get`; `app/integrations/google/fake_drive_adapter.py` (`list_folders`/`search_folders`/`list_files`); `docs/09-google-api.md` new §24.1. New regression test `test_list_root_folders_are_sorted_alphabetically` in `test_drive_folders.py`.

---

# Pending Decisions

| ID | Subject |
|-----|----------|
| DEC-026 | Shared Drive support |
| DEC-030 | Future PostgreSQL migration |
| DEC-070 | Server-Sent Events for real-time progress (deferred past Phase 9) |
| DEC-072 | HTTP-level Google API retry (`GOOGLE_MAX_RETRIES` etc.) — needs per-endpoint idempotency analysis, especially excluding `create_media_item` |

---

# Rejected Decisions

## DEC-R001

### Permanent deletion

Status

❌ Rejected

Reason

Too risky.

Drive Trash provides recovery.

---

## DEC-R002

### Recursive migration

Status

❌ Rejected (MVP)

Reason

Too complex for first release.

May be implemented later.

---

## DEC-R003

### Browse existing Google Photos library

Status

❌ Rejected

Reason

Not compatible with the post-2025 Google Photos API restrictions.

---

# Decision Rules

A new decision must be recorded whenever it affects:

- Architecture
- Security
- Infrastructure
- Product behavior
- Google API usage
- Data model
- Workflow
- User experience
- Testing strategy

Every decision should include:

- Context
- Decision
- Reason
- Status
- Impact

No architectural decision should exist only in conversation history.