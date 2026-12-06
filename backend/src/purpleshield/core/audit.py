"""Audit trail: who did what, to which resource, with what result.

``core.audit_logs`` is append-only; a database trigger rejects UPDATE, DELETE
and TRUNCATE (docs/adr/0007-append-only-evidence.md). Successful actions are
recorded in the same transaction as the change itself; denied requests are
recorded by the error handlers in a transaction of their own.
"""

import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import ForeignKey, Index, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, Session, mapped_column

from purpleshield.core.models import Base, created_at_column, text_enum, uuid_pk
from purpleshield.core.request_context import current_client_ip, current_request_id


class AuditResult(StrEnum):
    SUCCESS = "success"
    DENIED = "denied"
    FAILURE = "failure"


@dataclass(frozen=True)
class AuditEvent:
    action: str
    result: AuditResult
    actor_id: uuid.UUID | None = None
    actor_label: str | None = None
    resource_type: str | None = None
    resource_id: str | None = None
    details: Mapping[str, Any] = field(default_factory=dict)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (
        Index(None, "occurred_at"),
        Index(None, "actor_id", "occurred_at"),
        {"schema": "core"},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    occurred_at: Mapped[datetime] = created_at_column()
    # No ON DELETE action on purpose: users with history are deactivated, not deleted.
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("core.users.id"))
    actor_label: Mapped[str | None] = mapped_column(String(128))
    action: Mapped[str] = mapped_column(String(64))
    result: Mapped[AuditResult] = mapped_column(text_enum(AuditResult, "audit_result"))
    resource_type: Mapped[str | None] = mapped_column(String(64))
    resource_id: Mapped[str | None] = mapped_column(String(128))
    ip: Mapped[str | None] = mapped_column(String(64))
    request_id: Mapped[str | None] = mapped_column(String(64))
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)


def record(session: Session, event: AuditEvent) -> AuditLog:
    """Add an audit row to the session; the caller's commit persists it."""
    entry = AuditLog(
        actor_id=event.actor_id,
        actor_label=event.actor_label,
        action=event.action,
        result=event.result,
        resource_type=event.resource_type,
        resource_id=event.resource_id,
        ip=current_client_ip(),
        request_id=current_request_id(),
        details=dict(event.details),
    )
    session.add(entry)
    return entry
