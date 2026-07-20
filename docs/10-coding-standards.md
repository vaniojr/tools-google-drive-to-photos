# 10 — Coding Standards

# Google Drive → Google Photos Migrator

**Version:** 1.0  
**Status:** Accepted  
**Applies to:** Frontend, Backend, Worker, Database, Tests and Infrastructure

---

# 1. Purpose

This document defines the mandatory coding standards for the Google Drive → Google Photos Migrator.

Its goals are to ensure:

- consistent implementation;
- readable code;
- predictable project structure;
- secure handling of user data;
- maintainable architecture;
- reliable automated tests;
- compatibility between documentation and implementation;
- consistency across Claude Code development sessions.

These standards are mandatory unless a deviation is explicitly approved and recorded in `DECISIONS.md`.

---

# 2. General Principles

All code must follow these principles:

- readability over cleverness;
- explicit behavior over implicit behavior;
- small units over large abstractions;
- composition over inheritance;
- dependency inversion;
- type safety;
- clear boundaries between layers;
- fail safely;
- test critical behavior;
- document decisions, not obvious syntax;
- avoid premature optimization;
- avoid unnecessary abstraction;
- avoid hidden side effects.

The project must follow:

```text
Clean Architecture
SOLID
DRY
KISS
Repository Pattern
Dependency Injection
API First
Docker First
Documentation First
Test First for critical workflows
```

---

# 3. Language

## 3.1 Source Code

All source code must be written in English.

This includes:

- variables;
- functions;
- classes;
- interfaces;
- database columns;
- API endpoints;
- exception names;
- log messages;
- commit messages;
- test names;
- code comments.

Example:

```python
def create_migration():
    ...
```

Avoid:

```python
def criar_migracao():
    ...
```

---

## 3.2 User Interface

The initial interface language may be Portuguese.

User-facing strings must not be mixed directly with business logic.

Prefer centralized translation-ready resources, even before full internationalization is implemented.

Example:

```typescript
export const messages = {
  migrationStarted: "Migração iniciada",
  migrationCompleted: "Migração concluída",
};
```

---

## 3.3 Documentation

Project documentation may remain in English or Portuguese according to the existing document.

Avoid mixing languages within the same section without a clear reason.

---

# 4. Repository Structure

`03-arquitetura.md` §11 is the authoritative repository tree (see DEC-031). The structure below must remain identical to it; do not let the two drift apart.

```text
google-drive-to-photos/
├── README.md
├── CLAUDE.md
├── PROMPT.md
├── TASKS.md
├── DECISIONS.md
├── compose.yaml
├── compose.dev.yaml
├── Makefile
├── .env.example
├── .gitignore
│
├── docs/
│   ├── 01-product.md
│   ├── 02-requisitos.md
│   ├── 03-arquitetura.md
│   ├── 04-docker.md
│   ├── 05-modelo-dados.md
│   ├── 06-fluxos.md
│   ├── 07-roadmap.md
│   ├── 08-testes.md
│   ├── 09-google-api.md
│   └── 10-coding-standards.md
│
├── frontend/
│   ├── src/
│   ├── public/
│   ├── tests/
│   └── Dockerfile
│
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── application/
│   │   ├── domain/
│   │   ├── infrastructure/
│   │   ├── integrations/
│   │   └── worker/
│   ├── migrations/
│   ├── tests/
│   └── Dockerfile
│
├── logs/
├── exports/
└── temp/
```

`worker/` is a module inside `backend/app/`, not a top-level folder — it shares the backend's dependencies and Docker image (DEC-031). There is no top-level `docker/` or `scripts/` folder in the MVP, and no top-level `database/` folder: SQLite lives only in the named Docker volume `app_db` (`04-docker.md` §8.1), never bind-mounted into the repository.

Folders such as `logs`, `exports` and `temp` must not contain committed runtime files.

Use `.gitkeep` only when necessary to preserve an empty folder.

---

# 5. File Naming

## 5.1 Python

Use:

```text
snake_case.py
```

Examples:

```text
migration_service.py
google_drive_adapter.py
oauth_credentials_repository.py
```

---

## 5.2 TypeScript and React

Use:

