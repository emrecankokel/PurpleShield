"""Imports every ORM model so ``Base.metadata`` is complete (Alembic, tests).

A model module missing here is invisible to ``alembic check``, so add new ones.
"""

from purpleshield.core.audit import AuditLog
from purpleshield.core.models import Base
from purpleshield.modules.assets.models import Asset
from purpleshield.modules.auth.models import LoginAttempt, RoleRecord, User, UserRole, UserSession
from purpleshield.modules.jobs.models import Job, WorkerHeartbeat

__all__ = [
    "Asset",
    "AuditLog",
    "Base",
    "Job",
    "LoginAttempt",
    "RoleRecord",
    "User",
    "UserRole",
    "UserSession",
    "WorkerHeartbeat",
]
