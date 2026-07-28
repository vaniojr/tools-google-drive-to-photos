# 04 - Docker Architecture and Local Environment

# Google Drive → Google Photos Migrator

**Version:** 1.0  
**Status:** Draft

---

# 1. Purpose

This document defines the Docker architecture, container responsibilities, local development environment, persistent volumes, networking, configuration, health checks and operational commands for the Google Drive → Google Photos Migrator.

The complete application must run through Docker Compose.

The host machine should require only:

- Docker Desktop
- Docker Compose
- Git
- A web browser

The host must not require local installation of:

- Python
- Node.js
- npm
- SQLite
- FastAPI
- React dependencies

---

# 2. Docker-First Principle

All application components must run inside containers.

The default startup command must be:

```bash
docker compose up --build
```

This command must:

1. Build the required images.
2. Create the internal network.
3. Create persistent volumes.
4. Run database migrations.
5. Start the backend.
6. Start the worker.
7. Start the frontend.
8. Expose the local application.

Expected local addresses:

```text
Frontend:
http://localhost:3000

Backend API:
http://localhost:8000

OpenAPI documentation:
http://localhost:8000/docs

Backend health:
http://localhost:8000/health/live
```

---

# 3. Docker Services

The MVP must contain three main services:

```text
frontend
backend
worker
```

Architecture:

```text
┌──────────────────────────────┐
│          Browser             │
│    http://localhost:3000     │
└──────────────┬───────────────┘
               │ HTTP
┌──────────────▼───────────────┐
│          Frontend            │
│       React + Vite           │
└──────────────┬───────────────┘
               │ REST (SSE deferred — DEC-070)
┌──────────────▼───────────────┐
│           Backend            │
│          FastAPI             │
└───────┬───────────────┬──────┘
        │               │
        │ SQLite        │ Jobs
        │               │
┌───────▼───────┐ ┌─────▼─────────┐
│ Persistent DB │ │     Worker     │
└───────────────┘ └─────┬─────────┘
                        │
             ┌──────────▼──────────┐
             │ Google Drive API    │
             │ Google Photos API   │
             └─────────────────────┘
```

---

# 4. Frontend Service

## 4.1 Responsibilities

The `frontend` service is responsible for:

- Rendering the user interface.
- Google Drive folder navigation.
- Folder selection.
- Drag and drop interaction.
- Dry run visualization.
- Progress monitoring.
- Migration history.
- Retry controls.
- Error and unsupported file reports.

The frontend must never communicate directly with Google APIs.

All external integrations must pass through the backend.

---

## 4.2 Technology

Recommended stack:

```text
React
TypeScript
Vite
Tailwind CSS
TanStack Query
React Router
Vitest
React Testing Library
```

---

## 4.3 Port

Development port:

```text
3000
```

Port mapping:

```yaml
ports:
  - "3000:3000"
```

---

## 4.4 Development Behavior

The development container should support:

- Hot reload.
- Source code bind mount.
- Dependency cache in a Docker volume.
- Automatic restart after code changes.

The frontend must listen on:

```text
0.0.0.0
```

Listening only on `localhost` inside the container would prevent access from the host.

---

## 4.5 API Access

The browser communicates with the backend using:

```text
http://localhost:8000
```

An environment variable should define the public API URL:

```dotenv
VITE_API_BASE_URL=http://localhost:8000
```

The Docker service name must not be exposed to browser-side JavaScript.

The following address works only between containers:

```text
http://backend:8000
```

---

# 5. Backend Service

## 5.1 Responsibilities

The `backend` service is responsible for:

- REST API.
- Google OAuth 2.0.
- User sessions.
- Business use cases.
- Migration creation.
- Dry run requests.
- Queue creation.
- Database access.
- Google Drive navigation.
- Google Photos album listing.
- Progress event delivery.
- CSV export.
- Health checks.

Long-running migrations must not run inside HTTP requests.

They must be delegated to the worker.

---

## 5.2 Technology

Recommended stack:

```text
Python
FastAPI
Uvicorn
SQLAlchemy 2
Alembic
Pydantic
HTTPX
pytest
Ruff
```

---

## 5.3 Port

Backend port:

```text
8000
```

Port mapping:

```yaml
ports:
  - "8000:8000"
```

---

## 5.4 Startup Sequence

The backend startup must:

1. Validate required environment variables.
2. Confirm access to the persistent database.
3. Apply Alembic migrations.
4. Start the FastAPI server.
5. Expose liveness and readiness endpoints.

