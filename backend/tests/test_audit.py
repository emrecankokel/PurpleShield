from collections.abc import Callable

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from conftest import API
from purpleshield.core import audit
from purpleshield.core.audit import AuditEvent, AuditResult
from purpleshield.core.rbac import Role

pytestmark = pytest.mark.integration


def _write(db: Session, n: int) -> None:
    for i in range(n):
        audit.record(db, AuditEvent(action=f"test.event{i}", result=AuditResult.SUCCESS))
        db.commit()


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE core.audit_logs SET action = 'tampered'",
        "DELETE FROM core.audit_logs",
        "TRUNCATE core.audit_logs",
    ],
)
def test_audit_log_is_append_only(db: Session, migrated_engine: Engine, statement: str) -> None:
    _write(db, 1)

    with pytest.raises(DBAPIError, match="append-only"), migrated_engine.begin() as conn:
        conn.execute(text(statement))


def test_admin_pages_through_the_audit_log(
    login_as: Callable[..., TestClient], db: Session
) -> None:
    admin = login_as("auditor", Role.ADMIN)
    _write(db, 4)

    seen: list[str] = []
    cursor = None
    while True:
        params: dict[str, str | int] = {"limit": 2}
        if cursor:
            params["cursor"] = cursor
        page = admin.get(f"{API}/audit-logs", params=params).json()
        seen += [item["action"] for item in page["items"]]
        cursor = page["next_cursor"]
        if cursor is None:
            break

    # Newest first, each row exactly once across pages.
    assert seen == [
        "test.event3",
        "test.event2",
        "test.event1",
        "test.event0",
        "auth.login",
        "user.create",
    ]


def test_audit_log_filters(login_as: Callable[..., TestClient], db: Session) -> None:
    admin = login_as("auditor", Role.ADMIN)
    _write(db, 2)

    page = admin.get(f"{API}/audit-logs", params={"action": "test.event1"}).json()

    assert [item["action"] for item in page["items"]] == ["test.event1"]


def test_bad_cursor_is_a_validation_error(login_as: Callable[..., TestClient]) -> None:
    admin = login_as("auditor", Role.ADMIN)

    response = admin.get(f"{API}/audit-logs", params={"cursor": "not-a-cursor"})

    assert response.status_code == 422
    assert response.json()["error_code"] == "INVALID_CURSOR"


def test_only_admins_read_the_audit_log(login_as: Callable[..., TestClient]) -> None:
    blue = login_as("blue1", Role.BLUE_ANALYST)

    assert blue.get(f"{API}/audit-logs").status_code == 403
