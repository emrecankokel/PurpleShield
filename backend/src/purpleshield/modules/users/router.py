import uuid
from typing import Annotated

from fastapi import APIRouter, status
from sqlalchemy import select

from purpleshield.core.rbac import Permission
from purpleshield.modules.auth.deps import DbSession, require
from purpleshield.modules.auth.models import User
from purpleshield.modules.auth.principal import Principal
from purpleshield.modules.users import service
from purpleshield.modules.users.schemas import RolesUpdate, UserCreate, UserOut, UserStatusUpdate

router = APIRouter(prefix="/users", tags=["users"])

Admin = Annotated[Principal, require(Permission.USERS_MANAGE)]


@router.get("")
def list_users(_principal: Admin, session: DbSession) -> list[UserOut]:
    users = session.scalars(select(User).order_by(User.username)).all()
    return [UserOut.model_validate(u) for u in users]


@router.post("", status_code=status.HTTP_201_CREATED)
def create_user(body: UserCreate, principal: Admin, session: DbSession) -> UserOut:
    user = service.create_user(
        session,
        username=body.username,
        email=str(body.email),
        password=body.password,
        roles=body.roles,
        actor=principal,
    )
    return UserOut.model_validate(user)


@router.put("/{user_id}/roles")
def set_roles(
    user_id: uuid.UUID, body: RolesUpdate, principal: Admin, session: DbSession
) -> UserOut:
    return UserOut.model_validate(service.set_roles(session, user_id, body.roles, principal))


@router.patch("/{user_id}")
def set_status(
    user_id: uuid.UUID, body: UserStatusUpdate, principal: Admin, session: DbSession
) -> UserOut:
    return UserOut.model_validate(service.set_active(session, user_id, body.is_active, principal))