Suggested startup command:

```bash
alembic upgrade head &&
uvicorn app.main:app \
  --host 0.0.0.0 \
  --port 8000
```

In development:

```bash
alembic upgrade head &&
uvicorn app.main:app \
  --host 0.0.0.0 \
  --port 8000 \
  --reload
```

The migration step is not optional in development either: SS2 requires `docker compose up --build` to run database migrations regardless of environment, and the readiness endpoint depends on `alembic_version` existing. Phase 0 confirmed that omitting it here left a fresh `docker compose up --build` permanently unhealthy on first run.

---

# 6. Worker Service

## 6.1 Responsibilities

The `worker` service is responsible for:

- Reading persistent jobs.
- Running folder inventory.
- Creating Google Photos albums.
- Downloading or streaming files from Drive.
- Uploading media to Google Photos.
- Creating media items.
- Associating media with albums.
- Validating external responses.
- Persisting checkpoints.
- Moving source files to Drive Trash.
- Retrying transient failures.
- Updating progress.
- Cleaning temporary files.

---

## 6.2 Image Reuse

The worker should use the same Docker image as the backend.

Example:

```yaml
worker:
  build:
    context: ./backend
  command: python -m app.worker.main
```

This avoids duplicated dependencies and inconsistent runtime environments. The module path matches the `backend/app/worker/` package (`03-arquitetura.md` §11, DEC-031).

---

## 6.3 Public Access

The worker must not expose public ports.

It communicates through:

- SQLite.
- Internal Docker network.
- Google APIs.

---

## 6.4 Graceful Shutdown

The worker must handle shutdown signals.

On shutdown:

1. Stop claiming new jobs.
2. Finish or safely checkpoint the current atomic operation.
3. Release job leases.
4. Remove temporary files when safe.
5. Exit without corrupting migration state.

---

# 7. Database Strategy

## 7.1 SQLite

SQLite is the database selected for the MVP.

Reasons:

- Simple local operation.
- No dedicated database container required.
- Easy backup.
- Easy inspection.
- Sufficient for one local application instance.
- Compatible with Docker volumes.

---

## 7.2 Persistent Path

Recommended internal path:

```text
/data/app.db
```

Recommended database URL:

```dotenv
DATABASE_URL=sqlite:////data/app.db
```

The four slashes are intentional because the database path is absolute.

---

## 7.3 Persistent Volume

Example:

```yaml
volumes:
  app_db:
```

Mounted by backend and worker:

```yaml
volumes:
  - app_db:/data
```

---

## 7.4 SQLite Configuration

Recommended settings:

- WAL mode.
- Foreign keys enabled.
- Busy timeout.
- Short transactions.
- Controlled worker concurrency.
- Single migration process.

Example initialization:

```sql
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;
PRAGMA busy_timeout=5000;
```

---

## 7.5 Concurrency Limitation

SQLite is appropriate for the MVP, but write operations must be controlled.

The application should:

- avoid long database transactions;
- avoid excessive parallel writes;
- use a limited number of worker tasks;
- persist checkpoints frequently;
- retry temporary database locks.

Default upload concurrency:

```dotenv
UPLOAD_CONCURRENCY=2
```

---

# 8. Docker Volumes

The application should use the following named volumes:

```text
app_db
app_exports
app_temp
app_logs
frontend_node_modules
```

---

## 8.1 Database Volume

Purpose:

- SQLite database.
- WAL and journal files.
- Persistent migration state.
- User and OAuth metadata.

Internal path:

```text
/data
```

---

## 8.2 Export Volume

Purpose:

- CSV reports.
- Failure reports.
- Manual action reports.
- Migration summaries.

Internal path:

```text
/var/app/exports
```

---

## 8.3 Temporary Volume

Purpose:

- Temporary downloads.
- Streaming buffers.
- Large media staging.
- Incomplete transfer artifacts.

Internal path:

```text
/var/app/temp
```

Temporary files must be deleted after:

- successful migration;
- permanent failure;
- cancellation;
- expiration cleanup.

---

## 8.4 Log Volume

Purpose:

- Backend logs.
- Worker logs.
- Audit-friendly local records.

Internal path:

```text
/var/app/logs
```

Logs must also be written to standard output so that the following command remains useful:

```bash
docker compose logs -f
```

---

## 8.5 Frontend Dependency Volume

Purpose:

- Prevent the host bind mount from replacing container-installed dependencies.

Example:

```yaml
volumes:
  - ./frontend:/app
  - frontend_node_modules:/app/node_modules
```

