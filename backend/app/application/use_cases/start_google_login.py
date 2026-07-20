from collections.abc import Sequence
from dataclasses import dataclass

from app.infrastructure.security.tokens import generate_random_token
from app.integrations.google.oauth_port import GoogleOAuthPort
from app.integrations.google.scopes import IDENTITY_SCOPES


@dataclass(frozen=True)
class StartGoogleLoginResult:
    authorization_url: str
    state: str


class StartGoogleLoginUseCase:
    """Begins a Google OAuth flow (06-fluxos.md SS3).

    Used both for the initial login (identity scopes only, DEC-042) and for
    later incremental-authorization steps such as "Connect Drive"
    (09-google-api.md SS16), which pass a wider `scopes` set. The returned
    `state` is the caller's responsibility to store (as a short-lived
    cookie) and compare against the callback's `state` query parameter
    (09-google-api.md SS10).
    """

    def __init__(self, oauth_port: GoogleOAuthPort, redirect_uri: str) -> None:
        self._oauth_port = oauth_port
        self._redirect_uri = redirect_uri

    def execute(self, *, scopes: Sequence[str] = IDENTITY_SCOPES) -> StartGoogleLoginResult:
        state = generate_random_token()
        authorization_url = self._oauth_port.build_authorization_url(
            state=state, redirect_uri=self._redirect_uri, scopes=scopes
        )
        return StartGoogleLoginResult(authorization_url=authorization_url, state=state)
