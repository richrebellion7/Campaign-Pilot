"""
SQLAlchemy engine and session helpers for read/write and read-only database access.

Role in the system : Provides DB sessions for services, scripts, and the read-only SQL MCP tool.
Read this after    : backend/app/config.py
Key functions      : get_engine, get_readonly_engine, get_session, session_scope
Design notes       : Separates the read/write engine from the read-only engine. Supports both
                     PostgreSQL (primary) and SQLite (local demo mode with WAL + query_only).
"""

from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings


def _build_engine(url: str, readonly: bool = False) -> Engine:
    """Create a SQLAlchemy Engine with appropriate dialect pooling and SQLite pragmas."""
    is_sqlite = url.startswith("sqlite")
    kwargs: dict[str, Any] = {"pool_pre_ping": True, "future": True}
    if is_sqlite:
        kwargs["connect_args"] = {"check_same_thread": False, "timeout": 15}
        if url.startswith("sqlite:///") and ":memory:" not in url:
            db_path = Path(url.removeprefix("sqlite:///"))
            db_path.parent.mkdir(parents=True, exist_ok=True)

    engine = create_engine(url, **kwargs)
    if is_sqlite:

        @event.listens_for(engine, "connect")
        def _set_sqlite_pragmas(dbapi_conn: Any, _record: Any) -> None:
            cursor = dbapi_conn.cursor()
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.execute("PRAGMA foreign_keys=ON")
            if readonly:
                cursor.execute("PRAGMA query_only=ON")
            cursor.close()

    return engine


def get_engine(database_url: str | None = None) -> Engine:
    """Create a SQLAlchemy Engine for read/write application access."""
    url = database_url or get_settings().database_url
    return _build_engine(url, readonly=False)


def get_readonly_engine(readonly_url: str | None = None) -> Engine:
    """Create a SQLAlchemy Engine using the restricted read-only role/mode."""
    url = readonly_url or get_settings().readonly_database_url
    return _build_engine(url, readonly=True)


def create_session_factory(engine: Engine) -> sessionmaker[Session]:
    """Build a configured sessionmaker bound to the supplied engine."""
    return sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)


def get_session() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a scoped database session."""
    engine = get_engine()
    factory = create_session_factory(engine)
    session = factory()
    try:
        yield session
    finally:
        session.close()


@contextmanager
def session_scope(database_url: str | None = None) -> Generator[Session, None, None]:
    """Transactional context manager for scripts, MCP servers, and background jobs."""
    engine = get_engine(database_url)
    factory = create_session_factory(engine)
    session = factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