---

# 9. Docker Network

A private Compose network must connect the services.

Example:

```yaml
networks:
  app_network:
    driver: bridge
```

All services join the same internal network.

Internal service addresses:

```text
http://frontend:3000
http://backend:8000
```

The worker communicates with the backend only when necessary.

The preferred worker coordination mechanism is the persistent job queue in SQLite.

---

# 10. Docker Compose Structure

Recommended files:

```text
compose.yaml
compose.dev.yaml
```

---

## 10.1 `compose.yaml`

Contains the stable base configuration:

- services;
- images;
- ports;
- volumes;
- networks;
- health checks;
- environment variables;
- restart policies;
- dependencies.

---

## 10.2 `compose.dev.yaml`

Contains development-specific behavior:

- source bind mounts;
- hot reload;
- development commands;
- debug configuration;
- relaxed restart behavior.

Development startup:

```bash
docker compose -f compose.yaml -f compose.dev.yaml up --build
```

A Makefile may simplify this to:

```bash
make dev
```

---

# 11. Recommended Compose Definition

The implementation may adjust exact commands, but it should follow this structure:

```yaml
services:
  frontend:
    build:
      context: ./frontend
      target: development
    ports:
      - "3000:3000"
    environment:
      VITE_API_BASE_URL: ${VITE_API_BASE_URL:-http://localhost:8000}
    volumes:
      - ./frontend:/app
      - frontend_node_modules:/app/node_modules
    depends_on:
      backend:
        condition: service_healthy
    networks:
      - app_network

  backend:
    build:
      context: ./backend
      target: development
    ports:
      - "8000:8000"
    env_file:
      - .env
    environment:
      DATABASE_URL: sqlite:////data/app.db
      TEMP_DIR: /var/app/temp
      EXPORT_DIR: /var/app/exports
      LOG_DIR: /var/app/logs
    volumes:
      - ./backend:/app
      - app_db:/data
      - app_temp:/var/app/temp
      - app_exports:/var/app/exports
      - app_logs:/var/app/logs
    healthcheck:
      test:
        [
          "CMD",
          "python",
          "-c",
          "import urllib.request; urllib.request.urlopen('http://localhost:8000/health/ready')"
        ]
      interval: 10s
      timeout: 5s
      retries: 5
      start_period: 20s
    networks:
      - app_network

  worker:
    build:
      context: ./backend
      target: development
    command: python -m app.worker.main
    env_file:
      - .env
    environment:
      DATABASE_URL: sqlite:////data/app.db
      TEMP_DIR: /var/app/temp
      EXPORT_DIR: /var/app/exports
      LOG_DIR: /var/app/logs
    volumes:
      - ./backend:/app
      - app_db:/data
      - app_temp:/var/app/temp
      - app_exports:/var/app/exports
      - app_logs:/var/app/logs
    healthcheck:
      test: ["CMD", "python", "-m", "app.worker.healthcheck"]
      interval: 15s
      timeout: 5s
      retries: 5
      start_period: 20s
    depends_on:
      backend:
        condition: service_healthy
    networks:
      - app_network

volumes:
  app_db:
  app_temp:
  app_exports:
  app_logs:
  frontend_node_modules:

networks:
  app_network:
    driver: bridge
```

This example is a reference, not the final implementation.

---

# 12. Dockerfiles

## 12.1 Frontend Dockerfile

The frontend Dockerfile should use multiple stages.

Suggested stages:

```text
base
development
build
production
```

Example structure:

```dockerfile
FROM node:22-alpine AS base

WORKDIR /app

COPY package*.json ./

RUN npm ci

FROM base AS development

COPY . .

EXPOSE 3000

CMD ["npm", "run", "dev", "--", "--host", "0.0.0.0"]

FROM base AS build

COPY . .

RUN npm run build

FROM nginx:alpine AS production

COPY --from=build /app/dist /usr/share/nginx/html
```

The exact supported Node.js LTS version must be selected during implementation.

---

## 12.2 Backend Dockerfile

The backend Dockerfile should use multiple stages where useful.

Suggested stages:

```text
base
development
test
production
```

Example structure:

```dockerfile
FROM python:3.13-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

COPY pyproject.toml ./

RUN pip install --no-cache-dir .

FROM base AS development

COPY . .

CMD [
  "uvicorn",
  "app.main:app",
  "--host",
  "0.0.0.0",
  "--port",
  "8000",
  "--reload"
]
```

