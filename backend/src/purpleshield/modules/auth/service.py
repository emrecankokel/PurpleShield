"""Login, logout and session resolution (docs/adr/0008-server-side-sessions.md)."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from purpleshield.core import audit
from purpleshield.core.audit import AuditEvent, AuditResult
from purpleshield.core.clock import Clock
from purpleshield.core.config import Settings
from purpleshield.core.errors import (
    InvalidCredentials,
    NotAuthenticated,
    PermissionDenied,
    RateLimited,
)
from purpleshield.core.rbac import permissions_for
from purpleshield.core.security import (
    burn_password_check,
    hash_password,
    hash_token,
    needs_rehash,
    new_token,
    token_matches,
    verify_password,
)
from purpleshield.modules.auth.models import LoginAttempt, User, UserSession
from purpleshield.modules.auth.principal import Principal

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})
LAST_SEEN_RESOLUTION = timedelta(seconds=60)
RATE_WINDOW = timedelta(minutes=1)


@dataclass(frozen=True)
class IssuedSession:
    user: User
    session_token: str
    csrf_token: str
    expires_at: datetime


def normalize_username(username: str) -> str:
    return username.strip().lower()


def _record_attempt(
    session: Session, username: str, ip: str | None, succeeded: bool, now: datetime
) -> None:
    session.add(LoginAttempt(username=username, ip=ip, succeeded=succeeded, attempted_at=now))


def _check_rate_limits(
    session: Session, username: str, ip: str | None, now: datetime, settings: Settings
) -> None:
    since = now - RATE_WINDOW
    user_failures = session.scalar(
        select(func.count())
        .select_from(LoginAttempt)
        .where(
            LoginAttempt.username == username,
            LoginAttempt.succeeded.is_(False),
            LoginAttempt.attempted_at >= since,
        )
    )
    ip_attempts = 0
    if ip is not None:
        ip_attempts = (
            session.scalar(
                select(func.count())
                .select_from(LoginAttempt)
                .where(LoginAttempt.ip == ip, LoginAttempt.attempted_at >= since)
            )
            or 0
        )
    limited_by = None
    if (user_failures or 0) >= settings.login_max_failures_per_user_per_minute:
        limited_by = "username"
    elif ip_attempts >= settings.login_max_attempts_per_ip_per_minute:
        limited_by = "ip"
    if limited_by:
        raise RateLimited(
            "Too many login attempts. Wait a minute and try again.",
            headers={"Retry-After": str(int(RATE_WINDOW.total_seconds()))},
            audit=AuditEvent(
                action="auth.login",
                result=AuditResult.DENIED,
                actor_label=username,
                details={"reason": "rate_limited", "limited_by": limited_by},
            ),
        )


def login(
    session: Session,
    *,
    username: str,
    password: str,
    ip: str | None,
    user_agent: str | None,
    clock: Clock,
    settings: Settings,
) -> IssuedSession:
    username = normalize_username(username)
    now = clock.now()
    _check_rate_limits(session, username, ip, now, settings)

    user = session.scalar(select(User).where(User.username == username))

    def reject(reason: str, actor: User | None) -> InvalidCredentials:
        _record_attempt(session, username, ip, succeeded=False, now=now)
        audit.record(
            session,
            AuditEvent(
                action="auth.login",
                result=AuditResult.FAILURE,
                actor_id=actor.id if actor else None,
                actor_label=username,
                details={"reason": reason},
            ),
        )
        # Commit before raising: failed attempts must survive the request's rollback.
        session.commit()
        return InvalidCredentials()

    if user is None:
        burn_password_check(password)
        raise reject("unknown_user", None)
    if not user.is_active:
        burn_password_check(password)
        raise reject("inactive_user", user)
    if user.locked_until is not None and user.locked_until > now:
        burn_password_check(password)
        raise reject("locked", user)
    if not verify_password(user.password_hash, password):
        user.failed_login_count += 1
        if user.failed_login_count >= settings.login_lockout_threshold:
            user.failed_login_count = 0
            user.locked_until = now + timedelta(minutes=settings.login_lockout_minutes)
            audit.record(
                session,
                AuditEvent(
                    action="auth.lockout",
                    result=AuditResult.DENIED,
                    actor_id=user.id,
                    actor_label=username,
                    details={"locked_until": user.locked_until.isoformat()},
                ),
            )
        raise reject("bad_password", user)

    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = now
    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(password)

    session_token, csrf_token = new_token(), new_token()
    expires_at = now + timedelta(hours=settings.session_absolute_hours)
    session.add(
        UserSession(
            user_id=user.id,
            token_hash=hash_token(session_token),
            csrf_hash=hash_token(csrf_token),
            created_at=now,
            last_seen_at=now,
            expires_at=expires_at,
            ip=ip,
            user_agent=(user_agent or "")[:256] or None,
        )
    )
    _record_attempt(session, username, ip, succeeded=True, now=now)
    audit.record(
        session,
        AuditEvent(
            action="auth.login",
            result=AuditResult.SUCCESS,
            actor_id=user.id,
            actor_label=username,
        ),
    )
    session.commit()
    return IssuedSession(user, session_token, csrf_token, expires_at)


def _rejected_session(reason: str, record: UserSession | None) -> NotAuthenticated:
    return NotAuthenticated(
        "Your session has expired. Sign in again.",
        error_code="SESSION_EXPIRED",
        audit=AuditEvent(
            action="auth.session",
            result=AuditResult.DENIED,
            actor_id=record.user_id if record else None,
            actor_label=record.user.username if record else None,
            details={"reason": reason},
        ),
    )


def resolve_principal(
    session: Session,
    *,
    session_token: str | None,
    csrf_token: str | None,
    method: str,
    clock: Clock,
    settings: Settings,
) -> Principal:
    if not session_token:
        # No cookie at all is the normal logged-out state; not worth an audit row.
        raise NotAuthenticated()

    now = clock.now()
    record = session.scalar(
        select(UserSession).where(UserSession.token_hash == hash_token(session_token))
    )
    if record is None:
        raise _rejected_session("unknown_token", None)
    if record.revoked_at is not None:
        raise _rejected_session("revoked", record)
    if record.expires_at <= now:
        raise _rejected_session("absolute_timeout", record)
    if record.last_seen_at + timedelta(minutes=settings.session_idle_minutes) <= now:
        raise _rejected_session("idle_timeout", record)
    if not record.user.is_active:
        raise _rejected_session("inactive_user", record)

    if method.upper() not in SAFE_METHODS and (
        not csrf_token or not token_matches(csrf_token, record.csrf_hash)
    ):
        raise PermissionDenied(
            "The CSRF token is missing or invalid.",
            error_code="CSRF_FAILED",
            audit=AuditEvent(
                action="auth.csrf",
                result=AuditResult.DENIED,
                actor_id=record.user_id,
                actor_label=record.user.username,
            ),
        )

    if now - record.last_seen_at >= LAST_SEEN_RESOLUTION:
        record.last_seen_at = now
        session.commit()

    roles = frozenset(record.user.roles)
    return Principal(
        user_id=record.user_id,
        username=record.user.username,
        session_id=record.id,
        roles=roles,
        permissions=permissions_for(roles),
    )


def logout(session: Session, principal: Principal, clock: Clock) -> None:
    record = session.get(UserSession, principal.session_id)
    if record is not None and record.revoked_at is None:
        record.revoked_at = clock.now()
    audit.record(
        session,
        AuditEvent(
            action="auth.logout",
            result=AuditResult.SUCCESS,
            actor_id=principal.user_id,
            actor_label=principal.username,
        ),
    )
    session.commit()
