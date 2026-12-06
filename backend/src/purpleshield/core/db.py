"""Database engine and request-scoped sessions.

Services commit explicitly at the end of each use case; the session dependency
only guarantees rollback and close (docs/adr/0009-sync-sqlalchemy.md).
"""

from collections.abc import Iterator
from functools import lru_cache

from sqlalchemy import Engine, create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session, sessionmaker

from purpleshield.core.config import get_settings
from purpleshield.core.errors import ServiceUnavailable


@lru_cache
def get_engine() -> Engine | None:
    """Return the shared engine, or ``None`` when no database is configured."""
    url = get_settings().database_url
    if url is None:
        return None
    return create_engine(url.get_secret_value(), pool_pre_ping=True)


@lru_cache
def get_session_factory() -> sessionmaker[Session]:
    engine = get_engine()
    if engine is None:
        raise ServiceUnavailable("Database is not configured")
    return sessionmaker(bind=engine, expire_on_commit=False)


def get_session() -> Iterator[Session]:
    """FastAPI dependency: one session per request, rolled back on error."""
    with get_session_factory()() as session:
        try:
            yield session
        except Exception:
            session.rollback()
            raise


def libpq_dsn(engine: Engine) -> str:
    """The engine URL in plain libpq form, for raw psycopg connections (LISTEN)."""
    return make_url(engine.url).set(drivername="postgresql").render_as_string(hide_password=False)


def ping(engine: Engine) -> bool:
    """Return True if the database answers a trivial query."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        return False
    return True
