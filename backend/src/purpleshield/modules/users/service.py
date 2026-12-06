import uuid
from collections.abc import Iterable

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from purpleshield.core import audit
from purpleshield.core.audit import AuditEvent, AuditResult
from purpleshield.core.errors import Conflict, NotFound
from purpleshield.core.rbac import Role
from purpleshield.core.security import hash_password
from purpleshield.modules.auth.models import User, UserRole
from purpleshield.modules.auth.principal import Principal
from purpleshield.modules.auth.service import normalize_username


def create_user(
    session: Session,
    *,
    username: str,
    email: str,
    password: str,
    roles: Iterable[Role],
    actor: Principal | None,
) -> User:
    """Create a user. ``actor`` is None when called from the CLI bootstrap."""
    username = normalize_username(username)
    email = email.strip().lower()
    duplicate = session.scalar(
        select(User.id).where(or_(User.username == username, User.email == email))
    )
    if duplicate is not None:
        raise Conflict(
            "A user with this username or email already exists.", error_code="USER_EXISTS"
        )

    user = User(username=username, email=email, password_hash=hash_password(password))
    user.role_grants = [
        UserRole(role=role, granted_by=actor.user_id if actor else None) for role in set(roles)
    ]
    session.add(user)
    session.flush()
    audit.record(
        session,
        AuditEvent(
            action="user.create",
            result=AuditResult.SUCCESS,
            actor_id=actor.user_id if actor else None,
            actor_label=actor.username if actor else "cli",
            resource_type="user",
            resource_id=str(user.id),
            details={"username": username, "roles": sorted(r.value for r in set(roles))},
        ),
    )
    session.commit()
    return user


def get_user(session: Session, user_id: uuid.UUID) -> User:
    user = session.get(User, user_id)
    if user is None:
        raise NotFound("User not found.")
    return user


def set_roles(
    session: Session, user_id: uuid.UUID, roles: Iterable[Role], actor: Principal
) -> User:
    user = get_user(session, user_id)
    new_roles = set(roles)
    if user.id == actor.user_id and Role.ADMIN not in new_roles:
        raise Conflict(
            "You cannot remove your own admin role.", error_code="CANNOT_REMOVE_OWN_ADMIN"
        )
    before = sorted(r.value for r in user.roles)
    kept = [grant for grant in user.role_grants if grant.role in new_roles]
    added = [
        UserRole(role=role, granted_by=actor.user_id)
        for role in new_roles - {grant.role for grant in kept}
    ]
    user.role_grants = kept + added
    audit.record(
        session,
        AuditEvent(
            action="user.roles",
            result=AuditResult.SUCCESS,
            actor_id=actor.user_id,
            actor_label=actor.username,
            resource_type="user",
            resource_id=str(user.id),
            details={"before": before, "after": sorted(r.value for r in new_roles)},
        ),
    )
    session.commit()
    return user


def set_active(session: Session, user_id: uuid.UUID, is_active: bool, actor: Principal) -> User:
    user = get_user(session, user_id)
    if user.id == actor.user_id and not is_active:
        raise Conflict("You cannot deactivate yourself.", error_code="CANNOT_DEACTIVATE_SELF")
    user.is_active = is_active
    audit.record(
        session,
        AuditEvent(
            action="user.activate" if is_active else "user.deactivate",
            result=AuditResult.SUCCESS,
            actor_id=actor.user_id,
            actor_label=actor.username,
            resource_type="user",
            resource_id=str(user.id),
        ),
    )
    session.commit()
    return user
