import os

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine

from purpleshield.core.db import get_engine


def test_live_returns_ok(client: TestClient) -> None:
    response = client.get("/api/v1/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready_without_database_is_unavailable(app: FastAPI, client: TestClient) -> None:
    app.dependency_overrides[get_engine] = lambda: None

    response = client.get("/api/v1/health/ready")

    assert response.status_code == 503
    assert response.json() == {"status": "unavailable", "database": "not_configured"}


def test_ready_with_unreachable_database_is_unavailable(app: FastAPI, client: TestClient) -> None:
    # Port 1 on localhost refuses connections immediately.
    unreachable = create_engine(
        "postgresql+psycopg://user:pass@127.0.0.1:1/none",
        connect_args={"connect_timeout": 1},
    )
    app.dependency_overrides[get_engine] = lambda: unreachable

    response = client.get("/api/v1/health/ready")

    assert response.status_code == 503
    assert response.json() == {"status": "unavailable", "database": "unreachable"}


def test_openapi_schema_is_served(client: TestClient) -> None:
    response = client.get("/api/v1/openapi.json")

    assert response.status_code == 200
    assert response.json()["info"]["title"] == "PurpleShield API"


@pytest.mark.integration
@pytest.mark.skipif(
    "PS_TEST_DATABASE_URL" not in os.environ, reason="PS_TEST_DATABASE_URL is not set"
)
def test_ready_with_database_is_ok(app: FastAPI, client: TestClient) -> None:
    engine = create_engine(os.environ["PS_TEST_DATABASE_URL"])
    app.dependency_overrides[get_engine] = lambda: engine

    response = client.get("/api/v1/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok"}
