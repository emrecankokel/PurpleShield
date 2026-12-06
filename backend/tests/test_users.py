from collections.abc import Callable
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from conftest import API, PASSWORD, sign_in
from purpleshield.core.rbac import Role

pytestmark = pytest.mark.integration

NEW_USER = {
    "username": "new.analyst",
    "email": "new.analyst@example.com",
    "password": PASSWORD,
    "roles": ["blue_analyst"],
}


@pytest.fixture
def admin(login_as: Callable[..., TestClient]) -> TestClient:
    return login_as("root", Role.ADMIN)


def _me(client: TestClient) -> dict[str, Any]:
    body: dict[str, Any] = client.get(f"{API}/auth/me").json()
    return body


def test_admin_creates_a_user_who_can_sign_in(admin: TestClient, db_app: FastAPI) -> None:
    response = admin.post(f"{API}/users", json=NEW_USER)

    assert response.status_code == 201
    assert response.json()["roles"] == ["blue_analyst"]
    assert "password" not in response.text
    assert _me(sign_in(db_app, "new.analyst"))["roles"] == ["blue_analyst"]


def test_duplicate_users_conflict(admin: TestClient) -> None:
    admin.post(f"{API}/users", json=NEW_USER)

    response = admin.post(f"{API}/users", json={**NEW_USER, "username": "other"})

    assert response.status_code == 409
    assert response.json()["error_code"] == "USER_EXISTS"


def test_short_passwords_are_rejected(admin: TestClient) -> None:
    response = admin.post(f"{API}/users", json={**NEW_USER, "password": "tiny-pw"})

    assert response.status_code == 422
    assert "tiny-pw" not in response.text


def test_only_admins_manage_users(login_as: Callable[..., TestClient]) -> None:
    purple = login_as("purple1", Role.PURPLE_ANALYST)

    assert purple.get(f"{API}/users").status_code == 403
    assert purple.post(f"{API}/users", json=NEW_USER).status_code == 403


def test_role_changes_apply_to_existing_sessions(admin: TestClient, db_app: FastAPI) -> None:
    user_id = admin.post(f"{API}/users", json=NEW_USER).json()["id"]
    analyst = sign_in(db_app, "new.analyst")

    response = admin.put(f"{API}/users/{user_id}/roles", json={"roles": ["viewer"]})

    assert response.status_code == 200
    assert _me(analyst)["permissions"] == ["reports:read"]


def test_admins_cannot_lock_themselves_out(admin: TestClient) -> None:
    my_id = _me(admin)["id"]

    demote = admin.put(f"{API}/users/{my_id}/roles", json={"roles": ["viewer"]})
    deactivate = admin.patch(f"{API}/users/{my_id}", json={"is_active": False})

    assert demote.json()["error_code"] == "CANNOT_REMOVE_OWN_ADMIN"
    assert deactivate.json()["error_code"] == "CANNOT_DEACTIVATE_SELF"


def test_deactivation_ends_the_users_sessions(admin: TestClient, db_app: FastAPI) -> None:
    user_id = admin.post(f"{API}/users", json=NEW_USER).json()["id"]
    analyst = sign_in(db_app, "new.analyst")

    admin.patch(f"{API}/users/{user_id}", json={"is_active": False})

    assert analyst.get(f"{API}/auth/me").status_code == 401
