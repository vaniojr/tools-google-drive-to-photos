# 08 - Testing Strategy
# Google Drive → Google Photos Migrator
**Version:** 1.0  
**Status:** Draft  
**Testing Approach:** Automated-first, risk-based and incremental  
**Execution Environment:** Docker
---
# 1. Purpose
This document defines the testing strategy for the Google Drive → Google Photos Migrator.
The objective is to ensure that the application is:
- reliable;
- secure;
- recoverable;
- auditable;
- safe during destructive operations;
- compatible with Docker;
- resistant to external API failures;
- capable of resuming interrupted migrations.
Testing must be implemented incrementally together with each roadmap phase.
A feature is not considered complete when only its main successful path works.
It must also cover:
- invalid input;
- authentication failures;
- external API failures;
- network interruptions;
- worker restarts;
- Docker restarts;
- retries;
- cancellation;
- concurrency;
- user isolation;
- persistence failures.
---
# 2. Testing Principles
The project must follow these principles:
1. Test business rules independently from external services.
2. Mock Google APIs in automated tests.
3. Use real Google APIs only in controlled manual validation.
4. Prioritize destructive-operation safety.
5. Test failure recovery, not only successful execution.
6. Keep tests deterministic.
7. Avoid depending on external network access in the default test suite.
8. Run all tests inside Docker.
9. Add tests together with each feature.
10. Stop a phase when critical tests fail.
11. Do not hide flaky tests through automatic repetition.
12. Validate user isolation in every user-owned resource.
13. Treat upload and Drive cleanup as separate operations.
14. Confirm that retries never repeat completed work.
15. Keep test fixtures free of real credentials and personal files.
---
# 3. Testing Scope
The test strategy covers:
- frontend;
- backend API;
- domain rules;
- application use cases;
- database repositories;
- worker;
- job queue;
- OAuth;
- Google Drive adapter;
- Google Photos adapter;
- Docker environment;
- persistence;
- retry and recovery;
- exports;
- logging;
- security;
- end-to-end workflows.
---
# 4. Testing Levels
The project uses the following test levels:
```text
Static Analysis
↓
Unit Tests
↓
Component Tests
↓
Repository Tests
↓
Integration Tests
↓
Contract Tests
↓
End-to-End Tests
↓
Manual Google API Validation
↓
Regression Tests

Each level has a specific purpose and must not be replaced entirely by another level.

⸻

5. Static Analysis

Static analysis detects problems before runtime.

Backend

Required tools:

* Ruff
* Python type checking
* dependency vulnerability scanning when available

Recommended type checker:

* mypy or Pyright

Commands:

docker compose exec backend ruff check .
docker compose exec backend ruff format --check .

Example type-check command:

docker compose exec backend mypy app

⸻

Frontend

Required tools:

* TypeScript compiler
* ESLint
* Prettier

Commands:

docker compose exec frontend npm run typecheck
docker compose exec frontend npm run lint
docker compose exec frontend npm run format:check

⸻

Static Analysis Acceptance Criteria

* No lint errors.
* No TypeScript compilation errors.
* No unresolved Python type errors in critical modules.
* No committed secrets.
* No unsafe imports between architecture layers.
* No production dependency imported only for tests.
* No sensitive data intentionally written to logs.

⸻

6. Backend Unit Tests

Backend unit tests validate isolated business logic without:

* real database;
* network;
* Docker service communication;
* Google APIs;
* filesystem access when unnecessary.

Recommended tool:

pytest

⸻

Unit Test Targets

* state machines;
* album title generation;
* duplicate suffix logic;
* supported-file classification;
* retry classification;
* exponential backoff calculation;
* migration counters;
* permission validation;
* cleanup eligibility;
* cancellation rules;
* error normalization;
* DTO validation;
* encryption service behavior;
* session token hashing;
* export formatting;
* idempotency rules.

⸻

Example Album Naming Tests

Input:

Japan

Existing titles:

Japan

Expected result:

Japan (2)

Input:

Japan

Existing titles:

Japan
Japan (2)
Japan (3)

Expected result:

Japan (4)

Tests must also cover:

* spaces;
* special characters;
* Unicode;
* long names;
* empty normalized names;
* similar but different names;
* user-specific album scope.

⸻

7. Domain Rule Tests

Domain tests are critical because they protect the application’s safety guarantees.

Mandatory Rules

Rule 1 — No Cleanup Before Upload Confirmation

The test must prove that a Drive trash operation cannot execute when:

* upload has not started;
* only an upload token exists;
* media item creation failed;
* media item ID was not persisted;
* local transaction failed;
* audit confirmation was not committed.

Expected behavior:

Cleanup rejected

⸻

Rule 2 — Cleanup Retry Does Not Upload Again

Given an item with status:

uploaded_cleanup_failed

When retry is requested:

* only the cleanup operation is scheduled;
* no new upload job is created;
* the existing Google Photos media item ID is reused.

⸻

Rule 3 — Completed Item Is Never Retried

Given an item with status:

completed

When item, folder or migration retry is requested:

* the item is skipped;
* no new external operation is executed;
* the audit log may record that the item was skipped.

⸻

Rule 4 — Unsupported File Remains in Drive

An unsupported item must:

* never receive an upload job;
* never receive a cleanup job;
* appear in reports;
* preserve its Drive source.

⸻

Rule 5 — Folder Without Supported Media Creates No Album

When a folder contains only unsupported files:

* inventory completes;
* folder status becomes no_supported_media;
* no album creation job is generated.

⸻

Rule 6 — Confirmation Version Must Match

Execution must be rejected if:

* dry run version is outdated;
* inventory changed after confirmation;
* confirmation belongs to another user;
* confirmation was cancelled.

⸻

8. Frontend Unit and Component Tests

Recommended tools:

* Vitest
* React Testing Library
* user-event
* Mock Service Worker

Tests should focus on visible behavior rather than implementation details.

⸻

Component Test Targets

* login page;
* protected route;
* Drive folder tree;
* folder expansion;
* folder search;
* multiple selection;
* drag and drop;
* dry run summary;
* confirmation dialog;
* progress bars;
* file status row;
* retry button;
* cancellation button;
* error panel;
* unsupported files panel;
* migration history;
* CSV export action;
* worker health indicator.

⸻

Frontend Behavior Tests

Examples:

* loading indicator appears during API request;
* empty state appears when no folders exist;
* permission error displays a safe message;
* user cannot confirm before dry run is ready;
* destructive confirmation text is visible;
* retry button is disabled for completed files;
* cleanup retry is available for cleanup failure;
* session expiration redirects to login;
* another user’s resource is not rendered;
* reconnecting SSE updates current state.

⸻

9. Accessibility Tests

The frontend should include accessibility checks.

Recommended validation:

* keyboard navigation;
* visible focus;
* semantic buttons;
* labels for form fields;
* accessible error messages;
* screen-reader status updates;
* adequate contrast;
* drag-and-drop alternative using buttons;
* progress states with textual descriptions.

Automated tools may include:

* axe-core;
* eslint accessibility plugins.

Critical workflows must remain usable without drag and drop.

⸻

10. Repository Tests

Repository tests validate database behavior using a real SQLite database created exclusively for tests.

They must verify:

* inserts;
* updates;
* relationships;
* constraints;
* cascading behavior;
* user isolation;
* job claiming;
* lease expiration;
* status queries;
* counter reconciliation;
* transaction rollback;
* audit immutability.

⸻

Test Database

Tests must not use the development database.

Recommended test database:

sqlite:////tmp/test-app.db

or an isolated temporary file per test session.

For tests involving:

* multiple connections;
* WAL;
* worker behavior;
* locking;

prefer a file-based SQLite database instead of an in-memory database.

⸻

Required Repository Tests

Users

* create user;
* find by Google subject;
* email update;
* duplicate subject rejection.

Sessions

* create session;
* validate hash;
* expiration;
* revocation;
* cascade after user removal in test context.

OAuth Credentials

* encrypted token persistence;
* update expiration;
* revoke credentials;
* no plaintext token stored.

Migrations

* create migration;
* ownership filter;
* status transition persistence;
* aggregate counters;
* history ordering.

Jobs

* claim next available job;
* priority ordering;
* delayed job exclusion;
* expired lease recovery;
* completed job exclusion;
* concurrent claim protection.

Audit Events

* append event;
* preserve ordering;
* reject normal update operation;
* sanitize sensitive metadata.

⸻

11. Database Migration Tests

Every Alembic migration must be tested.

Required validation:

1. Create an empty database.
2. Apply all migrations to head.
3. Start the application.
4. Validate readiness.
5. Insert representative data.
6. Restart backend and worker.
7. Confirm data remains readable.

Where safe, also test downgrade and re-upgrade.

⸻

Migration Failure Tests

Test behavior when:

* database path is unavailable;
* volume is read-only;
* schema version is incompatible;
* migration is interrupted;
* multiple processes attempt migrations;
* migration file is missing.

The backend must not report readiness while the schema is invalid.

⸻

12. Backend API Integration Tests

API integration tests should use the real FastAPI application with:

* test database;
* mocked Google connectors;
* real application dependencies;
* real authentication middleware where practical.

Recommended tools:

* pytest;
* HTTPX test client;
* dependency overrides.

⸻

API Areas

* authentication;
* current user;
* Drive folders;
* migration creation;
* inventory status;
* dry run;
* confirmation;
* album creation;
* retry;
* cancellation;
* progress;
* history;
* exports;
* health checks.

⸻

Mandatory API Tests

* unauthenticated request returns 401;
* invalid session returns 401;
* expired session returns 401;
* forbidden cross-user resource returns 404 or 403 according to policy;
* invalid payload returns 422;
* duplicate request does not corrupt data;
* pagination works;
* rate-limit errors are normalized;
* internal traces are not returned;
* sensitive database fields are excluded;
* export download validates ownership.

⸻

13. Google Connector Contract Tests

The application must define connector interfaces for Google Drive and Google Photos.

Contract tests ensure that mock adapters and real adapters follow the same expected behavior.

⸻

Google Drive Connector Contract

Expected operations:

* list root folders;
* list child folders;
* search folders;
* list direct files;
* retrieve metadata;
* stream file content;
* move file to Trash;
* identify permission failures;
* normalize pagination;
* normalize rate limits.

Each adapter implementation must pass the same connector contract tests.

⸻

Google Photos Connector Contract

Expected operations:

* create album;
* upload bytes;
* create media item;
* associate media with album where supported;
* return external identifiers;
* normalize partial failures;
* normalize quota and rate-limit errors.

The test suite must not assume undocumented API behavior.

⸻

14. Google API Mocking Strategy

The default automated test suite must not call real Google APIs.

Mocking options:

* fake connector classes;
* HTTP response mocking;
* recorded sanitized fixtures where legally and technically appropriate.

Preferred structure:

GoogleDrivePort
  ├── FakeGoogleDriveAdapter
  └── GoogleDriveApiAdapter
GooglePhotosPort
  ├── FakeGooglePhotosAdapter
  └── GooglePhotosApiAdapter

The fake adapters must support configurable outcomes such as:

* success;
* permission denied;
* not found;
* timeout;
* rate limit;
* server error;
* malformed response;
* partial failure.

⸻

15. OAuth Tests

OAuth testing must cover security and functionality.

Required Cases

* successful authorization;
* user denies access;
* invalid state;
* missing authorization code;
* expired code;
* token exchange failure;
* missing required scope;
* refresh token received;
* refresh token omitted on subsequent login;
* access token refresh;
* refresh failure;
* revoked credentials;
* multiple Google users;
* callback session fixation prevention.

⸻

OAuth Security Assertions

Tests must confirm:

* authorization code is not logged;
* access token is not logged;
* refresh token is encrypted;
* OAuth state is single-use;
* redirect URI is validated;
* frontend never receives Google tokens;
* session cookie uses expected security attributes.

⸻

16. Worker Tests

Worker tests validate background processing and persistence.

The worker should be tested independently from the HTTP API.

⸻

Worker Test Areas

* startup registration;
* heartbeat;
* job polling;
* job claiming;
* job execution;
* lease renewal;
* graceful shutdown;
* retry scheduling;
* error handling;
* status transitions;
* stale lease recovery;
* current job reporting.

⸻

Worker Crash Scenarios

The test suite must simulate interruption:

Before External Operation

Expected:

* job becomes available again;
* no external effect exists;
* item resumes normally.

During Download

Expected:

* temporary file removed or replaced;
* upload not marked as successful;
* retry is safe.

After Upload Token

Expected:

* item is not considered completed;
* raw token is not exposed;
* recovery follows documented strategy.

After Media Item Creation but Before Local Persistence

This is a critical ambiguity scenario.

The test must verify that:

* the source file is not moved to Trash;
* the item enters a reconciliation or manual-review state when external success cannot be safely confirmed;
* the system does not blindly retry destructive cleanup.

After Local Upload Persistence but Before Drive Cleanup

Expected:

* upload is not repeated;
* cleanup resumes.

After Drive Trash Request

Expected:

* application reconciles source state before deciding whether to retry;
* no upload is repeated.

⸻

17. Job Queue Tests

The SQLite job queue requires dedicated tests.

Required Cases

* oldest available job is claimed;
* higher priority job is claimed first;
* future available_at job is ignored;
* only one worker obtains a valid lease;
* expired lease is reclaimed;
* active heartbeat preserves lease;
* completed job is never reclaimed;
* cancelled job is never executed;
* failed job respects maximum attempts;
* retry updates available_at;
* lease loss prevents invalid final commit.

⸻

Concurrent Claim Test

At least two worker processes or database connections must attempt to claim the same job.

Expected result:

Only one valid claim

This test must run using file-based SQLite with realistic transaction behavior.

⸻

18. File Classification Tests

File compatibility classification must use official API limitations documented in 09-google-api.md.

Tests should include:

* supported image MIME types;
* supported video MIME types;
* unsupported document types;
* missing extension;
* misleading extension;
* inconsistent MIME type;
* zero-byte file;
* missing size metadata;
* oversized file;
* permission denied;
* Google-native document;
* corrupted metadata;
* uppercase extension;
* Unicode filename.

Classification must not rely only on filename extension.

⸻

19. Temporary Storage Tests

Required tests:

* temporary directory creation;
* unique file naming;
* path traversal protection;
* incomplete download cleanup;
* successful upload cleanup;
* cancellation cleanup;
* permanent failure cleanup;
* storage limit enforcement;
* insufficient disk space;
* concurrent items with same filename;
* Docker restart with abandoned temporary files.

The test suite must prove that source filenames cannot escape the configured temporary directory.

Example malicious filename:

../../app.db

Expected:

Sanitized internal temporary filename

⸻

20. Upload Pipeline Tests

The upload pipeline must be tested step by step.

Successful Flow

Drive stream opened
↓
Temporary file or stream prepared
↓
Bytes uploaded
↓
Upload token received
↓
Media item created
↓
Media item ID persisted
↓
Audit event persisted
↓
Item marked uploaded

⸻

Failure Tests

* Drive download fails;
* connection drops during download;
* temporary disk becomes full;
* Photos byte upload fails;
* upload token response is empty;
* upload token expires;
* media item creation fails;
* media item creation returns partial failure;
* local persistence fails;
* audit persistence fails;
* album association fails;
* worker lease expires;
* cancellation requested during upload.

⸻

Assertions

* no cleanup occurs before persisted success;
* failed temporary files are removed;
* retry eligibility is classified correctly;
* completed media item is not duplicated after persisted success;
* sensitive upload tokens are not logged.

⸻

21. Drive Cleanup Tests

Drive cleanup is a destructive external operation and requires strict testing.

Required Cases

* successful move to Trash;
* permission denied;
* source already in Trash;
* source not found;
* source modified after inventory;
* network timeout;
* rate limit;
* token expiration;
* local persistence failure after trash response;
* retry after cleanup failure;
* cancellation before cleanup.

⸻

Safety Assertions

Before calling Drive Trash:

* media item ID exists;
* item upload status is persisted;
* audit success record exists;
* migration cleanup was explicitly approved;
* current user owns the migration;
* item is not already completed.

⸻

22. Retry Tests

Retry behavior must be tested at three levels.

Single File Retry

* failed upload retries upload;
* failed cleanup retries cleanup only;
* unsupported file cannot be retried as upload;
* completed file is skipped;
* non-retryable failure is rejected.

Folder Retry

* only eligible items are scheduled;
* completed items remain untouched;
* album is reused;
* counters are reconciled.

Migration Retry

* all eligible failed items are scheduled;
* completed folders are not restarted unnecessarily;
* cleanup-only failures remain cleanup-only;
* audit event records retry request.

⸻

Backoff Tests

Validate:

* delay increases between attempts;
* maximum delay is respected;
* retry count is persisted;
* manual retry may override scheduled waiting according to approved rules;
* rate-limit response may influence next availability time.

⸻

23. Cancellation Tests

Cancellation must be tested during every major stage.

Cases

* before inventory;
* during inventory;
* awaiting dry-run confirmation;
* before album creation;
* during album creation;
* during download;
* during upload;
* after media item creation;
* before cleanup;
* during cleanup;
* after partial completion.

⸻

Expected Behavior

* no new jobs are claimed;
* current atomic operation finishes or checkpoints safely;
* completed items remain completed;
* uploaded items are not removed from Photos;
* source files already moved to Trash remain in Trash;
* cancellation state is persisted;
* history remains available;
* user may see partial results.

⸻

24. Recovery Tests

Recovery tests are mandatory.

Backend Restart

Validate:

* sessions remain valid when appropriate;
* database remains consistent;
* worker continues independently;
* API reports current migration status.

Worker Restart

Validate:

* heartbeat becomes stale;
* lease expires;
* another worker instance or restarted worker reclaims work;
* completed steps are skipped.

Docker Restart

Procedure:

1. Start a migration.
2. Stop Docker Compose.
3. Start Docker Compose.
4. Wait for services.
5. Verify migration recovery.

Expected:

* database survives;
* history survives;
* jobs survive;
* worker resumes;
* no completed upload is duplicated.

Power-Failure Simulation

Where practical, force-stop the worker container without graceful shutdown.

Expected behavior must match lease recovery rules.

⸻

25. Multi-User Isolation Tests

Every user-owned endpoint and repository query must be tested using at least two users.

User A must never access:

* User B’s OAuth credentials;
* migrations;
* migration folders;
* migration items;
* albums;
* jobs;
* exports;
* audit events;
* application settings.

Tests should cover:

* guessed UUID;
* changed URL parameter;
* export download;
* SSE subscription;
* retry request;
* cancellation request;
* history query;
* album listing.

The application may return 404 instead of 403 to reduce resource enumeration risk.

The policy must remain consistent.

⸻

26. Session and Cookie Tests

Required cases:

* valid session;
* expired session;
* revoked session;
* unknown session;
* tampered cookie;
* missing cookie;
* logout;
* multiple browser sessions;
* session cleanup;
* session rotation after login.

Cookie attributes must be verified according to the local environment:

* HttpOnly;
* SameSite;
* Secure when HTTPS is used;
* explicit expiration;
* appropriate path.

⸻

27. SSE Tests

Server-Sent Events tests must validate:

* authenticated connection;
* unauthorized connection rejection;
* user isolation;
* initial snapshot;
* progress event;
* error event;
* completion event;
* heartbeat event;
* reconnection;
* Last-Event-ID behavior if implemented;
* client disconnect;
* backend restart;
* event ordering.

The frontend must also be able to refresh the current state through REST after reconnection.

SSE must not be the only source of truth.

⸻

28. Export Tests

CSV exports must be tested for:

* unsupported files;
* failed items;
* manual actions;
* migration summary;
* audit summary.

⸻

CSV Assertions

* correct encoding;
* stable column headers;
* proper escaping;
* Unicode support;
* large values;
* empty report;
* correct user ownership;
* no OAuth tokens;
* no internal stack traces;
* no unsafe local filesystem paths;
* correct migration scope.

⸻

CSV Injection Protection

Fields beginning with spreadsheet formula characters may be interpreted as formulas.

Potentially dangerous prefixes:

=
+
-
@

The export implementation must neutralize unsafe values.

Example filename:

=HYPERLINK("malicious")

The exported value must be treated as text.

⸻

29. Logging Tests

Tests must verify log quality and redaction.

Required Fields

Where applicable:

* timestamp;
* level;
* correlation ID;
* user ID;
* migration ID;
* job ID;
* event name.

Forbidden Content

Logs must not contain:

* access token;
* refresh token;
* OAuth authorization code;
* client secret;
* session token;
* cookie value;
* authorization header;
* binary media content;
* raw upload token.

A test should insert recognizable fake secrets and confirm that they do not appear in captured logs.

⸻

30. Error Handling Tests

Every normalized error type should be tested.

Examples:

AUTH_TOKEN_EXPIRED
AUTH_REFRESH_FAILED
DRIVE_PERMISSION_DENIED
DRIVE_FILE_NOT_FOUND
DRIVE_DOWNLOAD_FAILED
DRIVE_TRASH_FAILED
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
UNKNOWN_ERROR

Tests must verify:

* user-safe message;
* internal context preserved appropriately;
* retry classification;
* HTTP status mapping;
* audit event;
* no sensitive data exposure.

⸻

31. End-to-End Tests

End-to-end tests validate the complete browser-to-worker flow.

Recommended tool:

* Playwright

Cypress may be used as an alternative if approved.

⸻

E2E Environment

The E2E environment should use:

* Docker Compose;
* isolated test database;
* fake Google service;
* frontend;
* backend;
* worker.

The default E2E suite must not depend on a real Google account.

⸻

Fake Google Service

A local fake service or in-process adapters should simulate:

* OAuth;
* Drive folders;
* Drive files;
* Photos albums;
* media uploads;
* Trash behavior;
* timeouts;
* rate limits;
* permission errors.

The fake service must preserve enough state to verify external side effects.

⸻

32. Core E2E Scenarios

Scenario 1 — Successful Migration

Login
↓
Browse Drive
↓
Select folder
↓
Drag folder
↓
Inventory
↓
Review Dry Run
↓
Confirm
↓
Create album
↓
Upload files
↓
Persist confirmation
↓
Move sources to Trash
↓
View completed migration

Assertions:

* one album created;
* supported media uploaded;
* unsupported file remains;
* source supported files moved to Trash;
* history shows completion;
* report contains unsupported file.

⸻

Scenario 2 — Two Folders with the Same Name

Input:

Trips/Japan
Archive/Japan

Expected albums:

Japan
Japan (2)

Both migrations must remain independent.

⸻

Scenario 3 — Upload Failure and Retry

* first upload attempt fails;
* item status shows failure;
* retry is available;
* second attempt succeeds;
* source moves to Trash only after success;
* one final media item exists.

⸻

Scenario 4 — Cleanup Failure

* upload succeeds;
* Drive Trash fails;
* item becomes uploaded_cleanup_failed;
* retry executes cleanup only;
* no second upload occurs.

⸻

Scenario 5 — Worker Restart

* migration is running;
* worker is force-stopped;
* lease expires;
* worker restarts;
* migration resumes;
* completed items are skipped.

⸻

Scenario 6 — Docker Restart

* migration is partially complete;
* entire Compose stack stops;
* stack restarts;
* migration continues;
* database history remains.

⸻

Scenario 7 — Cancellation

* user cancels active migration;
* no new items start;
* current operation reaches safe checkpoint;
* migration becomes cancelled;
* completed work remains visible.

⸻

Scenario 8 — Multi-User Isolation

* User A creates migration;
* User B signs in;
* User B cannot view or manipulate User A’s migration.

⸻

33. Real Google API Validation

Real Google API validation is separate from the default automated suite.

It must use:

* dedicated test Google account;
* non-sensitive sample media;
* isolated Drive test folder;
* clear cleanup procedure;
* minimal permissions;
* documented expected side effects.

Never use personal production data for initial validation.

⸻

Manual Validation Dataset

Recommended test set:

test-migration/
├── photo-small.jpg
├── photo-unicode-çã.jpg
├── image.png
├── video-short.mp4
├── unsupported.pdf
├── zero-byte.jpg
└── subfolder/
    └── ignored-photo.jpg

Expected behavior:

* supported direct files are inventoried;
* subfolder content is ignored;
* unsupported PDF is reported;
* zero-byte behavior is classified;
* valid media reaches the album;
* source cleanup follows confirmation rules.

⸻

Real API Test Categories

* OAuth scope validation;
* Drive pagination;
* file streaming;
* Photos album creation;
* media upload;
* media item creation;
* video processing behavior;
* quota behavior;
* Trash operation;
* token refresh;
* API error normalization.

Results must be documented in 09-google-api.md when they reveal limitations or behavior differences.

⸻

34. Performance Tests

The MVP is local, but basic performance validation is required.

Test Scenarios

* folder with 100 files;
* folder with 1,000 metadata entries;
* multiple selected folders;
* large image;
* large video;
* two concurrent uploads;
* long migration history;
* large unsupported file list;
* high-frequency progress events.

⸻

Performance Metrics

Measure:

* inventory duration;
* API response time;
* upload throughput;
* database lock frequency;
* worker job latency;
* memory usage;
* temporary disk usage;
* frontend rendering time;
* SSE event volume.

The project does not require strict public-cloud service-level objectives during MVP.

Performance tests should identify operational limits and regressions.

⸻

35. Resource and Stress Tests

Stress tests should validate controlled degradation.

Cases:

* temporary storage nearly full;
* many pending jobs;
* repeated Google rate limits;
* network unavailable;
* SQLite busy locks;
* long-running video upload;
* repeated worker restart;
* large CSV export.

Expected behavior:

* application remains responsive when possible;
* failures are persisted;
* retries are bounded;
* no data corruption occurs;
* source cleanup safety remains intact.

⸻

36. Security Tests

Security testing must cover:

* OAuth state validation;
* CSRF protection;
* session fixation;
* user isolation;
* token encryption;
* log redaction;
* path traversal;
* CSV injection;
* unsafe file names;
* CORS;
* API authorization;
* export authorization;
* frontend token exposure;
* secret leakage in images;
* environment variable handling.

⸻

Dependency Security

Recommended checks:

Backend:

pip-audit

Frontend:

npm audit

Container scanning may use:

Docker Scout
Trivy

Security tools should not automatically modify dependency versions without review.

⸻

37. Docker Tests

Docker is part of the product and must be tested.

Clean Build Test

From a clean clone:

docker compose build --no-cache

Then:

docker compose up

Validate:

* all services start;
* health checks pass;
* migrations run;
* frontend is accessible;
* backend is accessible;
* worker heartbeat appears.

⸻

Persistence Test

1. Create database records.
2. Run:

docker compose down

3. Start again.
4. Confirm data remains.

⸻

Volume Deletion Test

Use only in isolated test environment:

docker compose down -v

Confirm:

* database resets;
* startup recreates required schema;
* warning is documented.

⸻

Container Restart Test

docker compose restart backend
docker compose restart worker

Validate recovery behavior.

⸻

38. Backup and Restore Tests

The backup process must be tested before MVP release.

Backup Test

* create representative migrations;
* perform SQLite-safe backup;
* record schema version;
* store backup outside active volume.

Restore Test

1. Stop backend and worker.
2. Replace database with backup.
3. Start application.
4. Apply pending migrations.
5. Validate users, history, jobs and albums.
6. Confirm encrypted tokens behave as expected with the correct key.

Also test restore without the encryption key.

Expected:

* application history may remain readable;
* OAuth credentials cannot be decrypted;
* user must reconnect Google.

⸻

39. Test Fixtures

Fixtures must be:

* small;
* deterministic;
* synthetic;
* non-sensitive;
* version-controlled when appropriate.

Recommended fixture types:

* users;
* sessions;
* OAuth credentials with fake tokens;
* Drive folder metadata;
* Drive file metadata;
* Photos album responses;
* upload responses;
* migration states;
* error responses;
* CSV examples.

Do not commit:

* real access tokens;
* real refresh tokens;
* real Google account IDs;
* personal photos;
* production database copies;
* client secrets.

⸻

40. Test Data Factories

Use factories for complex entities.

Recommended factories:

UserFactory
SessionFactory
OAuthCredentialFactory
MigrationFactory
MigrationFolderFactory
MigrationItemFactory
JobFactory
AlbumFactory
AuditEventFactory

Factories should allow explicit states.

Example:

MigrationItemFactory(
    status="uploaded_cleanup_failed",
    google_photos_media_item_id="fake-media-id",
    is_retryable=True,
)

⸻

41. Time-Dependent Tests

Time-dependent behavior includes:

* session expiration;
* token expiration;
* job availability;
* lease expiration;
* heartbeat health;
* retry backoff;
* export expiration.

Tests must use a controllable clock.

Avoid real sleeping.

Preferred approach:

* inject clock interface;
* freeze time;
* advance time explicitly.

⸻

42. Flaky Test Policy

A flaky test is a defect.

Rules:

* do not ignore flaky tests;
* do not permanently add uncontrolled retries;
* identify timing, concurrency or shared-state cause;
* isolate test data;
* avoid dependence on execution order;
* avoid real external APIs in default tests;
* reset fake services between tests.

A temporarily quarantined test requires:

* documented reason;
* owner;
* issue reference;
* resolution plan.

⸻

43. Test Isolation

Every test must isolate:

* database;
* filesystem;
* environment variables;
* connector fake state;
* user data;
* job leases;
* clock;
* logs where necessary.

Tests must not depend on:

* execution order;
* previous test output;
* local developer database;
* existing Docker volumes;
* real home-directory credentials.

⸻

44. Coverage Strategy

Coverage is a quality indicator, not the final goal.

Recommended initial targets:

Backend

Overall line coverage: 80%
Domain and application rules: 90%
Critical cleanup and retry rules: 100% branch coverage where practical

Frontend

Overall line coverage: 75%
Critical user workflows: 85%

Coverage exclusions may include:

* generated code;
* migration boilerplate;
* trivial configuration;
* framework startup code.

No critical safety logic may be excluded.

⸻

45. Critical Test Categories

The following tests block release:

* cleanup before upload persistence;
* duplicate upload during retry;
* cross-user access;
* token plaintext storage;
* sensitive log exposure;
* job double claim;
* failed Docker persistence;
* failed worker recovery;
* invalid dry-run confirmation;
* cleanup retry re-uploading media;
* export ownership bypass;
* session authentication bypass.

Any failure in these categories must block phase approval and MVP release.

⸻

46. Test Directory Structure

Recommended backend structure:

backend/tests/
├── unit/
│   ├── domain/
│   ├── application/
│   └── shared/
├── integration/
│   ├── api/
│   ├── database/
│   ├── repositories/
│   └── workers/
├── contracts/
│   ├── drive_connector/
│   └── photos_connector/
├── security/
├── recovery/
├── fixtures/
├── factories/
└── conftest.py

Recommended frontend structure:

frontend/src/
├── components/
├── features/
└── pages/
frontend/tests/
├── unit/
├── components/
├── integration/
├── accessibility/
└── fixtures/

Recommended E2E structure:

tests/e2e/
├── auth/
├── drive/
├── dry-run/
├── migration/
├── retry/
├── recovery/
├── reports/
└── fixtures/

⸻

47. Test Naming Convention

Tests should describe behavior.

Preferred format:

test_<expected_behavior>_when_<condition>

Examples:

test_cleanup_is_rejected_when_media_item_is_not_persisted
test_retry_schedules_only_cleanup_when_upload_already_succeeded
test_user_cannot_download_export_owned_by_another_user

Frontend example:

shows cleanup retry action when item status is uploaded_cleanup_failed

⸻

48. Test Markers

Pytest markers may organize execution.

Recommended markers:

unit
integration
contract
security
recovery
slow
google_live

Example:

docker compose exec backend pytest -m unit
docker compose exec backend pytest -m "integration and not slow"

Real API tests:

docker compose exec backend pytest -m google_live

Real API tests must never run by default.

⸻

49. Docker Test Services

The project may define a dedicated Compose test profile.

Example services:

backend-test
frontend-test
e2e
fake-google

Possible command:

docker compose --profile test up \
  --build \
  --abort-on-container-exit \
  --exit-code-from e2e

Exact implementation may be adjusted during Phase 0.

⸻

50. Standard Test Commands

Backend Unit and Integration Tests

docker compose exec backend pytest

⸻

Backend Unit Tests Only

docker compose exec backend pytest -m unit

⸻

Backend Coverage

docker compose exec backend pytest \
  --cov=app \
  --cov-report=term-missing \
  --cov-report=html

⸻

Frontend Tests

docker compose exec frontend npm test

⸻

Frontend Coverage

docker compose exec frontend npm run test:coverage

⸻

End-to-End Tests

docker compose run --rm e2e npm test

⸻

All Tests

Recommended Makefile command:

make test

⸻

Full Quality Check

Recommended command:

make check

Expected execution:

Backend lint
↓
Backend type check
↓
Backend tests
↓
Frontend lint
↓
Frontend type check
↓
Frontend tests
↓
Frontend build
↓
E2E critical path

⸻

51. Continuous Integration

Even though the application runs locally, the repository should support continuous integration.

Recommended CI stages:

Validate Markdown
↓
Secret Scan
↓
Backend Lint
↓
Backend Type Check
↓
Backend Tests
↓
Frontend Lint
↓
Frontend Type Check
↓
Frontend Tests
↓
Docker Build
↓
E2E Tests
↓
Security Scan

The CI pipeline must use fake Google integrations.

Real Google API tests should be manual or run only in a protected environment with dedicated credentials.

⸻

52. Test Evidence

At the end of each roadmap phase, Claude must produce a test summary containing:

* commands executed;
* total tests;
* passed tests;
* failed tests;
* skipped tests;
* coverage;
* known limitations;
* manual validations;
* Docker status.

Example:

Backend:
142 passed
0 failed
4 skipped
Coverage: 87%
Frontend:
63 passed
0 failed
Coverage: 79%
E2E:
5 passed
0 failed

Test evidence must not contain secrets.

⸻

53. Phase Test Requirements

Phase 0

* Docker build;
* health endpoints;
* SQLite persistence;
* worker heartbeat;
* frontend health display;
* lint and base tests.

Phase 1

* OAuth;
* session security;
* encryption;
* logout;
* multi-user isolation.

Phase 2

* Drive browsing;
* pagination;
* folder search;
* multiple selection;
* token refresh.

Phase 3

* migration draft;
* inventory;
* file classification;
* job leasing;
* worker recovery;
* subfolder exclusion.

Phase 4

* dry run;
* album title planning;
* confirmation versioning;
* no external writes.

Phase 5

* album creation;
* duplicate naming;
* persistence;
* retry reuse.

Phase 6

* download;
* upload;
* media creation;
* progress;
* temporary storage;
* upload retry.

Phase 7

* upload confirmation;
* cleanup;
* cleanup-only retry;
* destructive safety.

Phase 8

* retry;
* cancellation;
* lease recovery;
* Docker restart;
* reconciliation.

Phase 9

* SSE;
* history;
* exports;
* dashboard;
* ownership.

Phase 10

* regression;
* security;
* performance;
* backup and restore;
* live API validation;
* release acceptance.

⸻

54. Definition of Test Complete

Testing for a feature is complete when:

* unit tests cover business rules;
* integration tests cover persistence;
* API tests cover authorization;
* frontend tests cover user behavior;
* error paths are tested;
* retry behavior is tested where applicable;
* user isolation is tested;
* Docker execution is validated;
* documentation is synchronized;
* no critical test is skipped without explanation.

⸻

55. MVP Release Test Checklist

Authentication and Security

* OAuth success and failure tested.
* OAuth state validation tested.
* Tokens are encrypted.
* Session tokens are hashed.
* Sensitive log redaction tested.
* Multi-user isolation tested.
* Export authorization tested.

Drive

* Folder listing tested.
* Lazy loading tested.
* Search tested.
* Direct-child file inventory tested.
* Subfolder exclusion tested.
* Download failure tested.
* Trash failure tested.

Photos

* Album creation tested.
* Duplicate title handling tested.
* Photo upload tested.
* Video upload tested.
* Media item persistence tested.
* Partial failure handling tested.

Migration Safety

* Dry run performs no external writes.
* Confirmation version is enforced.
* Cleanup cannot run before upload persistence.
* Cleanup retry does not re-upload.
* Completed items are skipped.
* Unsupported files remain in Drive.

Recovery

* Backend restart tested.
* Worker restart tested.
* Docker restart tested.
* Job lease expiration tested.
* Cancellation tested.
* Temporary file cleanup tested.

User Experience

* Progress display tested.
* Error panel tested.
* Unsupported file panel tested.
* History tested.
* CSV exports tested.
* Accessibility checks completed.

Operations

* Clean Docker build tested.
* Volume persistence tested.
* Database migrations tested.
* Backup tested.
* Restore tested.
* Dependency scan reviewed.
* Known limitations documented.

⸻

56. Final Testing Decisions

Adopted for MVP

* pytest for backend tests.
* Vitest and React Testing Library for frontend tests.
* Playwright for end-to-end tests.
* Fake Google adapters for automated testing.
* Dedicated controlled tests for real Google APIs.
* File-based SQLite for concurrency tests.
* Mandatory worker recovery tests.
* Mandatory Docker restart tests.
* Mandatory cleanup safety tests.
* User isolation tests for every owned resource.
* Coverage targets focused on critical rules.
* Automated tests executed inside Docker.

Deferred

* Full-scale load testing.
* Multi-region testing.
* Multiple worker container stress testing.
* PostgreSQL compatibility suite.
* Kubernetes testing.
* Mobile native testing.
* Cross-browser matrix beyond primary supported browsers.
* Automated testing with multiple real Google accounts.
* Continuous production monitoring tests.

These items may be added after the MVP architecture evolves.