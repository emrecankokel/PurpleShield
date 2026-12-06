"""Access control for routes.

Every route must declare exactly how it may be reached, using one of:

- ``dependencies=[PUBLIC]``                          no authentication
- ``principal: CurrentPrincipal``                    any signed-in user
- ``principal: Annotated[Principal, require(P.X)]``  a specific permission

``tests/test_route_access.py`` walks every route and fails if one declares none
of these, so a forgotten check is a failing build, not a silent hole.
"""

from typing import Annotated, Any

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from purpleshield.core.audit import AuditEvent, AuditResult
from purpleshield.core.clock import Clock, get_clock
from purpleshield.core.config import Settings, get_settings
from purpleshield.core.db import get_session
from purpleshield.core.errors import PermissionDenied
from purpleshield.core.rbac import Permission
from purpleshield.modules.auth.principal import Principal
from purpleshield.modules.auth.service import resolve_principal

SESSION_COOKIE = "ps_session"
CSRF_COOKIE = "ps_csrf"
CSRF_HEADER = "X-CSRF-Token"

DbSession = Annotated[Session, Depends(get_session)]
AppClock = Annotated[Clock, Depends(get_clock)]
AppSettings = Annotated[Settings, Depends(get_settings)]


def get_principal(
    request: Request, session: DbSession, clock: AppClock, settings: AppSettings
) -> Principal:
    return resolve_principal(
        session,
        session_token=request.cookies.get(SESSION_COOKIE),
        csrf_token=request.headers.get(CSRF_HEADER),
        method=request.method,
        clock=clock,
        settings=settings,
    )


class PublicAccess:
    """Marker: the route is intentionally reachable without signing in."""

    def __call__(self) -> None:
        return None


class AuthenticatedAccess:
    """Any signed-in user."""

    def __call__(self, principal: Annotated[Principal, Depends(get_principal)]) -> Principal:
        return principal


class RequirePermission:
    """A signed-in user holding ``permission``; otherwise 403 and an audit row."""

    def __init__(self, permission: Permission) -> None:
        self.permission = permission

    def __call__(
        self, request: Request, principal: Annotated[Principal, Depends(get_principal)]
    ) -> Principal:
        if not principal.can(self.permission):
            raise PermissionDenied(
                audit=AuditEvent(
                    action="authz.check",
                    result=AuditResult.DENIED,
                    actor_id=principal.user_id,
                    actor_label=principal.username,
                    details={
                        "permission": self.permission.value,
                        "method": request.method,
                        "path": request.url.path,
                    },
                )
            )
        return principal


def require(permission: Permission) -> Any:
    return Depends(RequirePermission(permission))


PUBLIC = Depends(PublicAccess())
CurrentPrincipal = Annotated[Principal, Depends(AuthenticatedAccess())]
