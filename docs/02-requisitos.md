# 02 - Functional & Non-Functional Requirements

# Google Drive → Google Photos Migrator

**Version:** 1.0  
**Status:** Draft

---

# 1. Purpose

This document defines all functional and non-functional requirements for the Google Drive → Google Photos Migrator.

These requirements complement the Product Requirements Document (01-product.md) and represent the official source for system behavior.

---

# 2. Functional Requirements

## FR-001 - User Authentication

The system must allow users to authenticate using Google OAuth 2.0.

### Acceptance Criteria

- User can login.
- User can logout.
- Session is persistent.
- Session expiration is handled.
- OAuth tokens remain only on backend.

---

## FR-002 - Multiple Users

The application must support multiple Google accounts.

Each user must have:

- isolated history
- isolated albums
- isolated OAuth tokens
- isolated migrations

---

## FR-003 - Browse Google Drive

The application must display the user's Google Drive folders.

Features:

- Lazy loading
- Folder navigation
- Breadcrumb
- Search
- Expand/Collapse

Files are not displayed in the tree.

---

## FR-004 - Folder Selection

Users must be able to:

- Select one folder
- Select multiple folders
- Select folders using keyboard shortcuts
- Drag selected folders

---

## FR-005 - Google Photos Albums

The application must display only albums managed by itself.

Each album must display:

- Name
- Number of media items
- Creation date
- Status
- Thumbnail (when available)

---

## FR-006 - Drag & Drop

The interface must allow:

Drive Folder

↓

Google Photos Panel

Triggering a migration plan.

---

## FR-007 - Dry Run

Before executing a migration the application must generate a simulation.

The simulation must include:

- folders
- albums
- supported photos
- supported videos
- unsupported files
- estimated size
- warnings
- manual actions
- API limitations

No Google service should be modified during Dry Run.

---

## FR-008 - Album Creation

For every selected folder:

Create one Google Photos Album.

Example:

```
Japan
```

↓

Album

```
Japan
```

---

## FR-009 - Duplicate Album Names

Folders having identical names must generate different albums.

Example

```
Japan

Japan
```

↓

```
Japan

Japan (2)
```

↓

```
Japan (3)
```

if required.

---

## FR-010 - File Discovery

The application must analyze only files directly contained inside the selected folder.

Subfolders must be ignored during MVP.

---

## FR-011 - Supported Files

Only officially supported Google Photos formats should be uploaded.

Unsupported files must:

- remain in Drive
- appear in reports
- receive an explanation
- be exportable

---

## FR-012 - Upload

Each supported file must follow the workflow:

Download

↓

Upload

↓

Validate

↓

Persist

↓

Move Original to Trash

---

## FR-013 - Upload Validation

Upload is considered successful only after:

- Media Item created
- Album association completed
- Local database updated

---

## FR-014 - Drive Cleanup

Original files must only be moved to Google Drive Trash after upload validation.

Never before.

---

## FR-015 - Progress

Display progress at three levels:

### Migration

Overall percentage

### Folder

Individual folder percentage

### File

Individual file progress

---

## FR-016 - Retry

Retry must be available for:

- Single file
- Folder
- Entire migration

Completed files must not be uploaded again during retry.

---

## FR-017 - Migration History

History must include:

- User
- Date
- Duration
- Albums
- Files
- Errors
- Retries
- Final status

---

## FR-018 - Logs

The application must register:

- Errors
- Warnings
- Important events

Logs must be timestamped.

---

## FR-019 - CSV Export

The application must export, per migration (05-modelo-dados.md §20 Export Types):

- Unsupported files
- Failed items
- Manual actions
- Migration summary
- Audit summary (includes retry-related events, since retries are recorded as audit events — see DEC-071)

---

## FR-020 - Dashboard

The home page should display, scoped to the current user:

- Total migrations
- Active migrations
- Albums created
- Files migrated
- Data migrated
- Items still needing attention

