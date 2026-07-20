from collections.abc import Sequence
from dataclasses import dataclass

from app.domain.errors import AuthenticationError
from app.integrations.google.models import GoogleTokenResponse, GoogleUserInfo


@dataclass
class _RegisteredCode:
    token_response: GoogleTokenResponse
    user_info: GoogleUserInfo


class FakeGoogleOAuthAdapter:
    """In-memory GoogleOAuthPort implementation for tests (08-testes.md SS14).

    No network access, fully deterministic. Tests register a fake
    authorization code with the identity it should resolve to, then drive
    the real use cases exactly as the real callback would.
    """

    def __init__(self) -> None:
        self._codes: dict[str, _RegisteredCode] = {}
        self._user_info_by_access_token: dict[str, GoogleUserInfo] = {}
        self._refresh_tokens: dict[str, GoogleTokenResponse] = {}
        self.fail_code_exchange = False
        self.fail_refresh = False
        self.last_authorization_url: str | None = None

    def register_code(
        self,
        code: str,
        *,
        sub: str,
        email: str,
        access_token: str | None = None,
        refresh_token: str | None = "fake-refresh-token",
        name: str | None = None,
        picture: str | None = None,
        scope: str = "openid email profile",
    ) -> None:
        # Defaulting to a code-derived token (rather than one fixed literal)
        # means two calls with different `code`s never collide even if the
        # caller does not think to pass a distinct access_token itself.
        resolved_access_token = (
            access_token if access_token is not None else f"fake-access-token-{code}"
        )

        token_response = GoogleTokenResponse(
            access_token=resolved_access_token,
            refresh_token=refresh_token,
            expires_in=3600,
            scope=scope,
            token_type="Bearer",
        )
        user_info = GoogleUserInfo(
            sub=sub, email=email, email_verified=True, name=name, picture=picture
        )
        self._codes[code] = _RegisteredCode(token_response=token_response, user_info=user_info)
        self._user_info_by_access_token[resolved_access_token] = user_info
        if refresh_token is not None:
            self._refresh_tokens[refresh_token] = token_response

    def register_refresh_token(
        self,
        refresh_token: str,
        *,
        new_access_token: str,
        new_refresh_token: str | None = None,
        expires_in: int = 3600,
    ) -> None:
        """Registers what `refresh_access_token` should return for an
        existing refresh token — used to test token-refresh behavior
        directly, without a prior authorization code exchange."""
        self._refresh_tokens[refresh_token] = GoogleTokenResponse(
            access_token=new_access_token,
            refresh_token=new_refresh_token,
            expires_in=expires_in,
            scope="openid email profile",
            token_type="Bearer",
        )

    def build_authorization_url(
        self, *, state: str, redirect_uri: str, scopes: Sequence[str] = ()
    ) -> str:
        scope_param = "+".join(scopes)
        url = (
            "https://accounts.google.com/o/oauth2/v2/auth"
            f"?state={state}&redirect_uri={redirect_uri}&scope={scope_param}"
        )
        self.last_authorization_url = url
        return url

    async def exchange_code_for_tokens(
        self, *, code: str, redirect_uri: str
    ) -> GoogleTokenResponse:
        if self.fail_code_exchange or code not in self._codes:
            raise AuthenticationError(
                "Google rejected the OAuth token request.", code="AUTH_CODE_EXCHANGE_FAILED"
            )
        return self._codes[code].token_response

    async def get_user_info(self, *, access_token: str) -> GoogleUserInfo:
        user_info = self._user_info_by_access_token.get(access_token)
        if user_info is None:
            raise AuthenticationError(
                "Google rejected the UserInfo request.", code="AUTH_CODE_EXCHANGE_FAILED"
            )
        return user_info

    async def refresh_access_token(self, *, refresh_token: str) -> GoogleTokenResponse:
        if self.fail_refresh or refresh_token not in self._refresh_tokens:
            raise AuthenticationError(
                "Google rejected the OAuth token request.", code="AUTH_REFRESH_FAILED"
            )
        return self._refresh_tokens[refresh_token]
