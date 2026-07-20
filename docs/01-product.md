# 01 - Product Requirements Document (PRD)

# Google Drive → Google Photos Migrator

**Version:** 1.0  
**Status:** Draft  
**Author:** Vanio Pereira Junior  
**Project Type:** Local Web Application  
**Architecture:** Docker-based  
**Development Methodology:** Incremental (MVP → Evolution)

---

# 1. Vision

Create a local web application that simplifies the migration of photos and videos stored in Google Drive into organized albums in Google Photos.

The application should provide an intuitive interface similar to a file manager, allowing users to visually organize and migrate their media safely, with complete control over the process.

The application will always run locally using Docker and be accessed through a web browser.

---

# 2. Problem Statement

Google Drive is excellent for organizing files in folders.

Google Photos is excellent for viewing, searching and managing memories.

However, Google does not provide an easy way to migrate folders from Drive into Albums inside Google Photos while preserving organization.

Current manual process:

- Download folder
- Open Google Photos
- Create Album
- Upload files
- Wait upload
- Verify upload
- Delete original files
- Repeat

This process is:

- repetitive
- time consuming
- error prone
- difficult to audit
- impossible to resume automatically after interruptions

---

# 3. Project Goal

Develop a local application capable of safely migrating photos and videos from Google Drive to Google Photos while preserving folder organization.

For each selected folder:

- create a Google Photos Album
- upload supported media
- validate upload
- record operation history
- move original files to Google Drive Trash only after successful validation

---

# 4. Main Objectives

The application should allow users to:

- Authenticate using Google OAuth 2.0
- Browse Google Drive folders
- Select one or multiple folders
- Drag folders to the destination panel
- Simulate migration before execution
- Create albums automatically
- Upload photos and videos
- Monitor upload progress
- Retry failed uploads
- Export migration reports
- Maintain migration history

---

# 5. Target Users

Initially the application will be used by a single user.

However, the architecture must support multiple authenticated users.

Each authenticated user must have:

- isolated OAuth credentials
- isolated migration history
- isolated albums
- isolated application data

No user should ever access another user's information.

---

# 6. Product Scope (MVP)

## Google Drive

The application must allow:

- authenticate user
- browse folder tree
- lazy loading of folders
- multiple folder selection
- folder search
- folder preview
- count supported media
- count unsupported files

The application **will not** process subfolders during MVP.

Only files directly inside each selected folder will be considered.

---

## Google Photos

The application must:

- create albums
- display albums created by the application
- display migration status
- display thumbnails when available

The application will **not** attempt to display the user's complete Google Photos library.

---

## Migration

Migration consists of:

1. Analyze folder
2. Identify supported files
3. Execute Dry Run
4. Create Album
5. Upload media
6. Validate upload
7. Persist migration
8. Move original file to Drive Trash
9. Update history

---

# 7. User Interface

The interface will resemble a modern file manager.

## Left Panel

Google Drive

Features:

- folder navigation
- search
- multiple selection
- drag & drop

---

## Right Panel

Google Photos

Display:

- Albums created by application
- Album status
- Migration history
- Progress

---

## Bottom Panel

Execution Console

Display:

- progress
- logs
- warnings
- retry messages
- errors

---

# 8. Migration Workflow

## Step 1

Authenticate user.

---

## Step 2

Browse Google Drive.

---

## Step 3

Select folders.

---

## Step 4

Drag folders to Google Photos panel.

---

## Step 5

Generate Dry Run.

The Dry Run must include:

- Albums to be created
- Number of photos
- Number of videos
- Unsupported files
- Estimated size
- Warnings
- API limitations
- Manual actions required

No external changes happen during Dry Run.

---

## Step 6

User confirms execution.

---

## Step 7

Application starts migration.

For every supported file:

Download

↓

Upload

↓

Validate

↓

Persist

↓

Move original to Drive Trash

---

## Step 8

Generate final report.

---

# 9. Folder Rules

Each selected folder becomes one Album.

Example:

```
Trips/Japan

↓

Album: Japan
```

Folders with identical names:

```
Trips/Japan

Old Photos/Japan
```

Result:

```
Japan

Japan (2)
```

The numbering must be automatic.

---

# 10. Supported Files

The application should attempt to migrate every file officially supported by Google Photos.

Unsupported files must:

- remain in Drive
- appear in reports
- appear in CSV export
- receive an explanation

---

# 11. Dry Run

Dry Run is mandatory.

It should show:

- folders
- albums
- photos
- videos
- unsupported files
- estimated size
- warnings
- permission issues
- expected manual actions

Dry Run never modifies Google services.

---

# 12. Progress Monitoring

The application should display:

Overall Progress

Folder Progress

File Progress

Current Operation

Transfer Speed (when available)

Estimated Remaining Time (best effort)

---

# 13. Error Handling

Every failure must be classified.

Examples:

Authentication

Permission

Quota

Network

Timeout

Unsupported Format

Upload Failure

Album Creation Failure

Drive Cleanup Failure

Every failure should include:

- message
- timestamp
- retry option
- exportable information

---

# 14. Retry

Retry should be possible for:

Single File

Entire Folder

Entire Migration

Already completed files should never be processed again during Retry.

---

# 15. History

Every migration should be stored.

History should contain:

- user
- execution date
- folders
- albums
- processed files
- skipped files
- unsupported files
- retries
- execution time
- final status

---

# 16. Security

The application must:

- use OAuth 2.0
- encrypt stored tokens
- never expose tokens to frontend
- never log secrets
- never store credentials in Git
- use environment variables

---

# 17. Out of Scope (MVP)

The first version will NOT include:

- Recursive folder processing
- Automatic subfolder albums
- Full Google Photos library visualization
- Permanent deletion
- Face recognition
- AI tagging
- Duplicate detection
- Cloud deployment
- Mobile application
- Synchronization
- OneDrive support
- Dropbox support
- NAS support
- Amazon Photos support

---

# 18. Future Vision

The architecture should allow future expansion to support additional storage providers.

Possible future integrations:

- OneDrive
- Dropbox
- NAS
- Local folders
- Amazon Photos

These integrations should require only new connector implementations, without modifying the application's core business logic.

---

# 19. Success Criteria

The MVP will be considered successful when a user can:

- Login with Google
- Browse Google Drive
- Select one or more folders
- Execute Dry Run
- Confirm migration
- Automatically create albums
- Upload supported media
- Validate uploads
- Move originals to Google Drive Trash
- Review migration history
- Retry failures
- Export migration reports

without manually interacting with Google Drive or Google Photos during the migration process.

---

# 20. Product Principles

The application must always prioritize:

1. Data Safety
2. Reliability
3. Recoverability
4. Transparency
5. Simplicity
6. Auditability
7. Incremental Development
8. Docker-first Architecture
9. Clean Architecture
10. Maintainability

These principles take precedence over implementation convenience.