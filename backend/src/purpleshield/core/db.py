"""Database engine. Sessions, models and migrations arrive in Phase 1."""

from functools import lru_cache

from sqlalchemy import Engine, create_engine, text

from purpleshield.core.config import get_settings


@lru_cache
def get_engine() -> Engine | None:
    """Return the shared engine, or ``None`` when no database is configured."""
    url = get_settings().database_url
    if url is None:
        return None
    return create_engine(url.get_secret_value(), pool_pre_ping=True)


def ping(engine: Engine) -> bool:
    """Return True if the database answers a trivial query."""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
    except Exception:
        return False
    return True
