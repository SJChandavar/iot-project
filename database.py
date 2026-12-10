"""SQLite + SQLAlchemy database setup and session management."""

from contextlib import contextmanager
from sqlalchemy import create_engine, event
from sqlalchemy.orm import declarative_base, scoped_session, sessionmaker

Base = declarative_base()

_engine = None
_session_factory = None
db_session = None


def init_engine(database_uri: str):
    """Initialize SQLAlchemy engine and scoped session for the given URI."""
    global _engine, _session_factory, db_session

    connect_args = {}
    if database_uri.startswith("sqlite"):
        connect_args = {"check_same_thread": False, "timeout": 30}

    _engine = create_engine(
        database_uri,
        connect_args=connect_args,
        future=True,
        pool_pre_ping=True,
    )

    if database_uri.startswith("sqlite"):
        @event.listens_for(_engine, "connect")
        def _set_sqlite_pragma(dbapi_connection, _connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA journal_mode=WAL;")
            cursor.execute("PRAGMA synchronous=NORMAL;")
            cursor.execute("PRAGMA foreign_keys=ON;")
            cursor.execute("PRAGMA busy_timeout=5000;")
            cursor.close()

    _session_factory = sessionmaker(
        bind=_engine, autoflush=False, autocommit=False, expire_on_commit=False
    )
    db_session = scoped_session(_session_factory)
    return _engine


def get_engine():
    """Return active SQLAlchemy engine."""
    return _engine


def get_session():
    """Return thread-local scoped session."""
    if db_session is None:
        raise RuntimeError("Database is not initialized. Call init_engine() first.")
    return db_session


@contextmanager
def session_scope():
    """Provide a transactional scope around a series of operations."""
    session = get_session()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise


def create_tables():
    """Create all ORM tables if they do not already exist."""
    import models  # noqa: F401 - ensures models are registered on Base.metadata

    Base.metadata.create_all(bind=_engine)


def dispose_engine():
    """Cleanly remove session and dispose engine (useful for tests)."""
    global _engine, _session_factory, db_session
    if db_session is not None:
        db_session.remove()
    if _engine is not None:
        _engine.dispose()
    _engine = None
    _session_factory = None
    db_session = None