The exact supported Python version must be validated against all required libraries before implementation.

---

# 13. Non-Root Containers

Containers should run as non-root whenever possible.

The Dockerfiles should:

1. Create an application user.
2. Assign ownership of application directories.
3. Run processes with that user.
4. Ensure persistent volumes remain writable.

Example concept:

```dockerfile
RUN addgroup --system appgroup \
    && adduser --system --ingroup appgroup appuser

RUN chown -R appuser:appgroup /app

USER appuser
```

Volume permissions must be tested on macOS Docker Desktop.

---

# 14. Environment Variables

The project must provide:

```text
.env.example
```

The developer creates:

```text
.env
```

The real `.env` must be ignored by Git.

---

## 14.1 Application Variables

```dotenv
APP_ENV=development
APP_NAME=Google Drive to Photos Migrator

FRONTEND_URL=http://localhost:3000
BACKEND_URL=http://localhost:8000
VITE_API_BASE_URL=http://localhost:8000

DATABASE_URL=sqlite:////data/app.db
```

---

## 14.2 Google OAuth Variables

```dotenv
GOOGLE_CLIENT_ID=
GOOGLE_CLIENT_SECRET=
GOOGLE_REDIRECT_URI=http://localhost:8000/api/auth/google/callback
```

---

## 14.3 Security Variables

```dotenv
SESSION_SECRET=
TOKEN_ENCRYPTION_KEY=
```

These values must be strong and unique.

`SESSION_SECRET` is reserved for a future signing use; it is not read by the
opaque-token session design implemented in Phase 1 (DEC-044). If it starts
being consumed, any strong random string works:

```bash
openssl rand -base64 48
```

`TOKEN_ENCRYPTION_KEY` encrypts OAuth tokens with Fernet (DEC-040), which
requires a 32-byte key encoded as URL-safe base64 — `openssl rand -base64`
uses the standard (non-URL-safe) alphabet and does not reliably produce a
valid Fernet key. Generate it with:

```bash
docker compose run --rm backend python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

---

## 14.4 Worker Variables

```dotenv
UPLOAD_CONCURRENCY=2
MAX_RETRIES=5
JOB_POLL_INTERVAL_SECONDS=2
JOB_LEASE_SECONDS=120
WORKER_HEARTBEAT_SECONDS=15
WORKER_HEALTH_TIMEOUT_SECONDS=60
PHOTOS_RATE_LIMIT_COOLDOWN_SECONDS=300
```

`MAX_RETRIES` bounds business-level retries of a whole job or migration item. It is distinct from `GOOGLE_MAX_RETRIES` (`09-google-api.md` §62), which bounds HTTP-level retries of a single outbound call within one job attempt (DEC-039). `WORKER_HEALTH_TIMEOUT_SECONDS` is the staleness threshold used by the worker healthcheck command (DEC-037). `PHOTOS_RATE_LIMIT_COOLDOWN_SECONDS` is distinct from both: it bounds how long the worker pauses *claiming new* `process_media_item`/`create_album` jobs after Google rate-limits the Photos API, so a still-exhausted quota does not get hammered by every new item in the queue (`09-google-api.md` §62, DEC-073).

---

## 14.5 Storage Variables

```dotenv
TEMP_DIR=/var/app/temp
EXPORT_DIR=/var/app/exports
LOG_DIR=/var/app/logs
MAX_TEMP_STORAGE_GB=20
```

---

## 14.6 Logging Variables

```dotenv
LOG_LEVEL=INFO
LOG_FORMAT=json
```

---

# 15. Secret Management

For the local MVP, secrets may be loaded from `.env`.

Rules:

- `.env` must never be committed.
- `.env.example` contains only empty placeholders.
- Client secrets must not be included in Docker images.
- OAuth tokens must not be passed to the frontend.
- Refresh tokens stored in SQLite must be encrypted.
- Secrets must not be printed during container startup.
- Docker build arguments must not contain secrets.

Future deployments may use:

- Docker secrets.
- Cloud secret managers.
- Kubernetes secrets.

---

# 16. Health Checks

## 16.1 Backend Liveness

Endpoint:

```text
GET /health/live
```

Purpose:

- Confirm that the process is running.

Expected response:

```json
{
  "status": "alive"
}
```

---

## 16.2 Backend Readiness

Endpoint:

```text
GET /health/ready
```

Purpose:

- Confirm database access.
- Confirm schema migration compatibility.
- Confirm required configuration.

Expected response:

```json
{
  "status": "ready"
}
```

Readiness should not depend on Google APIs being available at every check.

---

## 16.3 Worker Health

The worker should persist:

- worker ID;
- startup timestamp;
- last heartbeat;
- current job;
- status.

The worker container health check runs `python -m app.worker.healthcheck`, a CLI command that reads `last_heartbeat_at` for this worker from the `workers` table and exits 0 only when it is within `WORKER_HEALTH_TIMEOUT_SECONDS` (DEC-037). The worker has no HTTP port, so this replaces the HTTP-based check used by the backend.

---

## 16.4 Frontend Health

Development:

- confirm that the Vite server responds.

Production:

- confirm that the static web server responds.

---

# 17. Service Dependencies

`depends_on` controls startup order but does not guarantee application readiness unless health conditions are used.

Required sequence:

```text
Backend healthy

