import uuid
from datetime import datetime, timedelta

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from purpleshield.core import audit
from purpleshield.core.audit import AuditEvent, AuditResult
from purpleshield.core.clock import Clock
from purpleshield.core.config import Settings
from purpleshield.core.errors import Conflict, NotFound, ValidationFailed
from purpleshield.core.pagination import decode_cursor, encode_cursor
from purpleshield.modules.assets.models import Asset, ScopeStatus
from purpleshield.modules.assets.schemas import AssetCreate, ScopeDecision
from purpleshield.modules.auth.principal import Principal


class AssetOutOfScope(Conflict):
    error_code = "ASSET_OUT_OF_SCOPE"
    default_message = "The asset is not approved for testing, or its approval has expired."


def get_asset(session: Session, asset_id: uuid.UUID) -> Asset:
    asset = session.get(Asset, asset_id)
    if asset is None:
        raise NotFound("Asset not found.")
    return asset


def list_assets(
    session: Session, *, limit: int, cursor: str | None
) -> tuple[list[Asset], str | None]:
    query = select(Asset)
    if cursor:
        ts, last_id = decode_cursor(cursor)
        query = query.where(
            or_(Asset.created_at < ts, and_(Asset.created_at == ts, Asset.id < last_id))
        )
    rows = list(
        session.scalars(
            query.order_by(Asset.created_at.desc(), Asset.id.desc()).limit(limit + 1)
        ).all()
    )
    items = rows[:limit]
    next_cursor = (
        encode_cursor(items[-1].created_at, items[-1].id) if len(rows) > limit and items else None
    )
    return items, next_cursor


def create_asset(session: Session, data: AssetCreate, actor: Principal) -> Asset:
    clash = session.scalar(
        select(Asset.id).where(
            or_(Asset.name == data.name, Asset.lab_identifier == data.lab_identifier)
        )
    )
    if clash is not None:
        raise Conflict(
            "An asset with this name or lab identifier already exists.",
            error_code="ASSET_EXISTS",
        )
    asset = Asset(**data.model_dump(), scope_status=ScopeStatus.PENDING, created_by=actor.user_id)
    session.add(asset)
    session.flush()
    audit.record(
        session,
        AuditEvent(
            action="asset.create",
            result=AuditResult.SUCCESS,
            actor_id=actor.user_id,
            actor_label=actor.username,
            resource_type="asset",
            resource_id=str(asset.id),
            details={"name": asset.name, "address": asset.address},
        ),
    )
    session.commit()
    return asset


def decide_scope(
    session: Session,
    asset_id: uuid.UUID,
    decision: ScopeDecision,
    actor: Principal,
    clock: Clock,
    settings: Settings,
) -> Asset:
    asset = get_asset(session, asset_id)
    now = clock.now()

    if decision.decision == "approve":
        expires_at = decision.expires_at
        if expires_at is None:
            raise ValidationFailed(
                "An approval needs an expiry date.", error_code="EXPIRY_REQUIRED"
            )
        if expires_at.tzinfo is None:
            raise ValidationFailed(
                "The expiry must include a timezone.", error_code="INVALID_EXPIRY"
            )
        latest = now + timedelta(days=settings.scope_approval_max_days)
        if not now < expires_at <= latest:
            raise ValidationFailed(
                f"The expiry must be in the future and at most "
                f"{settings.scope_approval_max_days} days away.",
                error_code="INVALID_EXPIRY",
            )
        asset.scope_status = ScopeStatus.APPROVED
        asset.approved_by = actor.user_id
        asset.approved_at = now
        asset.expires_at = expires_at
        action, details = "asset.scope_approve", {"expires_at": expires_at.isoformat()}
    else:
        if asset.scope_status is ScopeStatus.REVOKED:
            raise Conflict("The asset's scope is already revoked.", error_code="ALREADY_REVOKED")
        asset.scope_status = ScopeStatus.REVOKED
        action, details = "asset.scope_revoke", {}

    if decision.note:
        details["note"] = decision.note
    audit.record(
        session,
        AuditEvent(
            action=action,
            result=AuditResult.SUCCESS,
            actor_id=actor.user_id,
            actor_label=actor.username,
            resource_type="asset",
            resource_id=str(asset.id),
            details=details,
        ),
    )
    session.commit()
    return asset


def ensure_in_scope(
    asset: Asset, now: datetime, *, actor_id: uuid.UUID | None, actor_label: str | None, action: str
) -> None:
    """Raise 409 (and audit the denial) unless work may target this asset now."""
    if not asset.is_in_scope(now):
        raise AssetOutOfScope(
            audit=AuditEvent(
                action=action,
                result=AuditResult.DENIED,
                actor_id=actor_id,
                actor_label=actor_label,
                resource_type="asset",
                resource_id=str(asset.id),
                details={"reason": "out_of_scope", "status": asset.effective_status(now)},
            )
        )
