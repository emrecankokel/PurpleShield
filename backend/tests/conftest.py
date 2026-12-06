from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from purpleshield.core.config import get_settings
from purpleshield.core.db import get_engine
from purpleshield.main import create_app


@pytest.fixture(autouse=True)
def _fresh_settings() -> Iterator[None]:
    """Settings and engine are cached per process; reset them around every test."""
    get_settings.cache_clear()
    get_engine.cache_clear()
    yield
    get_settings.cache_clear()
    get_engine.cache_clear()


@pytest.fixture
def app() -> FastAPI:
    return create_app()


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    with TestClient(app) as c:
        yield c
