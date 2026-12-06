from fastapi import APIRouter, Request, Response, status
from sqlalchemy import select

from purpleshield.core.errors import NotAuthenticated
from purpleshield.core.rbac import permissions_for
from purpleshield.core.request_context import current_client_ip
from purpleshield.modules.auth import service
from purpleshield.modules.auth.deps import (
    CSRF_COOKIE,
    PUBLIC,
    SESSION_COOKIE,
    AppClock,
    AppSettings,
    CurrentPrincipal,
    DbSession,
)
from purpleshield.modules.auth.models import User
from purpleshield.modules.auth.schemas import LoginRequest, MeResponse

router = APIRouter(prefix="/auth", tags=["auth"])


def _me(user: User) -> MeResponse:
    roles = user.roles
    return MeResponse(
        id=user.id,
        username=user.username,
        email=user.email,
        roles=roles,
        permissions=sorted(permissions_for(roles)),
    )


@router.post("/login", dependencies=[PUBLIC])
def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    session: DbSession,
    clock: AppClock,
    settings: AppSettings,
) -> MeResponse:
    issued = service.login(
        session,
        username=body.username,
        password=body.password,
        ip=current_client_ip(),
        user_agent=request.headers.get("user-agent"),
        clock=clock,
        settings=settings,
    )
    max_age = settings.session_absolute_hours * 3600
    response.set_cookie(
        SESSION_COOKIE,
        issued.session_token,
        max_age=max_age,
        httponly=True,
        secure=settings.cookie_secure,
        samesite="strict",
    )
    # Readable by the SPA on purpose: it echoes the value in the X-CSRF-Token header.
    response.set_cookie(
        CSRF_COOKIE,
        issued.csrf_token,
        max_age=max_age,
        httponly=False,
        secure=settings.cookie_secure,
        samesite="strict",
    )
    return _me(issued.user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    principal: CurrentPrincipal,
    response: Response,
    session: DbSession,
    clock: AppClock,
    settings: AppSettings,
) -> None:
    service.logout(session, principal, clock)
    for name in (SESSION_COOKIE, CSRF_COOKIE):
        response.delete_cookie(name, secure=settings.cookie_secure, samesite="strict")


@router.get("/me")
def me(principal: CurrentPrincipal, session: DbSession) -> MeResponse:
    user = session.scalar(select(User).where(User.id == principal.user_id))
    if user is None:
        raise NotAuthenticated()
    return _me(user)
