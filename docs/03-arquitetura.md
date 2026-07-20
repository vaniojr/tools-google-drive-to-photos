# 03 - Software Architecture

# Google Drive → Google Photos Migrator

**Version:** 1.0  
**Status:** Draft

---

# 1. Purpose

This document defines the complete software architecture of the Google Drive → Google Photos Migrator.

The architecture has been designed to prioritize:

- Simplicity
- Security
- Maintainability
- Scalability
- Fault tolerance
- Incremental development

The MVP should remain lightweight while allowing future evolution without major refactoring.

---

# 2. High-Level Architecture

The application follows a layered **Clean Architecture**.

```text
┌───────────────────────────────┐
│         React Frontend        │
└──────────────┬────────────────┘
               │ REST (SSE deferred — DEC-070)
┌──────────────▼────────────────┐
│         FastAPI Backend       │
└──────────────┬────────────────┘
               │
      Application Layer
               │
      Domain / Business Rules
               │
 Infrastructure / Integrations
               │
 ┌──────────┬────────────┬────────────┐
 │SQLite DB │Google Drive│GooglePhotos│
 └──────────┴────────────┴────────────┘
               │
        Background Worker
```

---

# 3. Architectural Principles

The project adopts the following principles:

- Clean Architecture
- SOLID
- Separation of Concerns
- Dependency Injection
- Repository Pattern
- Adapter Pattern
- Event-driven background processing
- Docker First
- API First
- Test First (when possible)

---

# 4. System Components

## Frontend

Responsibilities:

- User Interface
- Folder navigation
- Album visualization
- Authentication flow
- Progress monitoring
- Drag & Drop
- Reports
- Retry operations

The frontend never communicates directly with Google APIs.

All communication occurs through the backend.

---

## Backend API

Responsibilities:

- REST API
- OAuth
- Business Rules
- Validation
- Migration creation
- Database access
- Job creation
- Progress notification

No long-running upload should execute inside HTTP requests.

Uploads are delegated to the Worker.

---

## Worker

Responsibilities:

- Process migration queue
- Create albums
- Upload media
- Validate uploads
- Move originals to Drive Trash
- Update migration state
- Retry failures

The Worker is stateless.

All state must be persisted in SQLite.

---

## SQLite

Responsibilities:

- Users
- Tokens
- Albums
- Migration history
- File history
- Job queue
- Audit logs

SQLite is sufficient for MVP.

Repository interfaces should allow future PostgreSQL migration.

---

## Google Drive Adapter

Responsible for:

- Authentication
- Folder browsing
- File metadata
- File download
- Move to Trash

No business logic belongs here.

---

## Google Photos Adapter

Responsible for:

- Album creation
- Album lookup
- Upload bytes
- Create Media Items
- Associate media to album

No business rules belong here.

---

# 5. Layered Architecture

```text
Presentation

↓

Application

↓

Domain

↓

Infrastructure
```

---

## Presentation Layer

Contains:

- React pages
- Components
- Controllers
- API clients

Never contains business rules.

---

## Application Layer

Contains:

- Use Cases
- Commands
- Queries
- Services
- DTOs

Coordinates business operations.

---

## Domain Layer

Contains:

- Entities
- Value Objects
- Domain Services
- Business Rules
- State Machines

The Domain Layer must not depend on external libraries.

---

## Infrastructure Layer

Contains:

- Database
- Google APIs
- Queue
- Logging
- OAuth
- Repositories

Infrastructure depends on Domain.

Never the opposite.

---

# 6. Technology Stack

## Frontend

- React
- TypeScript
- Vite
- Tailwind CSS
- TanStack Query
- React Router
- React DnD (or equivalent)

---

## Backend

- Python
- FastAPI
- SQLAlchemy
- Alembic
- Pydantic
- Uvicorn

---

## Database

SQLite

Future support:

- PostgreSQL

---

## Testing

Python

- pytest

Frontend

- Vitest
- React Testing Library

---

## Formatting

Python

- Ruff
- Black

TypeScript

- ESLint
- Prettier

---

# 7. Docker Architecture

Entire application runs in Docker.

```text
┌─────────────────────┐
│      Frontend       │
└─────────┬───────────┘
          │
┌─────────▼───────────┐
│      Backend API    │
└─────────┬───────────┘
          │
┌─────────▼───────────┐
│       Worker        │
└─────────┬───────────┘
          │
┌─────────▼───────────┐
│      SQLite         │
└─────────────────────┘
```

---

# 8. Docker Services

## frontend

