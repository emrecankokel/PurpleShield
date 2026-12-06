import uuid
from dataclasses import dataclass

from purpleshield.core.rbac import Permission, Role


@dataclass(frozen=True)
class Principal:
    """The authenticated user behind the current request."""

    user_id: uuid.UUID
    username: str
    session_id: uuid.UUID
    roles: frozenset[Role]
    permissions: frozenset[Permission]

    def can(self, permission: Permission) -> bool:
        return permission in self.permissions