```text
PascalCase.tsx
```

for React components.

Examples:

```text
MigrationCard.tsx
DriveFolderTree.tsx
ConfirmationDialog.tsx
```

Use:

```text
camelCase.ts
```

for utilities, hooks and services.

Examples:

```text
useMigration.ts
formatFileSize.ts
migrationApi.ts
```

---

## 5.3 Tests

Python:

```text
test_<subject>.py
```

Examples:

```text
test_create_migration.py
test_google_drive_adapter.py
```

TypeScript:

```text
<Component>.test.tsx
<module>.test.ts
```

Examples:

```text
MigrationCard.test.tsx
formatFileSize.test.ts
```

End-to-end:

```text
<workflow>.spec.ts
```

Example:

```text
migration-flow.spec.ts
```

---

# 6. Naming Conventions

## 6.1 Variables and Functions

Use descriptive names.

Good:

```python
migration_folder
supported_media_count
refresh_google_token
```

Avoid:

```python
data
item
obj
tmp
do_stuff
process_data
```

Short names are acceptable only for very small scopes.

---

## 6.2 Boolean Names

Boolean names should read as questions.

Use prefixes such as:

```text
is_
has_
can_
should_
was_
```

Examples:

```python
is_authenticated
has_supported_files
can_download
should_retry
```

TypeScript:

```typescript
const isLoading = true;
const hasErrors = false;
```

---

## 6.3 Classes

Use nouns.

Examples:

```python
MigrationService
GoogleDriveAdapter
MigrationRepository
TokenEncryptionService
```

Avoid verbs as class names.

---

## 6.4 Functions

Use verbs.

Examples:

```python
create_album()
list_drive_folders()
retry_failed_item()
encrypt_refresh_token()
```

---

## 6.5 Constants

Python:

```python
MAX_UPLOAD_RETRIES = 5
```

TypeScript:

```typescript
const MAX_UPLOAD_RETRIES = 5;
```

Use uppercase snake case for true global constants.

---

# 7. Python Standards

## 7.1 Supported Version

Use the Python version defined by the project configuration and Docker image.

The version must be pinned.

```text
Python 3.13.x
```

This matches the pinned Docker base image (`python:3.13-slim`, see `04-docker.md` §12.2 and DEC-034).

Do not rely on an unspecified `latest` image.

---

## 7.2 Formatting and Linting

Recommended tools:

```text
ruff
mypy
```

Formatting and linting must run before code is considered complete.

The project should define rules in `pyproject.toml`.

---

## 7.3 Type Hints

All public functions and methods must have type hints.

Example:

```python
def get_migration(migration_id: UUID) -> Migration:
    ...
```

Avoid:

```python
def get_migration(migration_id):
    ...
```

Return types are mandatory unless the function is a trivial private helper.

---

## 7.4 Data Structures

Prefer explicit typed models over unstructured dictionaries.

Use:

- Pydantic models for API boundaries;
- domain entities for business rules;
- dataclasses where appropriate;
- typed dictionaries only for limited integration cases.

Avoid passing generic dictionaries across multiple layers.

---

## 7.5 Optional Values

Handle optional values explicitly.

Example:

```python
if credentials.refresh_token is None:
    raise ReauthenticationRequiredError()
```

Avoid assuming a nullable value exists.

---

## 7.6 Exceptions

Use specific application exceptions.

Example:

```python
class MigrationNotFoundError(ApplicationError):
    pass
```

Avoid:

```python
raise Exception("Migration not found")
```

Never silently catch exceptions.

Avoid:

```python
try:
    process()
except Exception:
    pass
```

---

## 7.7 Context Managers

Use context managers for:

- files;
- database sessions;
- streams;
- locks;
- temporary resources.

Example:

```python
with temporary_file.open("wb") as file:
    ...
```

---

## 7.8 Mutable Default Arguments

Never use mutable objects as default values.

Avoid:

```python
def process(items=[]):
    ...
```

Use:

```python
def process(items: list[str] | None = None):
    items = items or []
```

---

## 7.9 Date and Time

Use timezone-aware UTC timestamps internally.

Example:

```python
datetime.now(timezone.utc)
```

Persist timestamps in UTC.

