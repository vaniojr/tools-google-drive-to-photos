from dataclasses import dataclass


@dataclass(frozen=True)
class GoogleTokenResponse:
    """Adapter-level model for a token endpoint response.

    Kept separate from Google's raw JSON so the rest of the application
    never depends on provider response shapes (09-google-api.md SS69).
    """

    access_token: str
    refresh_token: str | None
    expires_in: int
    scope: str
    token_type: str


@dataclass(frozen=True)
class GoogleUserInfo:
    """Adapter-level model for the OpenID Connect UserInfo response."""

    sub: str
    email: str
    email_verified: bool
    name: str | None
    picture: str | None
