import hashlib
import secrets


def generate_random_token(entropy_bytes: int = 32) -> str:
    """A high-entropy, URL-safe random string.

    Used both for session tokens and the OAuth `state` value — 256 bits of
    randomness makes brute-forcing or guessing infeasible without needing a
    signing secret on top (09-google-api.md SS10).
    """
    return secrets.token_urlsafe(entropy_bytes)


def hash_token(token: str) -> str:
    """One-way hash stored in place of a raw session token
    (05-modelo-dados.md SS10 Security Rules: never store the plain token)."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