Implemented as `GET /api/dashboard/summary` (07-roadmap.md Phase 9). Per-file-type
breakdowns (photos vs. videos) and a live worker-count widget beyond the
health badge (FR-015/07-roadmap.md Phase 9 "Worker status") were not part of
what was built and approved — out of scope for this MVP unless a future
phase revisits it.

---

# 3. Non-Functional Requirements

## NFR-001 - Docker

The complete application must execute inside Docker.

Host requirements:

- Docker Desktop
- Docker Compose
- Git

Nothing else.

---

## NFR-002 - Local Execution

The application runs on

```
http://localhost
```

No cloud deployment is required.

---

## NFR-003 - Architecture

Use Clean Architecture.

Layers:

- Presentation
- Application
- Domain
- Infrastructure

Google integrations must remain isolated.

---

## NFR-004 - Backend

Recommended:

- Python
- FastAPI

---

## NFR-005 - Frontend

Recommended:

- React
- TypeScript
- Tailwind

---

## NFR-006 - Database

SQLite

Requirements:

- Persistent
- Versioned
- Migrated
- Docker volume

---

## NFR-007 - Logging

Logs must be:

- Structured
- Timestamped
- Searchable

Never log:

- OAuth Tokens
- Secrets
- Passwords

---

## NFR-008 - Security

OAuth only.

No credentials inside source code.

Environment variables only.

---

## NFR-009 - Performance

The application should:

- Process multiple files concurrently
- Limit concurrent uploads
- Avoid memory overflow
- Stream large files whenever possible

---

## NFR-010 - Recoverability

The application must recover after:

- Docker restart
- Power failure
- Worker crash
- Network interruption

---

## NFR-011 - Maintainability

Every module should have:

- Unit tests
- Documentation
- Clear responsibilities

---

## NFR-012 - Scalability

The architecture should support future migration to:

- PostgreSQL
- Redis
- Cloud deployment
- Multiple workers

without changing business rules.

---

# 4. Business Rules

## BR-001

Never delete before validation.

---

## BR-002

Unsupported files remain in Drive.

---

## BR-003

Subfolders are ignored.

---

## BR-004

One folder creates one album.

---

## BR-005

Duplicate album names receive numeric suffixes.

---

## BR-006

A folder without supported media must not create an album.

---

## BR-007

Retry only processes failed files.

---

## BR-008

History cannot be deleted by normal users.

---

## BR-009

Every migration must be auditable.

---

## BR-010

Every destructive action requires explicit user confirmation.

---

# 5. Constraints

The application depends on:

- Google Drive API
- Google Photos API

System behavior must always respect official API limitations.

The application must never promise functionality unavailable through official APIs.

---

# 6. Assumptions

The project assumes:

- Stable internet connection
- Valid Google account
- OAuth credentials configured
- Docker Desktop installed
- Local execution

---

# 7. Dependencies

External dependencies:

- Google Drive API
- Google Photos API
- Google OAuth 2.0

Internal dependencies:

- Docker Compose
- SQLite
- FastAPI
- React

---

# 8. Out of Scope

This version will not support:

- Recursive migration
- Folder synchronization
- Full Google Photos browsing
- Face recognition
- AI organization
- Duplicate detection
- Cloud hosting
- Mobile application
- OneDrive
- Dropbox
- NAS
- Amazon Photos

---

# 9. Definition of Done

A feature is considered complete only when:

- Implemented
- Tested
- Documented
- Docker compatible
- Approved

---

# 10. Requirement Priorities

## Must Have

- OAuth
- Drive browsing
- Album creation
- Upload
- Validation
- Retry
- History
- Docker

---

## Should Have

- Dashboard
- Drag & Drop
- CSV Export
- Progress visualization

---

## Could Have

- Dark mode
- Keyboard shortcuts
- Advanced filtering
- Performance metrics

---

## Won't Have (MVP)

- Cloud deployment
- Recursive migration
- AI features
- Synchronization
- Duplicate detection
- Other cloud providers