Convert to local timezone only at the presentation layer.

---

## 7.10 UUIDs

Use UUIDs for public and domain identifiers where defined by the data model.

Do not expose sequential database IDs through public endpoints unless explicitly approved.

---

# 8. FastAPI Standards

## 8.1 Route Responsibilities

Routes must only:

- validate input;
- resolve dependencies;
- call an application use case;
- convert the result into a response;
- map known exceptions.

Routes must not contain business rules.

Avoid:

```python
@router.post("/migrations")
def create_migration(payload):
    if payload.folder_count > 10:
        ...
```

Prefer:

```python
@router.post("/migrations")
def create_migration(
    payload: CreateMigrationRequest,
    use_case: CreateMigrationUseCase = Depends(...),
):
    return use_case.execute(payload)
```

---

## 8.2 API Prefix

Use:

```text
/api
```

Recommended versioning:

```text
/api/v1
```

If versioning is deferred for the MVP, the decision must remain explicit.

---

## 8.3 Endpoint Naming

Use nouns and consistent resource semantics.

Examples:

```text
GET    /api/migrations
POST   /api/migrations
GET    /api/migrations/{migration_id}
POST   /api/migrations/{migration_id}/confirm
POST   /api/migrations/{migration_id}/retry
POST   /api/migrations/{migration_id}/cancel
GET    /api/drive/folders
```

Avoid verbs in primary resource paths such as:

```text
/api/createMigration
/api/getFolders
```

---

## 8.4 HTTP Status Codes

Use appropriate status codes.

Examples:

```text
200 OK
201 Created
202 Accepted
204 No Content
400 Bad Request
401 Unauthorized
403 Forbidden
404 Not Found
409 Conflict
422 Unprocessable Entity
429 Too Many Requests
500 Internal Server Error
503 Service Unavailable
```

Long-running jobs should normally return:

```text
202 Accepted
```

---

## 8.5 Request and Response Models

Use distinct Pydantic models for:

- requests;
- responses;
- internal commands;
- external provider payloads.

Do not expose SQLAlchemy models directly.

---

## 8.6 Error Response Format

Use a consistent structure:

```json
{
  "error": {
    "code": "MIGRATION_NOT_FOUND",
    "message": "The requested migration was not found.",
    "correlationId": "..."
  }
}
```

Additional details may be included only when safe.

Do not expose:

- stack traces;
- provider tokens;
- SQL statements;
- internal filesystem paths;
- sensitive provider responses.

---

## 8.7 Dependency Injection

Use FastAPI dependency injection only at delivery boundaries.

Core business classes should receive dependencies through constructors.

Avoid importing global repositories inside use cases.

---

# 9. Application and Domain Standards

## 9.1 Layer Responsibilities

```text
Presentation
    HTTP, validation, serialization

Application
    Use cases, orchestration, transactions

Domain
    Entities, rules, state transitions

Infrastructure
    Database, Google APIs, filesystem, encryption
```

Dependencies must point inward.

Infrastructure may depend on domain interfaces.

The domain must not depend on FastAPI, SQLAlchemy or Google SDKs.

---

## 9.2 Use Cases

Each meaningful business action should have an explicit use case.

Examples:

```text
CreateMigrationUseCase
InventoryFolderUseCase
ConfirmMigrationUseCase
RetryMigrationItemUseCase
CancelMigrationUseCase
```

A use case must have one clear responsibility.

---

## 9.3 Domain State Changes

State changes must be explicit.

Prefer:

```python
migration.confirm()
item.mark_upload_completed(media_item_id)
```

Avoid:

```python
migration.status = "confirmed"
item.status = "completed"
```

when state transitions have business rules.

---

## 9.4 Invariants

Business invariants must be enforced in the domain or application layer.

Examples:

- cleanup cannot occur before upload confirmation;
- unsupported files cannot enter the upload queue;
- completed items cannot be uploaded again;
- users cannot access another user's migrations.

---

## 9.5 Provider Independence

Google-specific models must not leak into the domain.

Use adapter models and conversion functions.

---

# 10. Repository Standards

Repositories define persistence contracts.

Example:

