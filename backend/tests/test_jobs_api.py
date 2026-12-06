from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient

from conftest import API
from purpleshield.core.rbac import Role

pytestmark = pytest.mark.integration


@pytest.fixture
def red(login_as: Callable[..., TestClient]) -> TestClient:
    return login_as("red1", Role.RED_ANALYST)


def test_submitted_job_can_be_read_back(red: TestClient) -> None:
    job = red.post(f"{API}/jobs", json={"type": "noop", "payload": {"n": 1}}).json()

    response = red.get(f"{API}/jobs/{job['id']}")

    assert response.status_code == 200
    assert response.json()["status"] == "queued"
    assert response.json()["attempts"] == 0


def test_resubmitting_with_the_same_key_returns_the_same_job(red: TestClient) -> None:
    body = {"type": "noop", "idempotency_key": "retry-after-timeout"}

    first = red.post(f"{API}/jobs", json=body).json()
    second = red.post(f"{API}/jobs", json=body).json()

    assert first["id"] == second["id"]


def test_idempotency_keys_are_per_user(
    red: TestClient, login_as: Callable[..., TestClient]
) -> None:
    other = login_as("red2", Role.RED_ANALYST)
    body = {"type": "noop", "idempotency_key": "same-key-123"}

    assert (
        red.post(f"{API}/jobs", json=body).json()["id"]
        != (other.post(f"{API}/jobs", json=body).json()["id"])
    )


def test_only_known_job_types_can_be_submitted(red: TestClient) -> None:
    response = red.post(f"{API}/jobs", json={"type": "shell"})

    assert response.status_code == 422


def test_missing_job_is_404(red: TestClient) -> None:
    response = red.get(f"{API}/jobs/00000000-0000-0000-0000-000000000000")

    assert response.status_code == 404
    assert response.json()["error_code"] == "NOT_FOUND"


def test_viewers_cannot_submit_or_read_jobs(
    red: TestClient, login_as: Callable[..., TestClient]
) -> None:
    job = red.post(f"{API}/jobs", json={"type": "noop"}).json()
    viewer = login_as("viewer1", Role.VIEWER)

    assert viewer.post(f"{API}/jobs", json={"type": "noop"}).status_code == 403
    assert viewer.get(f"{API}/jobs/{job['id']}").status_code == 403
