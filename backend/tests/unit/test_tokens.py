import pytest

from app.infrastructure.security.tokens import generate_random_token, hash_token

pytestmark = pytest.mark.unit


def test_generate_random_token_is_unique_across_calls() -> None:
    tokens = {generate_random_token() for _ in range(100)}

    assert len(tokens) == 100


def test_generate_random_token_is_url_safe() -> None:
    token = generate_random_token()

    assert all(char.isalnum() or char in "-_" for char in token)


def test_hash_token_is_deterministic() -> None:
    token = "some-raw-session-token"

    assert hash_token(token) == hash_token(token)


def test_hash_token_does_not_reveal_the_raw_token() -> None:
    token = "some-raw-session-token"

    assert token not in hash_token(token)


def test_hash_token_differs_for_different_tokens() -> None:
    assert hash_token("token-a") != hash_token("token-b")
