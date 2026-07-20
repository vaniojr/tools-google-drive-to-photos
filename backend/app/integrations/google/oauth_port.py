from collections.abc import Sequence
from typing import Protocol

from app.integrations.google.models import GoogleTokenResponse, GoogleUserInfo


class GoogleOAuthPort(Protocol):
    """OAuth operations the application needs from Google
    (09-google-api.md SS68). `FakeGoogleOAuthAdapter` and
    `GoogleOAuthAdapter` both implement this so tests never call Google
    for real (08-testes.md SS15)."""

    def build_authorization_url(
        self, *, state: str, redirect_uri: str, scopes: Sequence[str]
    ) -> str: ...

    async def exchange_code_for_tokens(
        self, *, code: str, redirect_uri: str
    ) -> GoogleTokenResponse: ...

    async def get_user_info(self, *, access_token: str) -> GoogleUserInfo: ...

    async def refresh_access_token(self, *, refresh_token: str) -> GoogleTokenResponse: ...