```python
class MigrationRepository(Protocol):
    def get_by_id(
        self,
        migration_id: UUID,
        user_id: UUID,
    ) -> Migration | None:
        ...

    def save(self, migration: Migration) -> None:
        ...
```

Repositories must not contain business logic.

Avoid one generic repository for all entities.

Prefer purpose-specific repository interfaces.

---

# 11. SQLAlchemy Standards

## 11.1 Version

Use SQLAlchemy 2 style.

Avoid legacy query syntax.

Prefer:

```python
statement = select(MigrationModel).where(
    MigrationModel.id == migration_id
)
```

---

## 11.2 ORM Models

ORM models represent persistence, not domain behavior.

Do not return ORM models directly from API routes.

---

## 11.3 Sessions

Database sessions must be short-lived and explicit.

Use one transaction per application operation whenever possible.

Never share a SQLAlchemy session between threads or processes.

---

## 11.4 Transactions

Transaction boundaries belong to the application layer.

External API calls must not remain inside long database transactions.

Recommended sequence:

```text
Read local state

Commit transition to processing

Call external provider

Persist external result

Commit local state
```

---

## 11.5 Relationships

Avoid unnecessary eager loading.

Use explicit loading strategies.

Prevent N+1 queries in list endpoints.

---

## 11.6 Enums

Use Python enums for domain states.

Persist stable string values.

Example:

```python
class MigrationStatus(str, Enum):
    DRAFT = "draft"
    RUNNING = "running"
    COMPLETED = "completed"
```

Do not store display labels in database state fields.

---

## 11.7 Migrations

All schema changes must use Alembic.

Never manually modify a production or persisted database schema.

Each migration must:

- have a descriptive name;
- support upgrade;
- support downgrade when practical;
- preserve existing data;
- be tested.

---

# 12. SQLite Standards

Enable and validate:

```text
foreign_keys
busy_timeout
WAL mode
```

Exact settings must follow `04-docker.md` and `05-modelo-dados.md`.

Writes should be brief.

Avoid long transactions.

Worker concurrency must respect SQLite write limitations.

---

# 13. Worker Standards

## 13.1 Worker Responsibilities

The worker processes:

- inventory jobs;
- downloads;
- uploads;
- media item creation;
- cleanup;
- retries;
- recovery.

The worker must not expose HTTP endpoints unless required for health monitoring.

---

## 13.2 Job Claiming

Job claiming must be atomic.

A worker must not process a job without obtaining a valid lease.

---

## 13.3 Heartbeat

Workers must update heartbeat information regularly.

Stale jobs must become eligible for recovery according to documented rules.

---

## 13.4 Idempotency

Every job handler must be safe to restart.

Before executing an external action, verify the current persisted state.

Example:

```python
if item.google_photos_media_item_id is not None:
    skip_upload()
```

---

## 13.5 Retry

Retries must:

- target retryable failures;
- use persisted attempt counts;
- use exponential backoff with jitter;
- respect maximum attempts;
- never repeat successful cleanup or upload stages.

---

## 13.6 Cancellation

Workers must check cancellation at safe checkpoints.

Do not interrupt a non-reversible external action in an unsafe way.

---

# 14. Google API Adapter Standards

## 14.1 Boundaries

All Google API calls must be isolated in infrastructure adapters.

Examples:

```text
GoogleOAuthAdapter
GoogleDriveAdapter
GooglePhotosAdapter
```

---

## 14.2 Official Sources

Implement behavior only from current official Google documentation.

Do not assume behavior from third-party tutorials.

---

## 14.3 HTTP Requests

All provider requests must include:

- explicit timeout;
- operation name;
- correlation ID;
- sanitized logging;
- normalized errors.

---

## 14.4 Tokens

Never expose or log:

- access tokens;
- refresh tokens;
- OAuth codes;
- upload tokens;
- client secrets.

---

## 14.5 Streaming

Drive downloads and large Photos uploads must be streamed.

Do not read large media files entirely into memory.

---

## 14.6 Provider Responses

Parse provider responses into internal adapter models.

Do not pass raw JSON through the application.

---

# 15. Frontend Standards

## 15.1 TypeScript

TypeScript strict mode must be enabled.

