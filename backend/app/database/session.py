"""Synchronous SQLAlchemy engine and session factory for SQLite."""

from collections.abc import Iterator

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings
from app.database.base import Base

_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def get_engine() -> Engine:
    global _engine
    if _engine is None:
        settings = get_settings()
        settings.ensure_directories()
        _engine = create_engine(
            settings.sync_database_url,
            connect_args={"check_same_thread": False},
            echo=False,
            future=True,
        )

        @event.listens_for(_engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, connection_record) -> None:
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.execute("PRAGMA journal_mode=WAL")
            cursor.close()

    return _engine


def get_session_factory() -> sessionmaker[Session]:
    global _session_factory
    if _session_factory is None:
        _session_factory = sessionmaker(
            bind=get_engine(),
            class_=Session,
            expire_on_commit=False,
        )
    return _session_factory


def init_db() -> None:
    """Create database tables if they do not yet exist."""
    import app.models.orm  # noqa: F401

    engine = get_engine()
    Base.metadata.create_all(bind=engine)


def dispose_db() -> None:
    """Dispose the database engine cleanly."""
    global _engine, _session_factory
    if _engine is not None:
        _engine.dispose()
        _engine = None
        _session_factory = None


def get_db_session() -> Iterator[Session]:
    """FastAPI dependency yielding a SQLAlchemy Session (runs in threadpool for sync routes)."""
    factory = get_session_factory()
    with factory() as session:
        yield session
