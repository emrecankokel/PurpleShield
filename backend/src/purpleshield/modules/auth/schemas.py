import uuid

from pydantic import BaseModel, Field

from purpleshield.core.rbac import Permission, Role


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class MeResponse(BaseModel):
    id: uuid.UUID
    username: str
    email: str
    roles: list[Role]
    permissions: list[Permission]
