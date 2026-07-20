import logging
from collections.abc import Sequence
from urllib.parse import urlencode

import httpx

from app.domain.errors import AuthenticationError
from app.integrations.google.models import GoogleTokenResponse, GoogleUserInfo
from app.integrations.google.scopes import IDENTITY_SCOPES

logger = logging.getLogger(__name__)

AUTHORIZATION_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
USERINFO_ENDPOINT = "https://openidconnect.googleapis.com/v1/userinfo"


class GoogleOAuthAdapter:
    """Real Google OAuth 2.0 / OpenID Connect adapter (09-google-api.md).

    Identity comes from the UserInfo endpoint rather than id_token
    verification (DEC-041); no Google-specific library beyond httpx is
    required.
    """

    def __init__(
        self, *, client_id: str, client_secret: str, http_client: httpx.AsyncClient
    ) -> None:
        self._client_id = client_id
        self._client_secret = client_secret
        self._http = http_client

    def build_authorization_url(
        self, *, state: str, redirect_uri: str, scopes: Sequence[str] = IDENTITY_SCOPES
    ) -> str:
        params = {
            "client_id": self._client_id,
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": " ".join(scopes),
            "state": state,
            "access_type": "offline",
            "prompt": "consent",  # DEC-043: always, to guarantee a refresh token
            "include_granted_scopes": "true",
        }
        return f"{AUTHORIZATION_ENDPOINT}?{urlencode(params)}"

    async def exchange_code_for_tokens(
        self, *, code: str, redirect_uri: str
    ) -> GoogleTokenResponse:
        response = await self._http.post(
            TOKEN_ENDPOINT,
            data={
                "code": code,
                "client_id": self._client_id,
                "client_secret": self._client_secret,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            },
        )
        return self._parse_token_response(
            response, operation="exchange_code_for_tokens", error_code="AUTH_CODE_EXCHANGE_FAILED"
        )

    async def refresh_access_token(self, *, refresh_token: str) -> GoogleTokenResponse:
        response = await self._http.post(
            TOKEN_ENDPOINT,
            data={
                "refresh_token": refresh_token,
                "client_id": self._client_id,
                "client_secret": self._client_secret,
                "grant_type": "refresh_token",
            },
        )
        return self._parse_token_response(
            response, operation="refresh_access_token", error_code="AUTH_REFRESH_FAILED"
        )

    def _parse_token_response(
        self, response: httpx.Response, *, operation: str, error_code: str
    ) -> GoogleTokenResponse:
        logger.info(
            "google_oauth_request",
            extra={"operation": operation, "status": response.status_code},
        )
        if response.status_code != 200:
            raise AuthenticationError("Google rejected the OAuth token request.", code=error_code)

        body = response.json()
        return GoogleTokenResponse(
            access_token=body["access_token"],
            refresh_token=body.get("refresh_token"),
            expires_in=body["expires_in"],
            scope=body.get("scope", ""),
            token_type=body.get("token_type", "Bearer"),
        )

    async def get_user_info(self, *, access_token: str) -> GoogleUserInfo:
        response = await self._http.get(
            USERINFO_ENDPOINT,
            headers={"Authorization": f"Bearer {access_token}"},
        )
        logger.info(
            "google_oauth_request",
            extra={"operation": "get_user_info", "status": response.status_code},
        )
        if response.status_code != 200:
            raise AuthenticationError(
                "Google rejected the UserInfo request.", code="AUTH_CODE_EXCHANGE_FAILED"
            )

        body = response.json()
        return GoogleUserInfo(
            sub=body["sub"],
            email=body["email"],
            email_verified=bool(body.get("email_verified", False)),
            name=body.get("name"),
            picture=body.get("picture"),
        )