Avoid `any`.

If `any` is unavoidable, document why and isolate it.

Prefer:

```typescript
unknown
```

with runtime validation over `any`.

---

## 15.2 Components

Components should be:

- small;
- focused;
- reusable where appropriate;
- free from business logic;
- accessible;
- testable.

A component should generally have one primary responsibility.

---

## 15.3 Component Structure

Suggested order:

```typescript
import ...

type Props = ...

export function ComponentName(props: Props) {
  // hooks
  // derived state
  // handlers
  // render
}
```

---

## 15.4 Props

Use explicit prop types.

Example:

```typescript
type MigrationCardProps = {
  migration: MigrationSummary;
  onRetry: (migrationId: string) => void;
};
```

Avoid passing large generic objects unnecessarily.

---

## 15.5 State

Use local component state for local UI behavior.

Use TanStack Query for server state.

Do not duplicate server state into global stores without a justified requirement.

---

## 15.6 Hooks

Custom hooks must start with:

```text
use
```

Examples:

```text
useMigration
useDriveFolders
useMigrationProgress
```

Hooks must not hide destructive side effects unexpectedly.

---

## 15.7 API Client

All backend requests must go through a centralized API layer.

Components must not call `fetch` directly.

Example:

```text
src/api/migrationsApi.ts
```

---

## 15.8 Error Handling

Display meaningful user-facing errors.

Do not show raw backend or Google provider messages.

Preserve correlation IDs for support diagnostics.

---

## 15.9 Loading States

Every asynchronous view must define:

- initial loading;
- background refresh;
- empty state;
- error state;
- success state.

---

## 15.10 Accessibility

Interactive elements must:

- support keyboard navigation;
- have accessible labels;
- use semantic HTML;
- maintain visible focus;
- provide clear error messages;
- avoid color-only communication.

---

## 15.11 Styling

Use Tailwind consistently.

Avoid large blocks of arbitrary CSS inside components.

Repeated patterns should become reusable components or documented design tokens.

Do not introduce another styling framework without approval.

---

# 16. React Query Standards

Query keys must be centralized and predictable.

Example:

```typescript
export const migrationKeys = {
  all: ["migrations"] as const,
  detail: (id: string) => ["migrations", id] as const,
};
```

Mutations must invalidate only relevant queries.

Do not refetch the entire application unnecessarily.

---

# 17. Forms and Validation

Client-side validation improves usability but does not replace backend validation.

The backend remains authoritative.

Do not duplicate complex business rules in the frontend.

---

# 18. API Type Contracts

Frontend API types should derive from a defined contract.

Possible approaches:

- generated OpenAPI types;
- manually maintained types with tests;
- shared schema generation.

The selected approach must be recorded before implementation.

Do not copy incompatible request and response shapes across files.

---

# 19. Logging Standards

Use structured logs.

Recommended fields:

```text
timestamp
level
service
environment
correlation_id
user_id
migration_id
folder_id
item_id
job_id
operation
duration_ms
result
```

Do not include absent identifiers as misleading empty values unless the logger standardizes them.

---

## 19.1 Log Levels

Use:

```text
DEBUG
INFO
WARNING
ERROR
CRITICAL
```

Examples:

- `DEBUG`: technical development detail;
- `INFO`: successful lifecycle event;
- `WARNING`: recoverable or unexpected condition;
- `ERROR`: failed operation requiring handling;
- `CRITICAL`: application-wide failure.

---

## 19.2 Sensitive Information

Never log:

- OAuth tokens;
- cookies;
- authorization headers;
- encryption keys;
- upload tokens;
- binary content;
- full personal media paths;
- full provider responses containing secrets.

File names should be minimized or redacted where practical.

---

# 20. Correlation IDs

Every inbound API request must receive or generate a correlation ID.

The same correlation ID should propagate through:

```text
Frontend request
Backend
Application use case
Worker job
Google adapter
Audit event
Logs
```

The response should expose the correlation ID safely.

---

# 21. Error Handling Standards

All errors must be categorized.

Suggested categories:

```text
ValidationError
AuthenticationError
AuthorizationError
NotFoundError
ConflictError
RateLimitError
TemporaryProviderError
PermanentProviderError
InfrastructureError
DomainError
```

