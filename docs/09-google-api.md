# 09 - Google APIs Integration

# Google Drive → Google Photos Migrator

**Version:** 1.0  
**Status:** Draft  
**Last reviewed:** 2026-07-18  
**APIs:** Google Drive API v3 and Google Photos Library API

---

# 1. Purpose

This document defines how the Google Drive → Google Photos Migrator integrates with Google services.

It covers:

- Google Cloud project configuration;
- OAuth 2.0;
- authorization scopes;
- Google Drive folder browsing;
- Drive file inventory;
- Drive file download;
- Google Photos album creation;
- media upload;
- media item creation;
- source cleanup;
- pagination;
- quotas;
- retries;
- error normalization;
- security;
- API limitations;
- technical validation requirements.

Google API behavior must be verified against the official documentation before implementation and again before releasing the MVP.

---

# 2. APIs Used

The MVP requires:

```text
Google OAuth 2.0

Google Drive API v3

Google Photos Library API
```

The Google Photos Picker API is not required for the primary migration workflow because the source content comes from Google Drive, not from an existing Google Photos library.

---

# 3. Critical Feasibility Summary

The core workflow is technically supported:

```text
Read folders from Google Drive

↓

Download supported media

↓

Create an app-owned Google Photos album

↓

Upload media bytes

↓

Create media items in the album

↓

Persist external identifiers

↓

Move source files to Google Drive Trash
```

However, the application must respect two important restrictions.

## 3.1 Google Photos Restriction

Since March 31, 2025, the Google Photos Library API focuses on content created by the application.

The application can:

- upload new photos and videos;
- create albums;
- access albums it created;
- access media items it created;
- organize app-created media in app-created albums.

The application cannot use the Library API to freely browse or manage the user's entire existing Google Photos library.  [oai_citation:0‡Google for Developers](https://developers.google.com/photos/support/updates)

This restriction is compatible with the current product requirement:

```text
Only albums created by this application are displayed.
```

---

## 3.2 Google Drive Scope Restriction

A custom browser that lists the user's general Drive structure and later moves selected source files to Trash may require the restricted scope:

```text
https://www.googleapis.com/auth/drive
```

