import pytest

from app.infrastructure.config.settings import Settings, get_settings

pytestmark = pytest.mark.unit


def test_settings_uses_documented_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in ("APP_ENV", "BACKEND_URL", "DATABASE_URL"):
        monkeypatch.delenv(key, raising=False)

    settings = Settings(_env_file=None)

    assert settings.app_env == "development"
    assert settings.backend_url == "http://localhost:8000"
    assert settings.database_url == "sqlite:////data/app.db"


def test_get_settings_reads_environment_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "test")
    get_settings.cache_clear()

    settings = get_settings()

    assert settings.app_env == "test"
    get_settings.cache_clear()


def test_get_settings_is_cached() -> None:
    get_settings.cache_clear()
    first = get_settings()
    second = get_settings()

    assert first is second
    get_settings.cache_clear()
