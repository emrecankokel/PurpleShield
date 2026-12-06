from collections.abc import Callable
from datetime import timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from conftest import API, PASSWORD, sign_in
from purpleshield.core.audit import AuditLog, AuditResult
from purpleshield.core.clock import FixedClock
from purpleshield.core.config import get_settings
from purpleshield.core.rbac import Role
from purpleshield.modules.auth.models import User, UserSession

pytestmark = pytest.mark.integration


def _audit(db: Session, action: str, result: AuditResult | None = None) -> list[AuditLog]:
    query = select(AuditLog).where(AuditLog.action == action)
    if result is not None:
        query = query.where(AuditLog.result == result)
    return list(db.scalars(query.order_by(AuditLog.occurred_at)))


def _login(client: TestClient, username: str, password: str) -> int:
    response = client.post(f"{API}/auth/login", json={"username": username, "password": password})
    return response.status_code


def test_login_sets_session_and_csrf_cookies(
    db_app: FastAPI, make_user: Callable[..., User], db: Session
) -> None:
    make_user("alice", Role.RED_ANALYST)
    client = TestClient(db_app)

    response = client.post(f"{API}/auth/login", json={"username": "Alice", "password": PASSWORD})

    assert response.status_code == 200
    assert response.json()["username"] == "alice"
    assert "scenarios:run" in response.json()["permissions"]
    cookies = response.headers.get_list("set-cookie")
    session_cookie = next(c for c in cookies if c.startswith("ps_session="))
    csrf_cookie = next(c for c in cookies if c.startswith("ps_csrf="))
    assert "HttpOnly" in session_cookie
    assert "samesite=strict" in session_cookie.lower()
    assert "HttpOnly" not in csrf_cookie  # the SPA reads it to send the header
    assert len(_audit(db, "auth.login", AuditResult.SUCCESS)) == 1


def test_me_requires_a_session(anon: TestClient) -> None:
    response = anon.get(f"{API}/auth/me")

    assert response.status_code == 401
    assert response.json()["error_code"] == "NOT_AUTHENTICATED"


def test_wrong_password_and_unknown_user_look_the_same(
    anon: TestClient, make_user: Callable[..., User], db: Session
) -> None:
    make_user("bob")

    wrong = anon.post(f"{API}/auth/login", json={"username": "bob", "password": "nope-nope"})
    unknown = anon.post(f"{API}/auth/login", json={"username": "ghost", "password": "nope"})

    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json()["message"] == unknown.json()["message"]
    reasons = [row.details["reason"] for row in _audit(db, "auth.login", AuditResult.FAILURE)]
    assert reasons == ["bad_password", "unknown_user"]


def test_account_locks_after_repeated_failures(
    db_app: FastAPI,
    make_user: Callable[..., User],
    db: Session,
    clock: FixedClock,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PS_LOGIN_LOCKOUT_THRESHOLD", "3")
    monkeypatch.setenv("PS_LOGIN_MAX_FAILURES_PER_USER_PER_MINUTE", "100")
    get_settings.cache_clear()
    user = make_user("carol")
    client = TestClient(db_app)

    for _ in range(3):
        assert _login(client, "carol", "wrong-password") == 401
    # Locked: even the right password is refused, with the same answer.
    assert _login(client, "carol", PASSWORD) == 401

    db.refresh(user)
    assert user.locked_until is not None
    assert len(_audit(db, "auth.lockout")) == 1

    clock.advance(timedelta(minutes=16))
    assert _login(client, "carol", PASSWORD) == 200


def test_repeated_failures_for_one_user_are_rate_limited(
    anon: TestClient, make_user: Callable[..., User], db: Session
) -> None:
    make_user("dave")

    codes = [_login(anon, "dave", "wrong-password") for _ in range(6)]

    assert codes == [401] * 5 + [429]
    denied = _audit(db, "auth.login", AuditResult.DENIED)
    assert [row.details["limited_by"] for row in denied] == ["username"]


def test_unsafe_requests_need_the_csrf_header(
    db_app: FastAPI, make_user: Callable[..., User], db: Session
) -> None:
    make_user("erin")
    client = sign_in(db_app, "erin")
    del client.headers["X-CSRF-Token"]

    response = client.post(f"{API}/auth/logout")

    assert response.status_code == 403
    assert response.json()["error_code"] == "CSRF_FAILED"
    assert len(_audit(db, "auth.csrf", AuditResult.DENIED)) == 1


def test_a_forged_csrf_header_is_refused(db_app: FastAPI, make_user: Callable[..., User]) -> None:
    make_user("frank")
    client = sign_in(db_app, "frank")
    client.headers["X-CSRF-Token"] = "forged"

    assert client.post(f"{API}/auth/logout").status_code == 403


def test_logout_revokes_the_session(
    db_app: FastAPI, make_user: Callable[..., User], db: Session
) -> None:
    make_user("gina")
    client = sign_in(db_app, "gina")
    stolen_cookie = client.cookies["ps_session"]

    assert client.post(f"{API}/auth/logout").status_code == 204

    replay = TestClient(db_app, cookies={"ps_session": stolen_cookie})
    response = replay.get(f"{API}/auth/me")
    assert response.status_code == 401
    assert response.json()["error_code"] == "SESSION_EXPIRED"
    assert db.scalar(select(func.count()).where(UserSession.revoked_at.is_not(None))) == 1


@pytest.mark.parametrize(
    ("idle", "expected"),
    [(timedelta(minutes=479), 200), (timedelta(minutes=481), 401)],
)
def test_idle_sessions_expire(
    db_app: FastAPI,
    make_user: Callable[..., User],
    clock: FixedClock,
    idle: timedelta,
    expected: int,
) -> None:
    make_user("hank")
    client = sign_in(db_app, "hank")

    clock.advance(idle)

    assert client.get(f"{API}/auth/me").status_code == expected


def test_sessions_expire_absolutely_even_when_active(
    db_app: FastAPI, make_user: Callable[..., User], clock: FixedClock, db: Session
) -> None:
    make_user("ivy")
    client = sign_in(db_app, "ivy")

    for _ in range(4):  # active every 5 hours, so the idle timeout never triggers
        clock.advance(timedelta(hours=5))
        assert client.get(f"{API}/auth/me").status_code == 200
    clock.advance(timedelta(hours=5))  # 25 hours after sign-in

    assert client.get(f"{API}/auth/me").status_code == 401
    reasons = [row.details["reason"] for row in _audit(db, "auth.session", AuditResult.DENIED)]
    assert reasons == ["absolute_timeout"]


def test_deactivated_users_lose_their_sessions(
    db_app: FastAPI, make_user: Callable[..., User], db: Session
) -> None:
    user = make_user("jack")
    client = sign_in(db_app, "jack")

    user.is_active = False
    db.commit()

    assert client.get(f"{API}/auth/me").status_code == 401
