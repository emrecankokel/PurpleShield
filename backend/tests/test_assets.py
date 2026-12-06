"""Assets, scope approval and acceptance test T01.

T01: an unauthorised role, or a target outside the approved scope, is refused
and the refusal is written to the audit log.
"""

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from conftest import API
from purpleshield.core.audit import AuditLog, AuditResult
from purpleshield.core.clock import FixedClock
from purpleshield.core.rbac import Role

pytestmark = pytest.mark.integration

WEB_ASSET = {
    "name": "Juice Shop",
    "lab_identifier": "lab-web-01",
    "kind": "web",
    "address": "http://juice-shop:3000",
}


def _create(client: TestClient, **overrides: Any) -> dict[str, Any]:
    response = client.post(f"{API}/assets", json={**WEB_ASSET, **overrides})
    assert response.status_code == 201, response.text
    body: dict[str, Any] = response.json()
    return body


def _approve(client: TestClient, asset_id: str, expires_at: datetime) -> Any:
    return client.post(
        f"{API}/assets/{asset_id}/scope-approval",
        json={"decision": "approve", "expires_at": expires_at.isoformat()},
    )


def _denials(db: Session, action: str) -> list[AuditLog]:
    return list(
        db.scalars(
            select(AuditLog).where(AuditLog.action == action, AuditLog.result == AuditResult.DENIED)
        )
    )


@pytest.fixture
def red(login_as: Callable[..., TestClient]) -> TestClient:
    return login_as("red1", Role.RED_ANALYST)


@pytest.fixture
def admin(login_as: Callable[..., TestClient]) -> TestClient:
    return login_as("admin1", Role.ADMIN)


def test_new_assets_start_pending(red: TestClient) -> None:
    asset = _create(red)

    assert asset["scope_status"] == "pending"
    assert asset["in_scope"] is False


def test_duplicate_assets_conflict(red: TestClient) -> None:
    _create(red)

    response = red.post(f"{API}/assets", json=WEB_ASSET)

    assert response.status_code == 409
    assert response.json()["error_code"] == "ASSET_EXISTS"


@pytest.mark.parametrize(
    "address",
    ["ftp://juice-shop", "http://user:pw@juice-shop", "http://bad_host!", "juice-shop"],
)
def test_web_assets_need_a_clean_http_url(red: TestClient, address: str) -> None:
    response = red.post(f"{API}/assets", json={**WEB_ASSET, "address": address})

    assert response.status_code == 422


def test_admin_approves_scope_with_an_expiry(
    red: TestClient, admin: TestClient, clock: FixedClock
) -> None:
    asset = _create(red)

    response = _approve(admin, asset["id"], clock.now() + timedelta(days=30))

    assert response.status_code == 200
    assert response.json()["scope_status"] == "approved"
    assert response.json()["in_scope"] is True


@pytest.mark.parametrize("days", [-1, 0, 91])
def test_scope_expiry_must_be_within_90_days(
    red: TestClient, admin: TestClient, clock: FixedClock, days: int
) -> None:
    asset = _create(red)

    response = _approve(admin, asset["id"], clock.now() + timedelta(days=days))

    assert response.status_code == 422
    assert response.json()["error_code"] == "INVALID_EXPIRY"


def test_approved_scope_lapses_at_expiry(
    red: TestClient, admin: TestClient, clock: FixedClock
) -> None:
    asset = _create(red)
    _approve(admin, asset["id"], clock.now() + timedelta(hours=1))

    clock.advance(timedelta(hours=1, seconds=1))  # well inside the session idle timeout
    response = red.get(f"{API}/assets/{asset['id']}")

    assert response.json()["scope_status"] == "expired"
    assert response.json()["in_scope"] is False


def test_assets_are_paginated(red: TestClient) -> None:
    for i in range(3):
        _create(red, name=f"Asset {i}", lab_identifier=f"lab-{i:02d}")

    first = red.get(f"{API}/assets", params={"limit": 2}).json()
    second = red.get(f"{API}/assets", params={"limit": 2, "cursor": first["next_cursor"]}).json()

    assert len(first["items"]) == 2
    assert len(second["items"]) == 1
    assert second["next_cursor"] is None
    ids = {a["id"] for a in first["items"]} | {a["id"] for a in second["items"]}
    assert len(ids) == 3


# --- T01 ------------------------------------------------------------------------------


def test_t01_unauthorised_role_is_refused_and_audited(
    login_as: Callable[..., TestClient], db: Session
) -> None:
    viewer = login_as("viewer1", Role.VIEWER)

    response = viewer.get(f"{API}/assets")

    assert response.status_code == 403
    assert response.json()["error_code"] == "PERMISSION_DENIED"
    [denial] = _denials(db, "authz.check")
    assert denial.actor_label == "viewer1"
    assert denial.details == {
        "permission": "assets:read",
        "method": "GET",
        "path": "/api/v1/assets",
    }
    assert denial.request_id == response.headers["X-Request-ID"]


def test_t01_red_analyst_cannot_approve_scope(red: TestClient, db: Session) -> None:
    asset = _create(red)

    response = red.post(
        f"{API}/assets/{asset['id']}/scope-approval",
        json={"decision": "approve", "expires_at": "2099-01-01T00:00:00Z"},
    )

    assert response.status_code == 403
    assert _denials(db, "authz.check")[0].details["permission"] == "assets:approve"


@pytest.mark.parametrize("state", ["pending", "expired", "revoked"])
def test_t01_out_of_scope_target_is_refused_and_audited(
    red: TestClient, admin: TestClient, clock: FixedClock, db: Session, state: str
) -> None:
    asset = _create(red)
    if state == "expired":
        _approve(admin, asset["id"], clock.now() + timedelta(hours=1))
        clock.advance(timedelta(hours=2))
    elif state == "revoked":
        _approve(admin, asset["id"], clock.now() + timedelta(days=1))
        admin.post(f"{API}/assets/{asset['id']}/scope-approval", json={"decision": "revoke"})

    response = red.post(f"{API}/jobs", json={"type": "noop", "asset_id": asset["id"]})

    assert response.status_code == 409
    assert response.json()["error_code"] == "ASSET_OUT_OF_SCOPE"
    [denial] = _denials(db, "job.submit.noop")
    assert denial.resource_id == asset["id"]
    assert denial.details["status"] == state


def test_t01_in_scope_target_is_accepted(
    red: TestClient, admin: TestClient, clock: FixedClock
) -> None:
    asset = _create(red)
    _approve(admin, asset["id"], clock.now() + timedelta(days=1))

    response = red.post(f"{API}/jobs", json={"type": "noop", "asset_id": asset["id"]})

    assert response.status_code == 202
    assert response.json()["status"] == "queued"
