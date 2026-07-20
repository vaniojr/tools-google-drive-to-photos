from collections.abc import Generator
from contextlib import contextmanager
from sqlite3 import Connection as SQLite3Connection
from typing import Any

from sqlalchemy import event
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.infrastructure.config.settings import Settings


def create_sqlite_engine(settings: Settings) -> Engine:
    """Create the SQLAlchemy engine with the SQLite pragmas required by
    05-modelo-dados.md SS3 and SS31 (WAL, foreign keys, busy timeout)."""
    from sqlalchemy import create_engine

    engine = create_engine(settings.database_url, future=True)

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection: Any, connection_record: Any) -> None:
        if not isinstance(dbapi_connection, SQLite3Connection):
            return
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.close()

    return engine


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


@contextmanager
def session_scope(session_factory: sessionmaker[Session]) -> Generator[Session]:
    """One short-lived transaction per operation (10-coding-standards.md SS11.3/SS11.4):
    commit on success, roll back and re-raise on any exception, always close."""
    session = session_factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