Unexpected exceptions must:

1. be logged with stack trace internally;
2. return a sanitized response;
3. preserve the correlation ID;
4. not expose sensitive data.

---

# 22. Security Standards

## 22.1 Secrets

Secrets must be provided through environment variables or approved secret storage.

Never commit:

```text
.env
OAuth client secrets
token encryption keys
access tokens
refresh tokens
```

---

## 22.2 Cookies

Authentication cookies must use appropriate settings:

```text
HttpOnly
SameSite
Secure when HTTPS is used
Limited Path
Explicit expiration
```

---

## 22.3 Input Validation

Validate all external input:

- request bodies;
- route parameters;
- query parameters;
- Google API responses;
- filenames;
- MIME types;
- CSV values;
- filesystem paths.

---

## 22.4 Path Safety

Never create local paths directly from user-controlled filenames.

Use generated identifiers for local temporary files.

---

## 22.5 SQL Injection

Use SQLAlchemy parameterized queries.

Never concatenate user input into SQL.

---

## 22.6 CSV Injection

When exporting CSV, neutralize values beginning with:

```text
=
+
-
@
```

according to the export policy.

---

## 22.7 Multi-User Isolation

Every user-owned query must include user ownership validation.

Never retrieve a migration only by migration ID when it is user-scoped.

---

# 23. Testing Standards

## 23.1 Test Behavior

Tests should verify behavior, not implementation details.

Good:

```text
cleanup is not executed before upload success is persisted
```

Avoid:

```text
private method X was called twice
```

unless interaction testing is specifically required.

---

## 23.2 Test Structure

Use Arrange, Act, Assert.

Example:

```python
def test_cleanup_is_blocked_before_upload_confirmation():
    # Arrange
    ...

    # Act
    ...

    # Assert
    ...
```

---

## 23.3 Test Names

Test names must describe the expected behavior.

Example:

```python
def test_retry_does_not_upload_completed_item_again():
    ...
```

Avoid:

```python
def test_retry_1():
    ...
```

---

## 23.4 Determinism

Tests must not depend on:

- real time;
- network access;
- execution order;
- production Google accounts;
- local developer files;
- random values without seeded control.

---

## 23.5 Google API Tests

Automated tests must use fakes, mocks or recorded contracts.

Live Google API tests must remain separate and explicitly triggered.

---

## 23.6 Database Isolation

Each test must use an isolated database.

Tests must not share persisted state.

---

## 23.7 Required Tests per Feature

Backend:

- unit tests;
- application use case tests;
- repository integration tests where relevant;
- API integration tests.

Frontend:

- component tests;
- interaction tests;
- error and loading states.

Critical workflows:

- end-to-end tests.

---

## 23.8 Regression Tests

Every bug fix should include a test reproducing the original defect.

---

# 24. Mocking Standards

Mock external boundaries, not internal business logic.

Good candidates:

- Google APIs;
- filesystem;
- clock;
- random generator;
- email or external services;
- token encryption boundary where necessary.

Avoid mocking the entire application layer.

---

# 25. Code Coverage

Coverage is a quality indicator, not a target by itself.

Critical domain logic should have high coverage.

The project must meet the thresholds documented in `08-testes.md`.

No critical safety workflow may remain untested because global coverage passes.

---

# 26. Comments

Comments should explain:

- why a decision exists;
- provider limitations;
- safety constraints;
- non-obvious trade-offs.

Avoid comments that restate the code.

Bad:

```python
# Increment retry count
retry_count += 1
```

Good:

```python
# Persist the attempt before calling Google so a worker crash does not
# reset the retry budget.
retry_count += 1
```

---

# 27. Docstrings

Public modules, classes and complex functions should have concise docstrings.

Use docstrings to explain contracts and side effects.

Do not create long redundant docstrings for trivial functions.

---

# 28. TODO Usage

Avoid unresolved TODO comments.

A TODO is acceptable only when it includes:

- reason;
- issue or task reference;
- scope;
- owner when applicable.

Example:

```python
# TODO(TASK-142): Reconcile ambiguous Photos media creation after timeout.
```

