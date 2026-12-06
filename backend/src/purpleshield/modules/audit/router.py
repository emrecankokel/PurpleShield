import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import and_, or_, select

from purpleshield.core.audit import AuditLog, AuditResult
from purpleshield.core.pagination import (
    DEFAULT_LIMIT,
    MAX_LIMIT,
    Page,
    decode_cursor,
    encode_cursor,
)
from purpleshield.core.rbac import Permission
from purpleshield.modules.auth.deps import DbSession, require
from purpleshield.modules.auth.principal import Principal

router = APIRouter(prefix="/audit-logs", tags=["audit"])


class AuditLogOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    occurred_at: datetime
    actor_id: uuid.UUID | None
    actor_label: str | None
    action: str
    result: AuditResult
    resource_type: str | None
    resource_id: str | None
    ip: str | None
    request_id: str | None
    details: dict[str, Any]


@router.get("")
def list_audit_logs(
    _principal: Annotated[Principal, require(Permission.AUDIT_READ)],
    session: DbSession,
    action: str | None = None,
    result: AuditResult | None = None,
    actor_id: uuid.UUID | None = None,
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT,
) -> Page[AuditLogOut]:
    query = select(AuditLog)
    if action:
        query = query.where(AuditLog.action == action)
    if result:
        query = query.where(AuditLog.result == result)
    if actor_id:
        query = query.where(AuditLog.actor_id == actor_id)
    if cursor:
        ts, last_id = decode_cursor(cursor)
        query = query.where(
            or_(AuditLog.occurred_at < ts, and_(AuditLog.occurred_at == ts, AuditLog.id < last_id))
        )
    rows = session.scalars(
        query.order_by(AuditLog.occurred_at.desc(), AuditLog.id.desc()).limit(limit + 1)
    ).all()
    items = rows[:limit]
    next_cursor = (
        encode_cursor(items[-1].occurred_at, items[-1].id) if len(rows) > limit and items else None
    )
    return Page[AuditLogOut](
        items=[AuditLogOut.model_validate(r) for r in items], next_cursor=next_cursor
    )