↓

Worker starts

↓

Frontend becomes available
```

The worker must also tolerate backend or database temporary unavailability.

---

# 18. Database Migrations

Alembic must manage database schema versions.

Migrations should run before the backend becomes ready.

Possible strategies:

## Strategy A — Backend startup migration

Backend executes:

```bash
alembic upgrade head
```

before starting FastAPI.

Suitable for the local MVP.

## Strategy B — Dedicated migration service

A temporary Compose service applies migrations.

Useful for future production environments.

The MVP should begin with Strategy A unless concurrent startup creates issues.

---

# 19. Temporary File Handling

Large media files may require temporary local storage.

Rules:

- Generate unique temporary names.
- Do not trust source filenames as filesystem paths.
- Sanitize extensions.
- Store temporary files only inside the configured directory.
- Do not retain completed files.
- Remove abandoned files periodically.
- Do not load large files entirely into memory.
- Validate available disk space when possible.
- Avoid sharing temporary paths with the frontend.

Suggested structure:

```text
/var/app/temp/
└── migrations/
    └── {migration_id}/
        └── {item_id}.tmp
```

---

# 20. Logging

Containers must log to:

```text
stdout
stderr
```

Optional persisted copies may be written to:

```text
/var/app/logs
```

Log commands:

```bash
docker compose logs -f

docker compose logs -f backend

docker compose logs -f worker

docker compose logs -f frontend
```

Logs must not contain:

- Google access tokens.
- Google refresh tokens.
- OAuth authorization codes.
- Client secrets.
- Cookie contents.
- File binary contents.
- Authorization headers.

---

# 21. Restart Policies

Recommended local policy:

```yaml
restart: unless-stopped
```

During active development, the policy may be omitted to make errors easier to inspect.

The worker must recover abandoned jobs after restart through job leasing and persisted state.

---

# 22. Resource Management

The application should support optional resource limits.

Example:

```yaml
deploy:
  resources:
    limits:
      memory: 1G
```

Docker Compose resource behavior differs by environment, so limits must be tested.

The worker must independently limit:

- concurrent downloads;
- concurrent uploads;
- temporary disk usage;
- retry frequency.

---

# 23. Development Commands

## Start

```bash
docker compose up --build
```

Detached mode:

```bash
docker compose up --build -d
```

---

## Stop

```bash
docker compose down
```

---

## Stop and remove volumes

Destructive command:

```bash
docker compose down -v
```

This command deletes local application data and must be clearly documented.

---

## View status

```bash
docker compose ps
```

---

## View logs

```bash
docker compose logs -f
```

---

## Rebuild one service

```bash
docker compose build backend
```

---

## Restart worker

```bash
docker compose restart worker
```

`restart` only stops and starts the existing container process; it does not
re-read `.env`. After changing `.env` (for example, adding real
`GOOGLE_CLIENT_ID`/`GOOGLE_CLIENT_SECRET`), recreate the container instead:

```bash
docker compose up -d
```

`up -d` detects the changed configuration and recreates only the affected
services.

---

## Open backend shell

```bash
docker compose exec backend sh
```

---

## Open frontend shell

```bash
docker compose exec frontend sh
```

---

# 24. Test Commands

## Backend tests

```bash
docker compose exec backend pytest
```

---

## Backend lint

```bash
docker compose exec backend ruff check .
```

---

## Backend format validation

```bash
docker compose exec backend ruff format --check .
```

---

## Frontend tests

```bash
docker compose exec frontend npm test
```

---

## Frontend lint

```bash
docker compose exec frontend npm run lint
```

---

## Frontend build

```bash
docker compose exec frontend npm run build
```

---

## All tests

A Makefile should provide:

```bash
make test
```

---

# 25. Makefile

Recommended commands:

```makefile
up:
	docker compose up --build

