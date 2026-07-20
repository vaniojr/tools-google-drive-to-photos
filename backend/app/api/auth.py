import logging

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import RedirectResponse

from app.api.dependencies import (
    SESSION_COOKIE_NAME,
    get_authenticate_with_google_use_case,
    get_current_session_use_case,
    get_current_user,
    get_logout_use_case,
    get_start_google_login_use_case,
)
from app.application.use_cases.authenticate_with_google import AuthenticateWithGoogleUseCase
from app.application.use_cases.get_current_session import GetCurrentSessionUseCase
from app.application.use_cases.logout import LogoutUseCase
from app.application.use_cases.start_google_login import StartGoogleLoginUseCase
from app.domain.entities import User
from app.infrastructure.config.settings import get_settings
from app.integrations.google.scopes import (
    DRIVE_FILE_SCOPE,
    DRIVE_FULL_SCOPE,
    IDENTITY_SCOPES,
    PHOTOS_SCOPES,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/auth", tags=["auth"])

STATE_COOKIE_NAME = "oauth_state"
STATE_COOKIE_MAX_AGE_SECONDS = 600

# Cookies are not marked Secure: the whole MVP runs on http://localhost and
# HTTPS for localhost is explicitly deferred (04-docker.md SS33).
COOKIE_SECURE = False


@router.get("/google")
async def start_google_login(
    use_case: StartGoogleLoginUseCase = Depends(get_start_google_login_use_case),
) -> RedirectResponse:
    """Starts the OAuth flow (09-google-api.md SS7). The frontend links here
    with a normal <a> navigation, not a fetch call — Google must see a real
    browser redirect."""
    result = use_case.execute()
    response = RedirectResponse(url=result.authorization_url, status_code=302)
    response.set_cookie(
        STATE_COOKIE_NAME,
        result.state,
        max_age=STATE_COOKIE_MAX_AGE_SECONDS,
        httponly=True,
        samesite="lax",
        secure=COOKIE_SECURE,
        path="/api/auth",
    )
    return response


@router.get("/google/connect-drive")
async def connect_drive(
    _current_user: User = Depends(get_current_user),
    use_case: StartGoogleLoginUseCase = Depends(get_start_google_login_use_case),
) -> RedirectResponse:
    """Requests Drive access in addition to the identity scopes already
    granted (09-google-api.md SS16 incremental authorization). The scope is
    resolved server-side from GOOGLE_DRIVE_SCOPE_MODE — never accepted as a
    raw string from the client (09-google-api.md SS91) — and is the full
    `drive` scope by default per DEC-019 (empirically confirmed: drive.file
    returns no visibility into a user's pre-existing folder structure).
    `include_granted_scopes=true` means Google keeps the existing identity
    grant instead of asking again. Requires an existing session so we
    upgrade the already-known user's credentials rather than creating a
    fresh identity."""
    settings = get_settings()
    drive_scope = (
        DRIVE_FULL_SCOPE if settings.google_drive_scope_mode == "full_drive" else DRIVE_FILE_SCOPE
    )
    result = use_case.execute(scopes=[*IDENTITY_SCOPES, drive_scope])
    response = RedirectResponse(url=result.authorization_url, status_code=302)
    response.set_cookie(
        STATE_COOKIE_NAME,
        result.state,
        max_age=STATE_COOKIE_MAX_AGE_SECONDS,
        httponly=True,
        samesite="lax",
        secure=COOKIE_SECURE,
        path="/api/auth",
    )
    return response


@router.get("/google/connect-photos")
async def connect_photos(
    _current_user: User = Depends(get_current_user),
    use_case: StartGoogleLoginUseCase = Depends(get_start_google_login_use_case),
) -> RedirectResponse:
    """Requests Google Photos access in addition to whatever scopes are
    already granted (09-google-api.md SS16 incremental authorization),
    mirroring `connect_drive` above. Both the append and the app-created-data
    read scopes are requested together — the read scope backs managed album
    listing and album-creation timeout reconciliation (SS12.2/SS72), so it is
    not optional in practice for this phase."""
    result = use_case.execute(scopes=[*IDENTITY_SCOPES, *PHOTOS_SCOPES])
    response = RedirectResponse(url=result.authorization_url, status_code=302)
    response.set_cookie(
        STATE_COOKIE_NAME,
        result.state,
        max_age=STATE_COOKIE_MAX_AGE_SECONDS,
        httponly=True,
        samesite="lax",
        secure=COOKIE_SECURE,
        path="/api/auth",
    )
    return response


@router.get("/google/callback")
async def google_callback(
    request: Request,
    code: str | None = None,
    state: str | None = None,
    use_case: AuthenticateWithGoogleUseCase = Depends(get_authenticate_with_google_use_case),
) -> RedirectResponse:
    """Validates `state`, exchanges the code, and redirects the browser back
    to the frontend with a session cookie set (09-google-api.md SS10)."""
    settings = get_settings()
    expected_state = request.cookies.get(STATE_COOKIE_NAME)

    if not code or not state or not expected_state or state != expected_state:
        logger.warning("oauth_callback_invalid_state")
        response = RedirectResponse(
            url=f"{settings.frontend_url}/login?error=invalid_state", status_code=302
        )
        response.delete_cookie(STATE_COOKIE_NAME, path="/api/auth")
        return response

    result = await use_case.execute(
        code=code,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )

    response = RedirectResponse(url=settings.frontend_url, status_code=302)
    response.delete_cookie(STATE_COOKIE_NAME, path="/api/auth")
    response.set_cookie(
        SESSION_COOKIE_NAME,
        result.session_token,
        expires=result.session_expires_at,
        httponly=True,
        samesite="lax",
        secure=COOKIE_SECURE,
        path="/",
    )
    return response


@router.get("/session")
async def get_session(
    user: User = Depends(get_current_user),
    use_case: GetCurrentSessionUseCase = Depends(get_current_session_use_case),
) -> dict[str, object]:
    result = use_case.execute(user)
    return {
        "id": result.user.id,
        "email": result.user.email,
        "displayName": result.user.display_name,
        "profileImageUrl": result.user.profile_image_url,
        "googleConnected": True,
        "driveConnected": result.drive_connected,
        "photosConnected": result.photos_connected,
    }


@router.post("/logout")
async def logout(
    request: Request,
    response: Response,
    use_case: LogoutUseCase = Depends(get_logout_use_case),
) -> dict[str, bool]:
    session_token = request.cookies.get(SESSION_COOKIE_NAME)
    if session_token:
        use_case.execute(session_token)
    response.delete_cookie(SESSION_COOKIE_NAME, path="/")
    return {"success": True}