Google classifies this scope as restricted because it allows the application to view and manage all Drive files. Public applications using restricted scopes may require OAuth verification and, when restricted data is stored or transmitted through servers, a security assessment.  [oai_citation:1‡Google for Developers](https://developers.google.com/workspace/drive/api/guides/api-specific-auth)

Google recommends using:

```text
https://www.googleapis.com/auth/drive.file
```

together with Google Picker whenever possible. This provides access only to files selected or shared with the application.  [oai_citation:2‡Google for Developers](https://developers.google.com/workspace/drive/api/guides/api-specific-auth)

The final scope strategy must be validated in Phase 1 and Phase 2.

---

# 4. Google Cloud Project Configuration

A Google Cloud project must be created for the application.

Required configuration:

1. Create or select a Google Cloud project.
2. Enable Google Drive API.
3. Enable Google Photos Library API.
4. Configure OAuth consent screen.
5. Register OAuth scopes.
6. Create OAuth 2.0 credentials.
7. Register authorized redirect URIs.
8. Add test users while the application remains in testing mode.
9. Configure quota monitoring.
10. Store credentials only in local environment variables.

---

# 5. Required APIs

Enable:

```text
Google Drive API
Google Photos Library API
```

Do not enable unrelated Google APIs without a documented requirement.

The Google Photos Picker API should only be enabled if future functionality allows the user to select existing Photos content.

---

# 6. OAuth Client Type

The backend operates as a web application.

Recommended OAuth client type:

```text
Web application
```

Development redirect URI:

```text
http://localhost:8000/api/auth/google/callback
```

Expected frontend URL:

```text
http://localhost:3000
```

The redirect URI configured in Google Cloud must exactly match the URI sent during authorization.

---

# 7. OAuth Architecture

OAuth must be handled only by the backend.

```text
Frontend

↓

Backend OAuth start endpoint

↓

Google authorization screen

↓

Backend callback

↓

Token exchange

↓

Encrypted token persistence

↓

Local session creation

↓

Frontend dashboard
```

The frontend must never receive:

- Google access token;
- Google refresh token;
- OAuth authorization code;
- client secret;
- token encryption key.

---

# 8. OAuth Endpoints

Suggested application endpoints:

```text
GET /api/auth/google
GET /api/auth/google/callback
GET /api/auth/session
POST /api/auth/logout
POST /api/auth/google/disconnect
```

The disconnect endpoint may be deferred until after the MVP.

---

# 9. OAuth Authorization Request

The authorization request should use:

```text
response_type=code
access_type=offline
include_granted_scopes=true
prompt=consent
```

`prompt=consent` may be necessary when the application needs Google to return a refresh token again.

It should not be applied blindly on every login because it may unnecessarily repeat the consent screen.

The implementation must preserve an existing encrypted refresh token when Google returns only a new access token.

---

# 10. OAuth State Protection

The backend must generate a cryptographically secure `state` value.

The `state` value must:

- be unpredictable;
- be associated with the browser session;
- expire quickly;
- be single-use;
- be validated during callback;
- never be accepted twice.

The callback must fail when:

- `state` is missing;
- `state` is invalid;
- `state` is expired;
- `state` was already consumed;
- authorization code is missing.

---

# 11. Identity Scope

Authentication requires standard OpenID Connect scopes:

```text
openid
email
profile
```

The stable Google account identifier must come from the token subject:

```text
sub
```

The application must not use email as the permanent external identity key.

---

# 12. Google Photos Scopes

The current Google Photos Library API provides scopes focused on app-created content.  [oai_citation:3‡Google for Developers](https://developers.google.com/photos/overview/authorization)

## 12.1 Required Scope

```text
https://www.googleapis.com/auth/photoslibrary.appendonly
```

This scope allows:

- uploading media bytes;
- creating media items;
- creating albums;
- adding enrichments;
- adding newly uploaded content to albums created by the app.

It is required for this MVP.

---

## 12.2 Read Scope (Required in Practice)

```text
https://www.googleapis.com/auth/photoslibrary.readonly.appcreateddata
```

This allows the application to read:

- media items created by the application;
- albums created by the application.

Although optional in principle, this scope is load-bearing for safety and recovery features described elsewhere in this document and in `06-fluxos.md`: album creation ambiguity reconciliation (§72), managed album listing (§56), and album recovery after retry (`07-roadmap.md` Phase 5). It must be requested alongside `photoslibrary.appendonly` during the Photos connection step, not treated as skippable.

It supports:

- managed album display;
- reconciliation;
- album metadata refresh;
- validation of app-created resources.

---

## 12.3 Optional Edit Scope

```text
https://www.googleapis.com/auth/photoslibrary.edit.appcreateddata
```

This scope supports changes to app-created resources, including:

- album titles;
- album cover photos;
- adding media to app-created albums;
- removing media from app-created albums;
- media descriptions.

This scope should only be requested if the MVP implementation needs operations beyond creation.

---

## 12.4 Removed Legacy Scopes

The application must not request these legacy scopes:

```text
https://www.googleapis.com/auth/photoslibrary
https://www.googleapis.com/auth/photoslibrary.readonly
https://www.googleapis.com/auth/photoslibrary.sharing
```

Google removed or restricted these scopes as part of the March 31, 2025 API changes.  [oai_citation:4‡Google for Developers](https://developers.google.com/photos/overview/authorization)

---

# 13. Google Drive Scope Options

The application must evaluate two possible strategies.

---

## 13.1 Strategy A — Full Custom Drive Explorer

Scope:

```text
https://www.googleapis.com/auth/drive
```

Capabilities:

- browse the user's Drive;
- inspect folder contents;
- download files;
- modify selected source files;
- move selected files to Trash.

Advantages:

- supports the intended custom Drive explorer;
- supports end-to-end migration;
- does not require the user to select every file through Google Picker.

Disadvantages:

- restricted OAuth scope;
- stronger consent warning;
- public deployment may require verification;
- server-side handling may require a security assessment;
- broader access than ideal.

Google identifies `drive` as a restricted scope that can view and manage all Drive files.  [oai_citation:5‡Google for Developers](https://developers.google.com/workspace/drive/api/guides/api-specific-auth)

---

## 13.2 Strategy B — Google Picker and Per-File Access

Scope:

```text
https://www.googleapis.com/auth/drive.file
```

Capabilities:

- access files selected or shared with the app;
- operate on resources explicitly granted to the app;
- use Drive API operations on those resources.

Advantages:

- non-sensitive scope;
- easier verification;
- least-privilege access;
- user controls which resources are exposed.

Disadvantages:

- may conflict with the custom Drive explorer requirement;
- folder access behavior must be validated;
- selected folder descendants may not automatically become available in every scenario;
- migration UX may depend on Google Picker.

Google recommends `drive.file` with Google Picker whenever possible.  [oai_citation:6‡Google for Developers](https://developers.google.com/workspace/drive/api/guides/api-specific-auth)

---

# 14. Scope Decision for MVP

**Resolved (DEC-019, DEC-029).** Strategy A (full `drive` scope) is adopted.

## Decision Gate — Result

A live POC against a real account requested `drive.file` and called
`files.list` for `'root' in parents`. The result was an **empty list**, even
though the account has real folders — confirming `drive.file` grants no
visibility into a user's pre-existing Drive structure. Since the product's
Drive Explorer (`01-product.md`) depends on exactly that (browsing existing
folders, not just app-created ones), the remaining Decision Gate questions
(children access, download, Trash, multi-folder selection under
`drive.file`) were moot — Strategy B (Picker) was rejected without needing
further testing, since the first, most basic requirement already failed.

The original questions, for reference:

1. ~~Whether Google Picker permits the required folder-selection workflow.~~ — moot, see above.
2. ~~Whether `drive.file` provides access to direct children of a selected folder.~~ — moot, root listing already returned nothing.
3–6. Not tested under `drive.file`; will be validated under the full `drive` scope as Phase 2 is implemented instead.

---

# 15. Proposed Initial Scope Set

**Adopted: "Full Custom Explorer Candidate" below (DEC-019).** The
least-privilege candidate is kept here for reference only — it was not
viable, per §14.

## Least-Privilege Candidate (Not Adopted)

```text
openid
email
profile
https://www.googleapis.com/auth/drive.file
https://www.googleapis.com/auth/photoslibrary.appendonly
https://www.googleapis.com/auth/photoslibrary.readonly.appcreateddata
```

## Full Custom Explorer Candidate

```text
openid
email
profile
https://www.googleapis.com/auth/drive
https://www.googleapis.com/auth/photoslibrary.appendonly
https://www.googleapis.com/auth/photoslibrary.readonly.appcreateddata
```

Add:

```text
https://www.googleapis.com/auth/photoslibrary.edit.appcreateddata
```

only when technically required.

---

# 16. Incremental Authorization

Scopes should be requested in context.

Suggested flow:

## Login

Request:

```text
openid
email
profile
```

## Connect Drive

Request the selected Drive scope.

## Connect Photos

Request:

```text
photoslibrary.appendonly
photoslibrary.readonly.appcreateddata
```

This improves transparency and allows the UI to explain why each permission is required.

---

# 17. Google Photos Service Accounts

Google Photos APIs do not support service accounts.

The application must use user-based OAuth 2.0 authorization.  [oai_citation:7‡Google for Developers](https://developers.google.com/photos/overview/authorization?utm_source=chatgpt.com)

The following architecture is invalid:

```text
Service account

↓

Access user's Google Photos library
```

Every user must authorize the application directly.

---

# 18. Token Storage

Access and refresh tokens must be encrypted before storage.

The database may store:

```text
encrypted_access_token
encrypted_refresh_token
token_expires_at
scopes
token_type
```

The encryption key must be supplied through:

```text
TOKEN_ENCRYPTION_KEY
```

The encryption key must not be stored in SQLite.

---

# 19. Token Refresh

Access tokens are short-lived.

Before a Google request, the application should:

1. Read encrypted credentials.
2. Check token expiration.
3. Refresh when necessary.
4. Encrypt the new access token.
5. Preserve an existing refresh token if no replacement is returned.
6. Retry the original operation once.
7. Require reauthentication if refresh fails permanently.

Google recommends securely storing refresh tokens for long-term Drive API access.  [oai_citation:8‡Google for Developers](https://developers.google.com/workspace/drive/api/guides/api-specific-auth)

---

# 20. OAuth Credential Revocation

Credentials may become invalid because:

- the user revoked access;
- refresh token expired;
- password or security settings changed;
- OAuth client configuration changed;
- Google invalidated the token;
- required scope was removed.

Normalized application error:

```text
AUTH_REAUTHENTICATION_REQUIRED
```

When detected:

- stop claiming new jobs for that user;
- preserve migration state;
- mark active jobs as waiting for authentication;
- request reconnection;
- resume eligible jobs after successful OAuth renewal.

---

# 21. Google Drive Folder MIME Type

Google Drive folders use:

```text
application/vnd.google-apps.folder
```

Folder queries must identify this MIME type explicitly.

---

# 22. Browse Root Folders

Suggested Drive query:

```text
mimeType = 'application/vnd.google-apps.folder'
and trashed = false
and 'root' in parents
```

Use:

```text
GET /drive/v3/files
```

with the `q` parameter.

The `files.list` method supports search expressions through `q`.  [oai_citation:9‡Google for Developers](https://developers.google.com/workspace/drive/api/reference/rest/v3/files/list)

---

# 23. Browse Child Folders

Suggested query:

```text
mimeType = 'application/vnd.google-apps.folder'
and trashed = false
and '{parent_folder_id}' in parents
```

The backend must escape values used in Drive search queries.

User-provided text must not be inserted into `q` without escaping.

---

# 24. List Direct Files for Inventory

Suggested query:

```text
'{folder_id}' in parents
and trashed = false
and mimeType != 'application/vnd.google-apps.folder'
```

The MVP must list only direct children.

It must not recursively inspect nested subfolders.

---

# 24.1 Result Ordering

Every `files.list` call in §22-24 (folder browsing, folder search, direct-child
file listing for inventory) sends `orderBy=name_natural` — a documented Drive
API v3 `orderBy` value. Without it, Drive's default order is unspecified;
found confusing during real usage browsing a year's worth of dated folders,
which showed in no discernible order.

`name_natural` sorts alphabetically but compares numeric substrings by value
rather than lexicographically (e.g. `2004-2-1` before `2004-10-1`), which is
friendlier for the date-prefixed folder names this app's real usage
regularly involves than plain `name` would be.

---

# 25. Drive Fields Selection

The application should request only required fields.

Suggested inventory fields:

```text
nextPageToken
files(
  id,
  name,
  mimeType,
  size,
  md5Checksum,
  modifiedTime,
  version,
  parents,
  trashed,
  capabilities/canDownload,
  capabilities/canTrash,
  thumbnailLink,
  webViewLink
)
```

Exact fields must be validated against the current Drive file resource.

Avoid requesting `*`.

---

# 26. Drive Pagination

`files.list` results may be paginated.

The implementation must:

1. Set a controlled `pageSize`.
2. Read `nextPageToken`.
3. Continue until no token remains.
4. Persist inventory incrementally.
5. Handle token invalidation.
6. Avoid assuming one response contains the entire folder.

Suggested initial page size:

```text
100
```

This value may be adjusted after validation.

---

# 27. Shared Drives

Shared Drive support is deferred unless explicitly added to the MVP.

If implemented, Drive requests may require:

```text
supportsAllDrives=true
includeItemsFromAllDrives=true
corpora=drive
driveId={shared_drive_id}
```

Shared Drives introduce additional considerations:

- membership;
- permissions;
- ownership;
- organizer roles;
- trash capabilities;
- inherited access;
- resource visibility.

The initial implementation should clearly label whether Shared Drives are supported.

---

# 28. Drive Shortcuts

Google Drive shortcuts use:

```text
application/vnd.google-apps.shortcut
```

For the MVP, shortcuts should be classified as:

```text
unsupported
```

or:

```text
manual_review_required
```

The application should not automatically follow shortcuts because they may:

- point outside the selected folder;
- point to another user's resource;
- point to a folder;
- create repeated processing;
- introduce cycles.

---

# 29. Google Workspace Native Files

Examples:

```text
application/vnd.google-apps.document
application/vnd.google-apps.spreadsheet
application/vnd.google-apps.presentation
```

These are not normal media blobs.

For the MVP:

- classify them as unsupported;
- do not export them;
- do not upload them to Google Photos;
- leave them in Drive.

Blob files are downloaded using `files.get` with `alt=media`, while Google Workspace files use export operations.  [oai_citation:10‡Google for Developers](https://developers.google.com/workspace/drive/api/guides/manage-downloads)

---

# 30. Drive Download Validation

Before downloading, inspect:

```text
capabilities.canDownload
```

Google recommends checking this capability before attempting a download.  [oai_citation:11‡Google for Developers](https://developers.google.com/workspace/drive/api/guides/manage-downloads)

When false:

```text
compatibility_status = permission_denied
```

or:

```text
manual_review_required
```

No upload job should be created.

---

# 31. Download Blob File

Drive blob files are downloaded using:

```http
GET https://www.googleapis.com/drive/v3/files/{fileId}?alt=media
```

The `alt=media` parameter returns the file content.  [oai_citation:12‡Google for Developers](https://developers.google.com/workspace/drive/api/guides/manage-downloads)

The worker must:

- stream content;
- avoid loading the entire file into memory;
- enforce timeout settings;
- write to a safe temporary path;
- track transferred bytes;
- close streams correctly;
- delete incomplete temporary files;
- verify expected size when available.

---

# 32. Source Metadata Snapshot

During inventory, persist:

```text
google_drive_file_id
name
mime_type
size
md5_checksum
modified_time
version
parent_folder_id
can_download
can_trash
```

Before upload or cleanup, the system may re-read critical metadata.

A changed file is handled according to the single policy defined in `05-modelo-dados.md` §27 (DEC-033):

```text
Process the confirmed inventory snapshot for unaffected items.

If the source version or checksum changes, pause only that item
(manual_action_required, DRIVE_SOURCE_CHANGED_SINCE_CONFIRMATION)
and require a new confirmation for that item only.
```

---

# 33. Drive File Integrity

When `md5Checksum` is available:

1. Store it during inventory.
2. Calculate the checksum after download when practical.
3. Compare both values.
4. Reject the local file if they differ.
5. Retry download if the error is transient.

Not every Drive resource provides an MD5 checksum.

The absence of MD5 must not automatically classify a supported blob as invalid.

---

# 34. Move Source File to Trash

The source must be moved to Trash, not permanently deleted.

Conceptual Drive update:

```json
{
  "trashed": true
}
```

The application must not call permanent deletion for the normal migration workflow.

The operation may only happen after:

```text
Google Photos media item created

and

Media item ID persisted locally

and

Audit success committed

and

User approved cleanup
```

---

## 34.1 Move Source File to Trash and Reconciliation (Verified)

Confirmed against Google's official Drive API guide
(`https://developers.google.com/workspace/drive/api/guides/delete`)
before implementation, per this document's rule against assuming
undocumented API behavior.

### Move to Trash

```http
PATCH https://www.googleapis.com/drive/v3/files/{fileId}
Authorization: Bearer {access_token}
Content-Type: application/json

{
  "trashed": true
}
```

A successful response is `200 OK`. This is `files.update`, not
`files.delete` — `files.delete` permanently deletes and must never be used
for the normal migration workflow (SS34 above).

### Reconciliation Lookup (SS36)

```http
GET https://www.googleapis.com/drive/v3/files/{fileId}?fields=id,trashed
Authorization: Bearer {access_token}
```

Used only after an ambiguous (timeout/5xx) result from the Trash request,
to check whether the file was already trashed despite the local failure —
never to decide whether to retry a request that already returned a
definitive response.

### Errors

Only the file's owner can trash it; attempting to trash a file the
application does not own returns `insufficientFilePermissions`, mapped to
`DRIVE_PERMISSION_DENIED` (SS64). A file that no longer exists (already
permanently deleted, e.g. by the user emptying Trash out-of-band) returns
`404`, mapped to `DRIVE_FILE_NOT_FOUND`.

### Folders Are Files, Too (DEC-065)

A Google Drive folder is itself a resource of type `file` (with
`mimeType = application/vnd.google-apps.folder`) — the same `PATCH
.../files/{fileId}` with `{"trashed": true}` and the same reconciliation
`GET` above work identically when `{fileId}` is a folder id. This is what
lets `CleanupDriveFolderUseCase` reuse `trash_file`/`get_file_metadata`
unchanged for the selected Drive folder itself, once it is confirmed
empty (see DEC-065) — no separate "trash a folder" endpoint exists or is
needed.

---

# 35. Drive Trash Preconditions

Before requesting source cleanup, validate:

- migration belongs to the authenticated user;
- cleanup is enabled and confirmed;
- item status is `uploaded`;
- `google_photos_media_item_id` exists;
- upload audit event exists;
- source is not already recorded as trashed;
- item is not cancelled;
- Drive credentials remain valid;
- the source resource is still the expected file.

---

# 36. Drive Cleanup Reconciliation

A timeout does not always prove that the external operation failed.

If the worker receives an uncertain result after requesting Trash:

1. Retrieve the Drive file metadata.
2. Inspect the `trashed` state.
3. If already trashed, persist success.
4. If not trashed, retry according to policy.
5. If the file is unavailable, classify carefully.
6. Never repeat the Photos upload.

---

# 37. Google Photos Library API Model

The Library API is used for:

- album creation;
- uploading bytes;
- media item creation;
- reading app-created albums;
- reading app-created media;
- managing app-created resources when authorized.

The Library API now focuses on application-created content.  [oai_citation:13‡Google for Developers](https://developers.google.com/photos/library/guides/get-started-library?utm_source=chatgpt.com)

---

# 38. Create Google Photos Album

Endpoint:

```http
POST https://photoslibrary.googleapis.com/v1/albums
```

Request:

```json
{
  "album": {
    "title": "Japan"
  }
}
```

Required scope:

```text
photoslibrary.appendonly
```

A successful response includes an album ID that must be persisted immediately. Album titles are limited to 500 characters.  [oai_citation:14‡Google for Developers](https://developers.google.com/photos/library/guides/manage-albums)

---

# 39. Album Naming Rules

The application must determine the final title before album creation.

Examples:

```text
Japan
Japan (2)
Japan (3)
```

Because only app-created albums are reliably accessible through the updated Library API, duplicate detection is limited to albums known to or accessible by the application.

The application must not claim to detect conflicts against every user-created album in Google Photos.

---

# 40. Album Title Length

Google Photos album titles support a maximum of:

```text
500 characters
```

The application must reserve enough characters for numeric suffixes.

Example:

```text
{truncated_source_name} (999)
```

Title normalization must preserve meaningful Unicode characters.

---

# 41. Album Capacity

A Google Photos album can contain up to:

```text
20,000 media items
```

Requests that exceed the limit fail.  [oai_citation:15‡Google for Developers](https://developers.google.com/photos/library/guides/manage-albums)

For folders with more than 20,000 supported files, the application must not silently continue.

Recommended future policy:

```text
Japan
Japan (2)
Japan (3)
```

where each album contains at most 20,000 items.

For the initial MVP, classify oversized folders as:

```text
manual_action_required
```

unless album splitting is explicitly implemented.

---

# 42. Google Photos Upload Process

Uploading is a two-step process:

```text
1. Upload media bytes

2. Create media item using upload token
```

An upload token does not represent a completed Google Photos media item.  [oai_citation:16‡Google for Developers](https://developers.google.com/photos/library/guides/upload-media)

---

# 43. Step 1 — Upload Media Bytes

Endpoint:

```http
POST https://photoslibrary.googleapis.com/v1/uploads
```

Headers:

```http
Authorization: Bearer {access_token}
Content-Type: application/octet-stream
X-Goog-Upload-Content-Type: {mime_type}
X-Goog-Upload-Protocol: raw
```

Body:

```text
binary media content
```

Successful response:

```text
raw upload token
```

The token is temporary and sensitive.

---

# 44. Upload Token Rules

An upload token:

- identifies uploaded bytes;
- is not a media item ID;
- must not be shown to the frontend;
- must not appear in logs;
- should remain in worker memory when possible;
- must be encrypted if recovery requires persistence;
- is valid for one day according to the official upload guide.  [oai_citation:17‡Google for Developers](https://developers.google.com/photos/library/guides/upload-media)

After media item creation:

- clear any persisted token;
- persist the media item ID;
- proceed to local confirmation;
- only then consider Drive cleanup.

---

# 45. Resumable Uploads

Google Photos supports resumable uploads.  [oai_citation:18‡Google for Developers](https://developers.google.com/photos/library/guides/upload-media)

Recommended strategy:

## Small Files

Use raw upload.

## Large Files

Use resumable upload.

Initial threshold:

```text
50 MB
```

Google recommends images below 50 MB for better performance, although the maximum accepted image size is larger.  [oai_citation:19‡Google for Developers](https://developers.google.com/photos/library/guides/upload-media)

The exact threshold should be configurable:

```dotenv
PHOTOS_RESUMABLE_UPLOAD_THRESHOLD_MB=50
```

---

## 45.1 Resumable Upload Protocol (Verified)

Confirmed against Google's official resumable-uploads guide
(`https://developers.google.com/photos/library/guides/resumable-uploads`)
before implementation, per this document's rule against assuming
undocumented API behavior.

### Step 1 — Start the Session

```http
POST https://photoslibrary.googleapis.com/v1/uploads
Authorization: Bearer {access_token}
Content-Length: 0
X-Goog-Upload-Command: start
X-Goog-Upload-Content-Type: {mime_type}
X-Goog-Upload-Protocol: resumable
X-Goog-Upload-Raw-Size: {total_bytes}
```

A successful response is `200 OK` with:

```text
X-Goog-Upload-URL: the session URL used for every subsequent request
X-Goog-Upload-Chunk-Granularity: required byte alignment for chunk sizes
```

### Step 2 — Upload Bytes

Single request (whole file in one call):

```http
POST {upload_url}
Content-Length: {total_bytes}
X-Goog-Upload-Command: upload, finalize

{file bytes}
```

Multiple chunks (every chunk except the last):

```http
POST {upload_url}
Content-Length: {chunk_bytes}
X-Goog-Upload-Command: upload
X-Goog-Upload-Offset: {starting_byte_offset}

{chunk bytes}
```

Final chunk:

```http
POST {upload_url}
Content-Length: {chunk_bytes}
X-Goog-Upload-Command: upload, finalize
X-Goog-Upload-Offset: {starting_byte_offset}

{chunk bytes}
```

A successful final response is `200 OK` with the upload token as the raw
response body — same as the raw-upload token (SS44).

### Step 3 — Query an Interrupted Upload

If the connection drops mid-upload, query the same session URL before
deciding whether to restart from zero:

```http
POST {upload_url}
Content-Length: 0
X-Goog-Upload-Command: query
```

Response:

```text
X-Goog-Upload-Status: active | final
X-Goog-Upload-Size-Received: bytes already accepted by Google
```

When `active`, resume uploading from `X-Goog-Upload-Size-Received`. The
application must not assume an interrupted connection means zero bytes
were received.

---

# 46. Step 2 — Create Media Item

Endpoint:

```http
POST https://photoslibrary.googleapis.com/v1/mediaItems:batchCreate
```

Example request:

```json
{
  "albumId": "google-photos-album-id",
  "newMediaItems": [
    {
      "simpleMediaItem": {
        "fileName": "photo.jpg",
        "uploadToken": "temporary-upload-token"
      }
    }
  ]
}
```

The application must inspect each result independently.

HTTP success for the batch does not guarantee that every item succeeded.

---

# 47. Batch Creation

Google permits up to:

```text
50 media items
```

per `batchCreate` request, and recommends serial media-item creation requests per user while byte uploads can occur in parallel.  [oai_citation:20‡Google for Developers](https://developers.google.com/photos/library/guides/upload-media)

Recommended MVP strategy:

```text
Parallel byte uploads: maximum 2

Media item creation: serialized per user

Batch size: initially 1
```

Starting with one item per creation request simplifies:

- item-level persistence;
- recovery;
- failure classification;
- cleanup safety;
- auditability.

Batching may be introduced after correctness is proven.

---

# 48. Media Item Success

An item is considered externally created only when the result contains a valid:

```text
mediaItem.id
```

Do not consider the operation successful based only on:

- HTTP 200;
- upload token;
- empty status;
- accepted request;
- album existence.

The application must persist:

```text
google_photos_media_item_id
google_photos_product_url
uploaded_at
```

when returned.

---

# 49. Album Association

The preferred flow creates the media item directly in the target album by including:

```text
albumId
```

in `mediaItems.batchCreate`.

A media item is always added to the user's library and can only be added during this flow to albums created by the application.  [oai_citation:21‡Google for Developers](https://developers.google.com/photos/library/guides/upload-media)

---

# 50. Adding Existing App-Created Media to an Album

The Library API supports adding app-created media items to app-created albums.

Endpoint concept:

```http
POST /v1/albums/{albumId}:batchAddMediaItems
```

Important limitation:

- invalid album or media identifiers cause the entire request to fail;
- partial success is not supported for this operation;
- album capacity remains 20,000 items.  [oai_citation:22‡Google for Developers](https://developers.google.com/photos/library/guides/manage-albums)

The MVP should prefer assigning the album during media item creation.

---

# 51. Supported Photo Formats

Officially documented accepted photo types include:

```text
AVIF
BMP
GIF
HEIC
ICO
JPG
PNG
TIFF
WEBP
Some RAW formats
```

Maximum photo file size:

```text
200 MB
```

Google notes that images larger than 50 MB may experience performance issues.  [oai_citation:23‡Google for Developers](https://developers.google.com/photos/library/guides/upload-media)

---

# 52. Supported Video Formats

Officially documented accepted video types include:

```text
3GP
3G2
ASF
AVI
DIVX
M2T
M2TS
M4V
MKV
MMV
MOD
MOV
MP4
MPG
MTS
TOD
WMV
```

Maximum video file size:

```text
20 GB
```

 [oai_citation:24‡Google for Developers](https://developers.google.com/photos/library/guides/upload-media)

---

# 53. File Compatibility Validation

The application must validate using:

- MIME type;
- extension;
- file size;
- Drive download capability;
- non-zero content;
- upload API response.

Extension alone is not sufficient.

A file may be classified as:

```text
supported_photo
supported_video
unsupported_mime_type
unsupported_extension
file_too_large
missing_metadata
permission_denied
manual_review_required
```

---

# 54. Original Quality and User Storage

Media uploaded through the Google Photos Library API is stored in original quality and counts toward the user's Google Account storage.

Google instructs applications to notify users when uploads exceed 25 MB per user.  [oai_citation:25‡Google for Developers](https://developers.google.com/photos/library/guides/upload-media)

The dry run must display:

```text
Estimated upload size

Uploads use Google Account storage

Files are uploaded at original quality
```

---

# 55. Video Processing

A newly created video media item may require additional processing by Google Photos.

The application must not assume that:

```text
mediaItem.id returned
```

means the video is immediately playable in every Photos interface.

For the migration safety flow, the MVP considers successful media item creation and persisted ID as the external creation confirmation.

A later enhancement may verify media accessibility after processing.

---

# 56. App-Created Albums Listing

The application should display only:

```text
albums created by this OAuth client/application
```

Recommended sources:

1. Local `app_albums` table.
2. Google Photos Library API list/get for app-created data.
3. Reconciliation between local and external state.

Changing the OAuth client ID may prevent the new client from accessing resources created under the previous client ID. Google notes that resources created with a specific client ID can only be accessed or modified using that same client ID.  [oai_citation:26‡Google for Developers](https://developers.google.com/photos/overview/configure-your-app?utm_source=chatgpt.com)

---

# 57. Local Album Registry

The local database remains essential because it stores:

- source Drive folder;
- final album title;
- Google Photos album ID;
- OAuth client ownership context;
- migration association;
- creation result;
- reconciliation status.

Do not rely only on searching album titles.

---

# 58. Duplicate Detection Limitation

The application cannot reliably compare against every album in the user's full Google Photos library.

Therefore:

```text
Japan
Japan (2)
Japan (3)
```

must be determined using:

- locally managed albums;
- app-created albums visible to the current OAuth client;
- titles reserved by active migrations.

The UI should describe these as:

```text
Application-managed album names
```

not globally unique Google Photos names.

---

# 59. Google Photos Quotas

The documented Google Photos Library API quota is:

```text
10,000 requests per project per day
```

This includes Library API operations such as:

- uploads;
- listing;
- media creation;
- album operations.

Accessing media bytes from a Photos base URL has a separate documented limit of:

```text
75,000 requests per project per day
```

Quota exhaustion returns HTTP `429`.  [oai_citation:27‡Google for Developers](https://developers.google.com/photos/overview/api-limits-quotas)

---

# 60. Quota Impact Estimation

For each migrated file, the workflow may require multiple requests:

```text
Drive metadata/list request

Drive download request

Photos upload request

Photos batchCreate request

Drive cleanup request
```

Album operations add additional requests.

The system should estimate Photos API usage separately from Drive API usage.

---

# 61. Quota Monitoring

The backend should record:

```text
provider
operation
HTTP status
request timestamp
retry attempt
quota-related error
```

The dashboard may later show:

```text
Requests today
Rate-limit events
Pending retry jobs
```

The application must not claim an exact remaining quota unless Google provides it.

---

# 62. Rate-Limit Handling

Retryable responses commonly include:

```text
429
500
502
503
504
```

Google recommends exponential backoff for quota and temporary failures.  [oai_citation:28‡Google for Developers](https://developers.google.com/photos/library/guides/upload-media)

Recommended algorithm:

```text
delay = min(max_delay, base_delay × 2^attempt) + jitter
```

Suggested defaults:

```dotenv
GOOGLE_RETRY_BASE_SECONDS=1
GOOGLE_RETRY_MAX_SECONDS=120
GOOGLE_MAX_RETRIES=5
```

`GOOGLE_MAX_RETRIES` bounds HTTP-level retries for a single outbound call within one job attempt. It is distinct from the worker-level `MAX_RETRIES` (`04-docker.md` §14.4), which bounds business-level retries of a whole job or migration item (DEC-039).

Honor `Retry-After` when present and valid.

**Implementation status (DEC-072):** as of Phase 10 hardening, this HTTP-level retry — including honoring `Retry-After` — is **not yet implemented**. `GOOGLE_RETRY_BASE_SECONDS`/`GOOGLE_RETRY_MAX_SECONDS`/`GOOGLE_MAX_RETRIES` are declared in `Settings` but not read anywhere; a 429/5xx from Drive or Photos today raises immediately and is retried only at the job level (`compute_backoff_seconds`, a whole new job attempt rather than a single HTTP call). DEC-072 explains why this was deliberately deferred rather than rushed: `GooglePhotosAdapter.create_media_item` must never be transparently auto-retried (DEC-058's Critical Ambiguity Window), so a safe implementation needs a per-endpoint idempotency review this hardening pass did not have scope for.

**Worker-level rate-limit cooldown (DEC-073):** job-level retry alone does not stop the worker from *starting new* `process_media_item`/`create_album` job attempts while Google is actively rate-limiting the Photos Library API — observed in production as a sustained 429 storm (~one `create_media_item` call every 2-3 seconds, zero successes) once the account's `10,000 requests/day` quota (SS59) was exhausted, since `UPLOAD_CONCURRENCY` kept pulling fresh items from the queue instead of pausing. To bound this without touching the deferred per-call retry above (still out of scope, same DEC-058 idempotency concern — this only paces *when a new job attempt starts*, never retries an in-flight call), the worker now tracks a process-wide cooldown (`app/worker/photos_rate_limit_cooldown.py`): after any `process_media_item`/`create_album` job attempt fails with `GOOGLE_RATE_LIMITED` (SS64's mapping — note this is the `code=` every real raise site actually passes, which overrides `RateLimitError`'s own class-level `code = "RATE_LIMITED"` default), `claim_next` stops claiming those two job types for `PHOTOS_RATE_LIMIT_COOLDOWN_SECONDS` (default 300s, `04-docker.md` §14.4). Unrelated job types (Drive cleanup, inventory, exports) are unaffected and keep draining normally. This does not distinguish a short burst limit from a full daily quota exhaustion — during the latter, the worker simply retries every cooldown window until the quota resets, which is a deliberate, low-cost trade-off rather than an attempt to read/estimate remaining quota (SS61: "must not claim an exact remaining quota unless Google provides it").

---

# 63. Non-Retryable Errors

Examples:

```text
400 INVALID_ARGUMENT
401 after failed refresh
403 insufficient permission
404 permanent resource not found
409 invalid state conflict
```

The exact classification depends on:

- operation;
- Google error reason;
- current item state;
- whether external success is uncertain.

Do not classify only by HTTP status.

---

# 64. Error Normalization

Suggested mappings:

| Google Context | Application Error |
|---|---|
| OAuth refresh rejected | `AUTH_REFRESH_FAILED` |
| Missing Drive permission | `DRIVE_PERMISSION_DENIED` |
| File no longer exists | `DRIVE_FILE_NOT_FOUND` |
| Download interrupted | `DRIVE_DOWNLOAD_FAILED` |
| Drive Trash rejected | `DRIVE_TRASH_FAILED` |
| Album create rejected | `PHOTOS_ALBUM_CREATE_FAILED` |
| Byte upload rejected | `PHOTOS_UPLOAD_FAILED` |
| Media item result failed | `PHOTOS_MEDIA_ITEM_CREATE_FAILED` |
| HTTP 429 | `GOOGLE_RATE_LIMITED` |
| Temporary server failure | `GOOGLE_TEMPORARY_FAILURE` |
| Unsupported file | `UNSUPPORTED_FORMAT` |
| File exceeds API limit | `FILE_TOO_LARGE` |
| Request timeout | `NETWORK_TIMEOUT` |

---

# 65. Google Error Payloads

External error responses may include:

- HTTP status;
- error code;
- message;
- reason;
- request metadata;
- item-level status.

The application should persist only sanitized, necessary information.

Do not persist indiscriminately:

- full authorization headers;
- access tokens;
- upload tokens;
- complete raw request bodies;
- binary content;
- cookies.

---

# 66. Network Timeouts

Configure distinct timeouts:

```text
Connect timeout
Read timeout
Write timeout
Pool timeout
```

Example initial values:

```dotenv
GOOGLE_CONNECT_TIMEOUT_SECONDS=15
GOOGLE_READ_TIMEOUT_SECONDS=120
GOOGLE_UPLOAD_TIMEOUT_SECONDS=900
```

Large video uploads may require longer operation-specific timeouts.

---

# 67. HTTP Client

Recommended backend client:

```text
HTTPX
```

Use:

- connection pooling;
- streaming;
- explicit timeouts;
- retry orchestration in application code;
- sanitized request logging;
- dependency injection;
- mock transport for tests.

Retry logic should not be hidden entirely inside an HTTP adapter because business state must be persisted between attempts.

---

# 68. API Adapter Interfaces

Recommended interfaces:

```text
GoogleOAuthPort
GoogleDrivePort
GooglePhotosPort
```

---

## 68.1 `GoogleDrivePort`

Suggested operations:

```text
list_root_folders
list_child_folders
search_folders
list_direct_files
get_file_metadata
download_file
trash_file
refresh_credentials
```

---

## 68.2 `GooglePhotosPort`

Suggested operations:

```text
create_album
get_album
list_app_created_albums
upload_bytes
start_resumable_upload
upload_resumable_chunk
create_media_item
add_media_items_to_album
get_app_created_media_item
```

Only implement operations required by the approved phase.

---

# 69. Adapter Return Models

Adapters should return explicit application models.

Example:

```text
DriveFolder
DriveFile
DownloadStream
PhotosAlbum
PhotosUploadToken
PhotosMediaItem
GoogleApiError
```

Do not allow raw provider responses to spread through domain logic.

---

# 70. Idempotency and External APIs

Google Photos does not provide the application with a general duplicate-prevention guarantee for the project workflow.

The application must enforce local retry safety.

Rules:

- a new user-requested migration uploads the file again;
- retrying a persisted successful item must not upload again;
- album creation retry reuses a persisted album ID;
- cleanup retry never repeats Photos operations;
- uncertain media creation requires reconciliation or manual review.

---

# 71. Critical Ambiguity Window

The most dangerous failure window is:

```text
Google Photos created media item

↓

Worker crashed before local persistence
```

The application may not know whether the media exists.

In this situation:

- do not move the Drive source to Trash;
- do not mark the item completed;
- do not blindly assume the upload failed;
- attempt reconciliation using app-created data when possible;
- otherwise move the item to `manual_action_required`.

Safety is more important than avoiding a possible duplicate.

---

# 72. Album Creation Ambiguity

If an album creation request times out after reaching Google:

1. Search or list app-created albums when possible.
2. Compare local migration context and planned title.
3. Reuse an unambiguous matching album.
4. Avoid repeated creation when external success is likely.
5. If ambiguity remains, record manual review or create a clearly versioned album according to approved policy.

The local database should persist a client-generated operation correlation identifier even though Google may not support it as an idempotency key.

---

# 73. Upload Order

Recommended item sequence:

```text
Validate metadata

↓

Download or stream Drive file

↓

Validate local content

↓

Upload bytes to Photos

↓

Receive upload token

↓

Create media item in target album

↓

Receive media item ID

↓

Persist media item ID and audit event

↓

Commit transaction

↓

Move Drive source to Trash

↓

Persist cleanup result
```

This order is mandatory.

---

# 74. Parallelism

Recommended initial limits:

```text
Drive downloads per worker: 2

Photos byte uploads per user: 2

Photos media item creation per user: 1

Drive cleanup operations per user: 1 or 2
```

Concurrency must be configurable and conservative.

---

# 75. Per-User Serialization

Google recommends waiting for one `batchCreate` request to complete before starting the next for the same user.  [oai_citation:29‡Google for Developers](https://developers.google.com/photos/library/guides/upload-media)

The worker must enforce per-user media creation serialization even if different users are processed concurrently in a future version.

---

# 76. Temporary Files

Recommended local path:

```text
/var/app/temp/migrations/{migration_id}/{item_id}.tmp
```

Temporary filenames must not use the raw Drive filename as the actual filesystem path.

The original filename may be passed separately to Google Photos during media item creation.

---

# 77. MIME Type Handling

Prefer Drive metadata MIME type when it matches the downloaded content.

Where practical, validate the content signature.

Examples:

```text
.jpg filename + image/jpeg MIME + valid JPEG signature → supported

.jpg filename + application/pdf MIME → unsupported or review

.mp4 filename + video/mp4 MIME + valid content → supported
```

Do not permit arbitrary content to bypass validation using a renamed extension.

---

# 78. Filename Handling

The original filename may be included in:

```text
simpleMediaItem.fileName
```

Rules:

- preserve Unicode;
- remove control characters;
- enforce safe length;
- do not use the filename as a local path;
- avoid logging sensitive names unnecessarily;
- preserve extension when valid.

---

# 79. Descriptions

Google Photos media descriptions should contain meaningful user-created text, not automated metadata or filenames. The documented maximum is 1,000 characters.  [oai_citation:30‡Google for Developers](https://developers.google.com/photos/library/guides/upload-media)

The MVP should omit descriptions unless the user explicitly provides one.

Do not generate descriptions such as:

```text
Migrated automatically from Drive folder X
```

without validating that this use complies with current guidance.

---

# 80. Data Privacy

The application processes:

- Google account identity;
- folder names;
- file names;
- file metadata;
- media bytes;
- Google resource identifiers;
- OAuth tokens.

Rules:

- media bytes exist locally only as long as required;
- temporary files must be cleaned;
- tokens must be encrypted;
- sensitive fields must not appear in logs;
- users must be informed before source cleanup;
- scopes must be explained clearly;
- no user data may be reused for unrelated purposes.

Google Photos integrations must comply with the Photos API User Data and Developer Policy.  [oai_citation:31‡Google for Developers](https://developers.google.com/photos/support/api-policy?utm_source=chatgpt.com)

---

# 81. Consent Screen Explanation

Suggested Drive permission explanation:

```text
The application needs access to the Google Drive folders you choose so it can
identify supported photos and videos, copy them to Google Photos, and move only
successfully migrated source files to Google Drive Trash after your approval.
```

Suggested Photos permission explanation:

```text
The application creates new Google Photos albums and uploads the photos and
videos selected from Google Drive. It only manages albums and media created by
this application.
```

---

# 82. Destructive Action Disclosure

Before execution, the UI must display:

```text
After each photo or video is successfully created in Google Photos and recorded
by the application, the original Google Drive file will be moved to Trash.

Files are not permanently deleted.

Unsupported files remain in Google Drive.
```

The user must explicitly confirm this behavior.

---

# 83. Development and Testing Mode

During development:

- OAuth consent screen may remain in Testing status;
- only configured test users may authenticate;
- test users should use non-sensitive sample files;
- the project should not use personal production folders;
- API side effects must be reviewed manually;
- OAuth credentials must never be committed.

---

# 84. OAuth Verification Considerations

Public use may require:

- verified domain;
- privacy policy;
- terms of service;
- authorized application homepage;
- scope justification;
- demonstration video;
- Google verification;
- restricted-scope review;
- possible independent security assessment.

This is especially important if the final Drive implementation requires:

```text
https://www.googleapis.com/auth/drive
```

Google states that restricted scopes require stronger verification and that storing or transmitting restricted data through servers may require a security assessment.  [oai_citation:32‡Google for Developers](https://developers.google.com/workspace/drive/api/guides/api-specific-auth)

---

# 85. Local-Only Deployment Consideration

Although the application runs locally, OAuth still communicates with Google.

A local deployment does not automatically remove:

- consent-screen requirements;
- scope classification;
- verification rules;
- user data policy obligations;
- API quota limits.

Whether a private local tool can remain in testing mode depends on the user set and Google Cloud project configuration.

---

# 86. API Versioning

Use:

```text
Google Drive API v3
Google Photos Library API v1
```

Provider version identifiers should remain isolated inside adapters.

The domain layer must not depend on provider URL structures.

---

# 87. Release Monitoring

Before each application release, review:

- Google Drive release notes;
- Google Photos release notes;
- authorization scopes;
- accepted file formats;
- file-size limits;
- quotas;
- OAuth verification requirements;
- API deprecations;
- policy updates.

The 2025 Google Photos changes demonstrate that API capabilities can change materially.  [oai_citation:33‡Google for Developers](https://developers.google.com/photos/support/updates)

---

# 88. Required Proofs of Concept

Before completing API integration, create controlled proofs of concept.

## POC 1 — OAuth

Validate:

- Drive and Photos scopes can coexist;
- refresh token is received;
- token refresh works;
- multiple users remain isolated.

## POC 2 — Drive Folder Access

Validate:

- root listing;
- child listing;
- multiple folders;
- direct file listing;
- pagination;
- `drive.file` behavior;
- full `drive` behavior if required.

## POC 3 — Drive Download

Validate:

- image download;
- video download;
- streaming;
- checksum;
- permission errors;
- large files.

## POC 4 — Photos Album Creation

Validate:

- album creation;
- album ID persistence;
- duplicate names;
- app-created album retrieval;
- OAuth client ownership.

## POC 5 — Photos Upload

Validate:

- photo;
- video;
- raw upload;
- resumable upload;
- upload token;
- media item creation;
- album association;
- partial failure.

## POC 6 — Drive Trash

Validate:

- successful Trash;
- already-trashed source;
- permission failure;
- missing file;
- reconciliation after timeout.

---

# 89. Live API Test Dataset

Recommended Drive structure:

```text
api-test-root/
├── japan/
│   ├── photo-small.jpg
│   ├── photo-large.jpg
│   ├── video-short.mp4
│   ├── unsupported.pdf
│   ├── renamed-invalid.jpg
│   └── nested/
│       └── ignored.jpg
├── japan-duplicate/
│   └── photo.png
└── empty/
```

Expected results:

- supported direct media is identified;
- nested content is ignored;
- PDF remains in Drive;
- invalid renamed file is rejected;
- empty folder creates no Photos album;
- duplicate source names receive managed suffixes;
- successfully uploaded media appears in the correct album;
- only successfully migrated sources move to Trash.

---

# 90. API Integration Test Matrix

| Operation | Success | Permission | Timeout | Rate Limit | Not Found | Restart |
|---|---:|---:|---:|---:|---:|---:|
| OAuth callback | Yes | Yes | Yes | N/A | N/A | Yes |
| Token refresh | Yes | Yes | Yes | Yes | N/A | Yes |
| Drive list folders | Yes | Yes | Yes | Yes | N/A | Yes |
| Drive list files | Yes | Yes | Yes | Yes | Yes | Yes |
| Drive download | Yes | Yes | Yes | Yes | Yes | Yes |
| Photos create album | Yes | Yes | Yes | Yes | N/A | Yes |
| Photos upload bytes | Yes | Yes | Yes | Yes | N/A | Yes |
| Photos create media | Yes | Yes | Yes | Yes | N/A | Yes |
| Drive move to Trash | Yes | Yes | Yes | Yes | Yes | Yes |

---

# 90.1. Real Google API Validation Log

08-testes.md §33 requires real Google API validation results to be documented here when they reveal limitations or behavior differences. This log records what real-account manual validation (against the developer's own live Google Drive and Google Photos accounts, following each phase's implementation) actually found, phase by phase — as distinct from the automated test suite, which runs entirely against fake adapters and never touches a real Google API.

## Phase 5 — Album Creation

- The Google Photos Library API must be individually enabled in Google Cloud Console (APIs & Services), separately from OAuth scope consent (§4 step 3 above). The correct scopes were already granted to the stored OAuth credential, but every Photos API call still failed with a real `403 Forbidden` until this project setting was turned on — easy to miss since Drive calls keep working fine without it. Once enabled, the already-queued/retry-scheduled `create_album` jobs succeeded automatically on their next scheduled retry with no manual intervention, confirming the automatic-retry design (DEC-056) works as intended against a real failure, not just the fake adapter.

## Phase 6 — Upload Pipeline

- A first real-account run uploading 48 files to a single album surfaced two real bugs the fake-adapter test suite never caught:
  - Every real `create_media_item` call failed with a genuine `400 Bad Request`. Root cause: the internal `app_albums.id` was being passed as Google's `albumId` instead of `AppAlbum.google_photos_album_id`. The fake Photos adapter never validated `album_id`, so nothing caught this until a real call rejected it.
  - `AppAlbum.media_item_count` was never incremented on a successful real upload (always showed 0 in the dashboard regardless of real upload success).
- A second real-account run (after both fixes above) uploaded all 48 items correctly and the album appeared correctly in Google Photos, but the dashboard's own album panel showed only 24. Root cause: the fix for the bug above used an in-place `+= 1` increment, which loses updates under real worker concurrency (two `process_media_item` jobs for the same album, in separate DB sessions, both reading the same stale count). Fixed by switching to a recompute-based counter (`AppAlbum.apply_media_item_count`), matching 05-modelo-dados.md §26's existing "derived, not incrementally trusted" rule.
- All three were caught only by real-account manual testing, not the fake-adapter suite that had already gated approval up to that point — the reason 08-testes.md §33 requires this validation as a separate, mandatory step rather than treating "all automated tests pass" as sufficient on its own.

## Phase 7 — Validation & Drive Cleanup

- Files and the album/photos migrated correctly to Google Photos, but the selected Drive folder itself remained in Drive after all its files were moved to Trash — not a defect against the originally documented scope (05-modelo-dados.md never modeled folder-level trashing), but a real gap the user asked to close. Implemented as DEC-065: the folder is also moved to Trash, but only once it reaches `status == "completed"` *and* a fresh Drive listing taken immediately before the destructive call confirms it is still genuinely empty.

## Phase 8 — Retry, Recovery and Cancellation

- Retry at all three levels (single file, folder, entire migration) confirmed against real Drive/Photos accounts, including automatic album-creation retry when the album itself never got created.
- Cancelling a migration while a real upload was in flight confirmed the in-progress file finished cleanly (no partial/corrupt media item) and no new files started afterward.

## Phase 9 — Progress, History and Reports

- No new real Google API surface was exercised this phase — migration history, review-item panels, audit timeline, CSV exports, the dashboard summary and worker health all read only already-persisted local data (SQLite), never calling Drive or Photos directly. Manual browser validation was performed and approved, but it validates UI/data-correctness, not new Google API behavior.

## Phase 10 — Hardening

- No new real Google API interaction this phase (security/reliability hardening and documentation only). The hardening audit did surface a documentation/implementation gap in the *Google API retry design* itself: `GOOGLE_RETRY_BASE_SECONDS`/`GOOGLE_RETRY_MAX_SECONDS`/`GOOGLE_MAX_RETRIES` (DEC-039) were declared in `Settings` since early phases but never actually read by `GoogleDriveAdapter`/`GooglePhotosAdapter` — HTTP-level retry-with-backoff for a single outbound call was never implemented, only the separate job-level retry. Recorded as DEC-072 (deliberately deferred, not fixed this phase — implementing it safely requires excluding `GooglePhotosAdapter.create_media_item` from any transparent retry, per DEC-058's Critical Ambiguity Window).

## Known limitation not yet re-validated

- `GoogleAccessTokenService`'s refresh path is covered by unit tests against a fake adapter and is wired to every real Drive endpoint, but an actual live-expired-token refresh has never been manually observed against real Google (would require waiting out a real token's ~1 hour lifetime). Tracked as a pending real-account validation, not a known defect.

---

# 91. Environment Variables

```dotenv
GOOGLE_CLIENT_ID=
GOOGLE_CLIENT_SECRET=
GOOGLE_REDIRECT_URI=http://localhost:8000/api/auth/google/callback

GOOGLE_DRIVE_SCOPE_MODE=drive_file

GOOGLE_RETRY_BASE_SECONDS=1
GOOGLE_RETRY_MAX_SECONDS=120
GOOGLE_MAX_RETRIES=5
# ^ declared but not yet read by any code — HTTP-level retry is not
# implemented yet (DEC-072, §62 above has the full "Implementation status"
# note). Business-level retry (whole job attempts) already works via
# MAX_RETRIES and does not depend on these three.

GOOGLE_CONNECT_TIMEOUT_SECONDS=15
GOOGLE_READ_TIMEOUT_SECONDS=120
GOOGLE_UPLOAD_TIMEOUT_SECONDS=900

PHOTOS_RESUMABLE_UPLOAD_THRESHOLD_MB=50
PHOTOS_MEDIA_CREATE_BATCH_SIZE=1
UPLOAD_CONCURRENCY=2
```

Possible values:

```text
GOOGLE_DRIVE_SCOPE_MODE=drive_file
GOOGLE_DRIVE_SCOPE_MODE=full_drive
```

The backend must map these values to predefined scopes.

A raw arbitrary scope string must not be accepted from the frontend.

---

# 92. Recommended Scope Constants

```python
OPENID_SCOPES = [
    "openid",
    "email",
    "profile",
]

DRIVE_FILE_SCOPE = (
    "https://www.googleapis.com/auth/drive.file"
)

DRIVE_FULL_SCOPE = (
    "https://www.googleapis.com/auth/drive"
)

PHOTOS_SCOPES = [
    "https://www.googleapis.com/auth/photoslibrary.appendonly",
    "https://www.googleapis.com/auth/photoslibrary.readonly.appcreateddata",
]
```

Add the edit scope only after a documented requirement.

---

# 93. Logging Requirements

Each provider request should log sanitized operational metadata:

```text
provider
operation
correlation_id
user_id
migration_id
item_id
attempt
duration_ms
HTTP status
normalized result
```

Never log:

```text
Authorization header
access token
refresh token
OAuth code
upload token
cookie
binary content
client secret
```

---

# 94. Metrics

Recommended metrics:

```text
google_drive_requests_total
google_photos_requests_total
google_api_errors_total
google_api_rate_limits_total
drive_download_bytes_total
photos_upload_bytes_total
photos_media_items_created_total
drive_files_trashed_total
google_request_duration_ms
```

Metrics must not include file names or user emails as labels.

---

# 95. API Acceptance Criteria

Google API integration is complete when:

- [ ] Google Cloud configuration is documented.
- [ ] Required APIs are enabled.
- [ ] OAuth callback validates state.
- [ ] Refresh tokens are encrypted.
- [ ] Google tokens never reach the frontend.
- [ ] Drive scope strategy is validated.
- [ ] Root folders can be listed.
- [ ] Child folders can be listed.
- [ ] Direct files can be inventoried.
- [ ] Subfolders are ignored.
- [ ] Drive downloads are streamed.
- [ ] Download capability is checked.
- [ ] Supported media is classified correctly.
- [ ] App-created Photos albums can be created.
- [ ] Album IDs are persisted.
- [ ] Media bytes can be uploaded.
- [ ] Upload token is treated as temporary.
- [ ] Media item ID is persisted.
- [ ] Media is assigned to the correct album.
- [ ] Drive cleanup occurs only after persisted success.
- [ ] Cleanup moves files to Trash.
- [ ] Retry uses exponential backoff.
- [ ] Rate-limit errors are normalized.
- [ ] App-created album restrictions are respected.
- [ ] Quotas and storage impact are shown to the user.
- [ ] Live API tests use dedicated sample data.
- [ ] API limitations are documented.
- [ ] No undocumented Google behavior is assumed.

---

# 96. Final API Decisions

## Adopted for MVP

- Google Drive API v3.
- Google Photos Library API v1.
- User OAuth 2.0.
- Backend-only token handling.
- Full `drive` scope for Drive access, not `drive.file` (DEC-019 — resolved via
  live POC: `drive.file` returned no visibility into a real account's
  existing folder structure; see §14).
- App-created Google Photos albums.
- App-created Google Photos media.
- Two-step Photos upload.
- Persist media item ID before Drive cleanup.
- Move source files to Drive Trash.
- Stream Drive downloads.
- Use resumable Photos upload for large files.
- Use conservative per-user concurrency.
- Retry transient failures with exponential backoff.
- Use local records for retry idempotency.
- Display only application-managed Photos albums.
- Warn users about Google Account storage usage.

## Pending Validation

- Exact OAuth verification requirements for intended distribution (deferred
  while the app stays in Testing status — DEC-035).
- Best recovery strategy after uncertain media item creation.
- Whether batch size greater than one is worth implementing.
- Whether video post-processing validation is necessary.

## Deferred

- Browsing the user's full existing Google Photos library.
- Google Photos Picker integration.
- Shared album management.
- Shared Drive support.
- Permanent Drive deletion.
- Recursive Drive folder migration.
- Media removal from Google Photos.
- Album splitting above 20,000 items.
- Global duplicate detection.
- Synchronization.
- Service-account authentication.
- Multiple OAuth client IDs.
- Public commercial release verification.

These items must only be introduced after validating current Google API capabilities and product requirements.