No phase may be considered complete with undocumented critical TODOs.

---

# 29. Dependency Standards

Before adding a dependency, evaluate:

- necessity;
- maintenance activity;
- license;
- security history;
- package size;
- alternatives;
- transitive dependencies;
- compatibility.

Dependencies must be pinned or constrained appropriately.

Do not add a library for trivial functionality that can be implemented safely and clearly.

---

# 30. Environment Variables

Environment variable names must use uppercase snake case.

Examples:

```text
GOOGLE_CLIENT_ID
DATABASE_URL
TOKEN_ENCRYPTION_KEY
LOG_LEVEL
UPLOAD_CONCURRENCY
```

Every variable must be documented in `.env.example`.

Never include real secret values.

---

# 31. Configuration

Use typed configuration models.

Configuration must be loaded once through a dedicated settings layer.

Avoid reading environment variables directly throughout the codebase.

---

# 32. Docker Standards

## 32.1 Images

Pin base image versions.

Avoid:

```dockerfile
FROM python:latest
```

Prefer:

```dockerfile
FROM python:3.13-slim
```

with an appropriate pinned version strategy (DEC-034).

---

## 32.2 Multi-Stage Builds

Use multi-stage builds where they reduce final image size or remove build dependencies.

---

## 32.3 Containers

Containers must run as non-root where practical.

---

## 32.4 Health Checks

Each long-running service must provide a meaningful health check.

A process merely running is not sufficient if its dependencies are unavailable.

---

## 32.5 Volumes

Runtime data must use documented volumes.

Do not write persistent state inside ephemeral container layers.

---

## 32.6 Startup

The project must start using:

```bash
docker compose up --build
```

No undocumented manual step should be required.

---

# 33. Makefile Standards

The Makefile should expose consistent commands.

Suggested commands:

```text
make up
make down
make build
make logs
make test
make test-backend
make test-frontend
make lint
make format
make migrate
make shell-backend
make shell-worker
```

Commands should work from the repository root.

---

# 34. Git Standards

## 34.1 Branches

Suggested naming:

```text
feature/<description>
fix/<description>
refactor/<description>
docs/<description>
```

Examples:

```text
feature/project-foundation
fix/oauth-state-validation
docs/google-api-scope-decision
```

---

## 34.2 Commit Messages

Use Conventional Commits.

Examples:

```text
feat(auth): implement OAuth callback validation
fix(worker): prevent duplicate upload during retry
docs(api): document Drive scope decision
test(cleanup): cover timeout reconciliation
refactor(database): isolate migration repository
```

---

## 34.3 Commit Scope

Each commit should represent one logical change.

Avoid mixing:

- formatting;
- feature implementation;
- unrelated refactoring;
- documentation changes from another feature.

Documentation related to the same feature may be committed together.

---

## 34.4 Forbidden Commits

Never commit:

- secrets;
- tokens;
- `.env`;
- media files containing private content;
- local SQLite databases;
- generated logs;
- temporary files;
- test account credentials.

---

# 35. Pull Request or Phase Review Standards

Every phase review should include:

- summary;
- implemented requirements;
- files changed;
- architecture impact;
- database impact;
- security impact;
- tests executed;
- coverage;
- known limitations;
- documentation updates;
- pending decisions.

---

# 36. Documentation Synchronization

Code changes that affect behavior must update the relevant documentation.

Examples:

| Change | Document |
|---|---|
| Product behavior | `01-product.md` |
| Requirement | `02-requisitos.md` |
| Architecture | `03-arquitetura.md` |
| Docker | `04-docker.md` |
| Database | `05-modelo-dados.md` |
| Workflow | `06-fluxos.md` |
| Roadmap | `07-roadmap.md` |
| Tests | `08-testes.md` |
| Google API | `09-google-api.md` |
| Coding convention | `10-coding-standards.md` |
| Architectural decision | `DECISIONS.md` |
| Progress | `TASKS.md` |

---

# 37. Performance Standards

Prefer:

- streaming;
- pagination;
- bounded concurrency;
- batch operations when safe;
- selective database fields;
- indexed queries;
- incremental persistence.

Avoid:

