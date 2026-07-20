"""Scope constants (09-google-api.md SS92).

Kept separate from any single adapter so use cases, the real adapter and the
fake adapter all agree on the same values instead of importing them from one
another.
"""

# Phase 1 requests identity scopes only; Drive/Photos scopes are added by
# each phase's own "Connect Drive" / "Connect Photos" flow (DEC-042).
IDENTITY_SCOPES = ("openid", "email", "profile")

DRIVE_FILE_SCOPE = "https://www.googleapis.com/auth/drive.file"
DRIVE_FULL_SCOPE = "https://www.googleapis.com/auth/drive"

# Requested together for "Connect Photos" (Phase 5). The read scope is not
# optional in practice: it backs managed album listing and the timeout
# reconciliation flow (09-google-api.md SS12.2/SS72), both required by this
# phase.
PHOTOS_APPEND_SCOPE = "https://www.googleapis.com/auth/photoslibrary.appendonly"
PHOTOS_READONLY_APP_CREATED_SCOPE = (
    "https://www.googleapis.com/auth/photoslibrary.readonly.appcreateddata"
)
PHOTOS_SCOPES = (PHOTOS_APPEND_SCOPE, PHOTOS_READONLY_APP_CREATED_SCOPE)
