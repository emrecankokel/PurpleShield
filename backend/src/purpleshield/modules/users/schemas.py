import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from purpleshield.core.rbac import Role
from purpleshield.core.security import PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH

USERNAME_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._-]{2,63}$"


class UserCreate(BaseModel):
    username: str = Field(pattern=USERNAME_PATTERN)
    email: EmailStr
    password: str = Field(min_length=PASSWORD_MIN_LENGTH, max_length=PASSWORD_MAX_LENGTH)
    roles: list[Role] = Field(min_length=1)


class RolesUpdate(BaseModel):
    roles: list[Role] = Field(min_length=1)


class UserStatusUpdate(BaseModel):
    is_active: bool


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    username: str
    email: str
    roles: list[Role]
    is_active: bool
    last_login_at: datetime | None
    created_at: datetime
