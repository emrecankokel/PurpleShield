"""Shared fixtures.

Tests marked ``integration`` need PostgreSQL: set ``PS_TEST_DATABASE_URL`` (the
compose.test.yaml runner and CI do). The schema is rebuilt once per run with the
real migrations, and every table is emptied after each test.
"""

import os
from collections.abc import Callable, Iterator
from datetime import UTC, datetime

import pytest
from alembic import command
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, text
from sqlalchemy.orm import Session

from purpleshield.cli import alembic_config
from purpleshield.core.clock import FixedClock, get_clock
from purpleshield.core.config import get_settings
from purpleshield.core.db import get_engine, get_session_factory
from purpleshield.core.models import SCHEMAS
from purpleshield.core.rbac import Role
from purpleshield.main import create_app
from purpleshield.models import Base
from purpleshield.modules.auth.models import User
from purpleshield.modules.users.service import create_user

TEST_DATABASE_URL = os.environ.get("PS_TEST_DATABASE_URL")
PASSWORD = "correct-horse-battery"  # noqa: S105 - test-only credential
API = "/api/v1"

# Seed data written by the migration; everything else is emptied between tests.
_KEEP = {"core.roles"}


def _clear_caches() -> None:
    get_settings.cache_clear()
    get_session_factory.cache_clear()
    if get_engine.cache_info().currsize:
        engine = get_engine()
        if engine is not None:
            engine.dispose()
    get_engine.cache_clear()


@pytest.fixture(autouse=True)
def _fresh_settings() -> Iterator[None]:
    """Settings, engine and session factory are cached per process; reset them per test."""
    _clear_caches()
    yield
    _clear_caches()


@pytest.fixture
def app() -> FastAPI:
    return create_app()


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as c:
        yield c


# --- Database ------------------------------------------------------------------------


@pytest.fixture(scope="session")
def migrated_engine() -> Iterator[Engine]:
    if TEST_DATABASE_URL is None:
        pytest.skip("PS_TEST_DATABASE_URL is not set")
    engine = create_engine(TEST_DATABASE_URL)
    with engine.begin() as conn:
        for schema in SCHEMAS:
            conn.execute(text(f"DROP SCHEMA IF EXISTS {schema} CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS public.alembic_version"))
    upgrade(engine)
    yield engine
    engine.dispose()


def upgrade(engine: Engine, revision: str = "head") -> None:
    config = alembic_config()
    with engine.begin() as conn:
        config.attributes["connection"] = conn
        command.upgrade(config, revision)


def truncate_all(engine: Engine) -> None:
    tables = [t.fullname for t in Base.metadata.sorted_tables if t.fullname not in _KEEP]
    with engine.begin() as conn:
        # The append-only triggers would refuse; replica mode skips ordinary triggers.
        conn.execute(text("SET LOCAL session_replication_role = replica"))
        conn.execute(text(f"TRUNCATE {', '.join(tables)} CASCADE"))


@pytest.fixture
def db(migrated_engine: Engine, monkeypatch: pytest.MonkeyPatch) -> Iterator[Session]:
    """A session on the test database; the app under test uses the same database."""
    assert TEST_DATABASE_URL is not None
    monkeypatch.setenv("PS_DATABASE_URL", TEST_DATABASE_URL)
    monkeypatch.setenv("PS_ENV", "test")
    monkeypatch.setenv("PS_COOKIE_SECURE", "false")  # TestClient talks plain http
    _clear_caches()
    session = get_session_factory()()
    try:
        yield session
    finally:
        session.close()
        _clear_caches()
        truncate_all(migrated_engine)


@pytest.fixture
def clock() -> FixedClock:
    return FixedClock(datetime.now(UTC).replace(microsecond=0))


@pytest.fixture
def db_app(db: Session, clock: FixedClock) -> FastAPI:
    app = create_app()
    app.dependency_overrides[get_clock] = lambda: clock
    return app


@pytest.fixture
def anon(db_app: FastAPI) -> TestClient:
    return TestClient(db_app)


@pytest.fixture
def make_user(db: Session) -> Callable[..., User]:
    def _make(username: str, *roles: Role, password: str = PASSWORD) -> User:
        return create_user(
            db,
            username=username,
            email=f"{username}@example.com",
            password=password,
            roles=roles or (Role.VIEWER,),
            actor=None,
        )

    return _make


def sign_in(app: FastAPI, username: str, password: str = PASSWORD) -> TestClient:
    """A client holding a session for ``username``, sending the CSRF header."""
    c = TestClient(app)
    response = c.post(f"{API}/auth/login", json={"username": username, "password": password})
    assert response.status_code == 200, response.text
    c.headers["X-CSRF-Token"] = c.cookies["ps_csrf"]
    return c


@pytest.fixture
def login_as(db_app: FastAPI, make_user: Callable[..., User]) -> Callable[..., TestClient]:
    """Create a user with the given roles and return a signed-in client."""

    def _login(username: str, *roles: Role) -> TestClient:
        make_user(username, *roles)
        return sign_in(db_app, username)

    return _login