- reading complete videos into memory;
- unbounded parallel uploads;
- polling without limits;
- N+1 queries;
- large JSON responses without pagination.

---

# 38. Resource Cleanup

All temporary resources must be cleaned after use.

This includes:

- temporary media files;
- incomplete downloads;
- abandoned upload sessions when possible;
- expired session data;
- stale worker leases;
- old export files according to retention policy.

Cleanup failures must be logged and persisted when relevant.

---

# 39. Feature Flags

Feature flags should only be introduced when necessary.

Flags must:

- have a clear owner;
- have a removal plan;
- default safely;
- be documented;
- be tested in both states when critical.

---

# 40. Backward Compatibility

API or schema changes must consider persisted local installations.

Avoid breaking existing databases without migration.

Changes to public API responses require explicit review.

---

# 41. State Machines

Migration, folder, item and job states must use the state machines defined in `05-modelo-dados.md`.

Do not add a state directly in code without updating:

- data model;
- workflows;
- tests;
- documentation;
- migration if needed.

---

# 42. Destructive Operations

Destructive or semi-destructive operations require explicit safeguards.

For Drive Trash:

- user confirmation;
- upload success persisted;
- media item ID persisted;
- ownership verified;
- audit event created;
- current state validated;
- retry safety preserved.

No implementation may bypass these conditions.

---

# 43. Code Review Checklist

Before considering a task complete, verify:

- [ ] The implementation matches documentation.
- [ ] The current roadmap phase was respected.
- [ ] No future phase was implemented.
- [ ] Layer boundaries were respected.
- [ ] Types are explicit.
- [ ] Errors are normalized.
- [ ] Sensitive data is protected.
- [ ] Multi-user isolation is enforced.
- [ ] Tests were added.
- [ ] Tests pass.
- [ ] Lint passes.
- [ ] Formatting passes.
- [ ] Documentation was updated.
- [ ] `TASKS.md` was updated.
- [ ] New decisions were recorded.
- [ ] No critical TODO remains.
- [ ] No unused code remains.
- [ ] No unnecessary dependency was added.
- [ ] Docker still builds and starts.

---

# 44. Definition of Code Complete

A code task is complete only when:

1. implementation is finished;
2. automated tests exist;
3. tests pass;
4. linting passes;
5. type checking passes;
6. formatting is correct;
7. security concerns are addressed;
8. documentation is synchronized;
9. task status is updated;
10. the result is reviewed against acceptance criteria.

Writing code alone does not complete a task.

---

# 45. Claude Code Working Rules

Claude Code must:

1. read the relevant documentation before editing;
2. identify the current roadmap phase;
3. inspect existing implementation;
4. explain the plan;
5. list impacted files;
6. implement only the approved scope;
7. run relevant tests;
8. run lint and type checks;
9. update documentation;
10. update `TASKS.md`;
11. record decisions when required;
12. provide a completion report;
13. stop before starting another phase.

Claude Code must not:

- silently introduce architecture changes;
- add unapproved major dependencies;
- skip failing tests;
- invent provider behavior;
- expose secrets;
- implement future roadmap phases;
- modify unrelated files without justification;
- mark tasks complete without evidence.

---

# 46. Exception Process

A coding standard may be temporarily violated only when:

1. the constraint is documented;
2. the reason is technically justified;
3. alternatives were evaluated;
4. the impact is understood;
5. approval is obtained;
6. the decision is recorded in `DECISIONS.md`;
7. a follow-up task is created when necessary.

Unrecorded exceptions are not allowed.

---

# 47. Enforcement

These standards are enforced through:

- code review;
- automated linting;
- formatting;
- type checking;
- automated tests;
- Docker validation;
- phase review;
- documentation review;
- Claude Code instructions.

The project must not rely only on manual discipline.

---

# 48. Final Principles

The project must remain:

```text
Safe
Explicit
Testable
Recoverable
Maintainable
Documented
Consistent
```

When two implementation options are valid, prefer the one that:

1. reduces risk;
2. improves clarity;
3. preserves data;
4. supports recovery;
5. is easier to test;
6. introduces fewer dependencies;
7. remains aligned with the documented architecture.

Quality and data safety take priority over implementation speed.