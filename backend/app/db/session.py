"""
SQLAlchemy engine and session helpers for read/write and read-only database access.

Role in the system : Provides DB sessions for services, scripts, and the read-only SQL MCP tool.
Read this after    : backend/app/config.py
Key functions      : get_engine, get_readonly_engine, get_session, session_scope
Design notes       : Separates the read/write engine from the `readonly_agent` engine so the
                     SQL MCP server physically cannot connect with write privileges.
"""

from collections.abc import Generator
from contextlib import contextmanager

from sqlalchemy import Engine, create_engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings


def get_engine(database_url: str | None = None) -> Engine:
    """Create a SQLAlchemy Engine for read/write application access."""
    url = database_url or get_settings().database_url
    return create_engine(url, pool_pre_ping=True, future=True)


def get_readonly_engine(readonly_url: str | None = None) -> Engine:
    """Create a SQLAlchemy Engine using the restricted readonly_agent role."""
    url = readonly_url or get_settings().readonly_database_url
    return create_engine(url, pool_pre_ping=True, future=True)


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