Responsibilities

- React
- UI

Port

```
3000
```

---

## backend

Responsibilities

- REST API
- OAuth
- Business Rules

Port

```
8000
```

---

## worker

Responsibilities

- Background jobs

No exposed ports.

---

# 9. Docker Volumes

Persistent volumes

```
database/

logs/

exports/

temp/
```

These directories must survive container recreation.

---

# 10. Docker Networks

Single internal Docker network.

Only:

Frontend

↓

Backend

↓

Worker

Backend exposes HTTP.

Worker has no public endpoint.

---

# 11. Folder Structure

This tree is the single authoritative repository structure (see DEC-031). `10-coding-standards.md` §4 must mirror it exactly.

```text
project/

│
├── compose.yaml
├── compose.dev.yaml
├── Makefile
├── README.md
├── CLAUDE.md
├── PROMPT.md
├── TASKS.md
├── DECISIONS.md
├── .env.example
├── .gitignore
│
├── docs/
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

`worker/` is a module inside `backend/app/`, not a top-level project, because it shares the backend's dependencies and Docker image (§6.2). There is no top-level `database/` folder: SQLite is stored only in the named Docker volume `app_db` (`04-docker.md` §8.1), never bind-mounted into the repository.

---

# 12. Domain Modules

The application should be divided into modules.

```
Authentication

Drive

Photos

Migration

Worker

History

Reports (Exports)

Dashboard (summary, worker status, audit timeline)

Settings
```

Each module owns its own:

- Services
- DTOs
- Use Cases
- Tests

---

# 13. Data Flow

```text
User

↓

Frontend

↓

Backend

↓

SQLite

↓

Worker

↓

Google Drive

↓

Google Photos

↓

SQLite

↓

Frontend
```

---

# 14. Upload Flow

```
Select Folder

↓

Dry Run

↓

Confirm

↓

Create Album

↓

Download File

↓

Upload Bytes

↓

Create Media Item

↓

Validate

↓

Persist

↓

Move Original to Trash

↓

Update Progress
```

---

# 15. Event Flow

The Worker generates events.

Examples

```
Migration Started

Folder Started

Album Created

Upload Started

Upload Finished

Retry

Cleanup

Completed

Failed
```

Frontend listens to events through:

- Server Sent Events (preferred) — **deferred past Phase 9 (DEC-070)**; the
  frontend polls the existing REST endpoints on a fixed interval instead.
  SSE remains the preferred future option, and per 08-testes.md §27, any
  future SSE addition must keep REST as a working fallback rather than
  becoming the only source of truth.
- WebSocket (future option)

---

# 16. Security Architecture

OAuth handled exclusively by Backend.

Frontend never stores:

- Access Tokens
- Refresh Tokens
- Client Secret

Database stores encrypted credentials only.

---

# 17. Queue Strategy

Initial MVP

SQLite Queue

Advantages

- Simple
- Reliable
- Docker friendly

Future

Redis

RabbitMQ

SQS

The queue implementation must be replaceable through an interface.

---

# 18. Logging Architecture

Logs generated by

Frontend

Backend

Worker

All logs should include

Timestamp

Correlation ID

Migration ID

User ID

Level

Message

Sensitive information must never be logged.

---

# 19. Error Strategy

Errors are classified as

Business

Validation

Infrastructure

Google API

Authentication

Network

Unexpected

Every error must contain

Code

Message

Context

Recovery recommendation

---

# 20. Scalability

The architecture should allow future support for

- PostgreSQL
- Redis
- Kubernetes
- Cloud deployment
- Multiple Workers
- Multiple Storage Providers

without changing the Domain Layer.

---

# 21. Architectural Decisions

## Adopted

✔ Clean Architecture

✔ Docker First

✔ SQLite MVP

✔ Background Worker

✔ OAuth Backend Only

✔ Repository Pattern

✔ Adapter Pattern

✔ Incremental Development

---

## Deferred

Redis

PostgreSQL

Cloud Deployment

Recursive Processing

Distributed Workers

Additional Storage Providers

These features are intentionally postponed to keep the MVP simple.

---

# 22. Architecture Success Criteria

The architecture is considered successful if:

- All services start using Docker Compose.
- Business rules remain independent of Google APIs.
- Frontend has no direct Google integration.
- Worker can resume interrupted migrations.
- Data survives container recreation.
- New storage providers can be added through adapters.
- Future migration to PostgreSQL requires minimal changes.
- All integrations are isolated behind interfaces.
- Documentation remains synchronized with implementation.