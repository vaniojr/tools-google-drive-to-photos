from collections.abc import Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from app.api.dependencies import get_google_drive_port, get_google_oauth_port
from app.infrastructure.config.settings import Settings, get_settings
from app.infrastructure.database.session import create_session_factory, create_sqlite_engine
from app.integrations.google.fake_drive_adapter import FakeGoogleDriveAdapter
from app.integrations.google.fake_oauth_adapter import FakeGoogleOAuthAdapter

BACKEND_ROOT = Path(__file__).resolve().parent.parent
TEST_TOKEN_ENCRYPTION_KEY = Fernet.generate_key().decode()


def _run_migrations(database_url: str) -> None:
    """Apply the real Alembic migrations against the given database URL, so
    tests exercise the same schema path as production (10-coding-standards.md
    SS11.7), instead of a shortcut like Base.metadata.create_all()."""
    cfg = Config(str(BACKEND_ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_ROOT / "migrations"))
    cfg.set_main_option("sqlalchemy.url", database_url)
    command.upgrade(cfg, "head")


@pytest.fixture
def test_settings(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Settings]:
    """An isolated Settings instance backed by a per-test temp SQLite file
    (08-testes.md SS10 prefers file-based SQLite over in-memory)."""
    db_path = tmp_path / "test-app.db"
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{db_path}")
    monkeypatch.setenv("TEMP_DIR", str(tmp_path / "temp"))
    monkeypatch.setenv("EXPORT_DIR", str(tmp_path / "exports"))
    monkeypatch.setenv("LOG_DIR", str(tmp_path / "logs"))
    monkeypatch.setenv("LOG_FORMAT", "text")
    monkeypatch.setenv("TOKEN_ENCRYPTION_KEY", TEST_TOKEN_ENCRYPTION_KEY)
    get_settings.cache_clear()

    yield get_settings()

    get_settings.cache_clear()


@pytest.fixture
def migrated_db(test_settings: Settings) -> Settings:
    _run_migrations(test_settings.database_url)
    return test_settings


@pytest.fixture
def session_factory(migrated_db: Settings) -> Iterator[sessionmaker[Session]]:
    engine = create_sqlite_engine(migrated_db)
    factory = create_session_factory(engine)
    yield factory
    engine.dispose()


@pytest.fixture
def db_session(session_factory: sessionmaker[Session]) -> Iterator[Session]:
    session = session_factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def fake_google_oauth() -> FakeGoogleOAuthAdapter:
    """Deterministic, in-memory stand-in for Google OAuth
    (08-testes.md SS15: "Google OAuth must be mocked in automated tests")."""
    return FakeGoogleOAuthAdapter()


@pytest.fixture
def fake_google_drive() -> FakeGoogleDriveAdapter:
    """Deterministic, in-memory stand-in for the Google Drive API
    (08-testes.md SS15)."""
    return FakeGoogleDriveAdapter()


@pytest.fixture
def client(
    migrated_db: Settings,
    fake_google_oauth: FakeGoogleOAuthAdapter,
    fake_google_drive: FakeGoogleDriveAdapter,
) -> Iterator[TestClient]:
    from app.main import create_app

    app = create_app()
    app.dependency_overrides[get_google_oauth_port] = lambda: fake_google_oauth
    app.dependency_overrides[get_google_drive_port] = lambda: fake_google_drive
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