dev:
	docker compose -f compose.yaml -f compose.dev.yaml up --build

down:
	docker compose down

logs:
	docker compose logs -f

ps:
	docker compose ps

test:
	docker compose exec backend pytest
	docker compose exec frontend npm test

lint:
	docker compose exec backend ruff check .
	docker compose exec frontend npm run lint

migrate:
	docker compose exec backend alembic upgrade head

migration:
	docker compose exec backend alembic revision --autogenerate

shell-backend:
	docker compose exec backend sh

shell-frontend:
	docker compose exec frontend sh
```

Targets using tabs must preserve valid Makefile indentation.

---

# 26. Backup and Restore

## 26.1 SQLite Backup

The application should provide a script or documented command to safely back up SQLite.

Do not copy an actively written database file without considering WAL state.

A safe backup should use SQLite's backup mechanism.

Expected future command:

```bash
make backup
```

Backup contents should include:

- SQLite database.
- Relevant exported reports.
- Application metadata.

OAuth credentials in the backup remain encrypted.

---

## 26.2 Restore

Restore must:

1. Stop backend and worker.
2. Restore the database.
3. Confirm file permissions.
4. Apply pending migrations.
5. Restart services.
6. Verify readiness.

---

# 27. Volume Inspection

List volumes:

```bash
docker volume ls
```

Inspect database volume:

```bash
docker volume inspect app_db
```

The real generated volume name may include the Compose project prefix.

Users should not manually edit SQLite files inside Docker volumes while services are running.

---

# 28. macOS Considerations

The initial development environment is macOS with Docker Desktop.

Considerations:

- Bind mounts may be slower than Linux.
- Large media should preferably use Docker named volumes.
- Source code can use bind mounts for hot reload.
- File permissions must be tested with non-root users.
- Docker Desktop storage capacity must be monitored.
- Temporary media may consume significant disk space.
- The application should display available temporary storage when possible.

---

# 29. Production-Like Local Profile

A future local production profile may use:

```text
frontend: Nginx serving built assets
backend: Uvicorn without reload
worker: fixed runtime
named volumes: persistence
```

Possible command:

```bash
docker compose --profile production up --build -d
```

This profile is optional and should only be implemented after the development environment is stable.

---

# 30. Docker Security Rules

The project must follow these rules:

- Use official base images.
- Prefer slim or Alpine images where compatible.
- Pin major runtime versions.
- Avoid unnecessary packages.
- Run as non-root.
- Do not expose the worker.
- Do not copy `.env` into images.
- Do not use secrets as build arguments.
- Add `.dockerignore`.
- Remove package manager caches.
- Keep images reproducible.
- Scan dependencies and images when possible.
- Never mount the Docker socket inside application containers.

---

# 31. `.dockerignore`

## Backend example

```text
__pycache__
*.pyc
.pytest_cache
.ruff_cache
.venv
.env
.git
logs
exports
temp
data
```

## Frontend example

```text
node_modules
dist
coverage
.env
.git
npm-debug.log
```

---

# 32. Docker Definition of Done

The Docker environment is considered complete when:

- `docker compose up --build` succeeds.
- Frontend is available on port `3000`.
- Backend is available on port `8000`.
- OpenAPI documentation is available.
- Worker starts and reports a healthy heartbeat.
- SQLite persists after container recreation.
- Source code hot reload works in development.
- Backend and frontend tests run inside containers.
- Database migrations execute successfully.
- No secrets exist in the images.
- No Google tokens appear in logs.
- Worker has no public port.
- Health checks report correct status.
- `docker compose down` stops the project cleanly.
- Restarting Docker does not lose migration history.
- Temporary files can be cleaned safely.
- Documentation contains all required commands.

---

# 33. Final Docker Decisions

## Adopted for MVP

- Docker Compose.
- Three services: frontend, backend and worker.
- SQLite stored in a named volume.
- Shared backend image for API and worker.
- Source bind mounts for development.
- Named volumes for database and temporary media.
- Backend-only OAuth.
- Health checks.
- Non-root containers where possible.
- Logs through stdout and optional persistent volume.

## Deferred

- PostgreSQL container.
- Redis.
- Celery.
- RabbitMQ.
- Kubernetes.
- Public cloud deployment.
- Reverse proxy.
- HTTPS for localhost.
- Multiple worker replicas.
- External observability stack.

These items must only be introduced when justified by actual project requirements.