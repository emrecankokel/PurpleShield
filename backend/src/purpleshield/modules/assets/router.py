import uuid
from typing import Annotated

from fastapi import APIRouter, Query, status

from purpleshield.core.pagination import DEFAULT_LIMIT, MAX_LIMIT, Page
from purpleshield.core.rbac import Permission
from purpleshield.modules.assets import service
from purpleshield.modules.assets.schemas import AssetCreate, AssetOut, ScopeDecision
from purpleshield.modules.auth.deps import AppClock, AppSettings, DbSession, require
from purpleshield.modules.auth.principal import Principal

router = APIRouter(prefix="/assets", tags=["assets"])


@router.get("")
def list_assets(
    _principal: Annotated[Principal, require(Permission.ASSETS_READ)],
    session: DbSession,
    clock: AppClock,
    cursor: str | None = None,
    limit: Annotated[int, Query(ge=1, le=MAX_LIMIT)] = DEFAULT_LIMIT,
) -> Page[AssetOut]:
    items, next_cursor = service.list_assets(session, limit=limit, cursor=cursor)
    now = clock.now()
    return Page[AssetOut](
        items=[AssetOut.from_asset(a, now) for a in items], next_cursor=next_cursor
    )


@router.post("", status_code=status.HTTP_201_CREATED)
def create_asset(
    body: AssetCreate,
    principal: Annotated[Principal, require(Permission.ASSETS_CREATE)],
    session: DbSession,
    clock: AppClock,
) -> AssetOut:
    return AssetOut.from_asset(service.create_asset(session, body, principal), clock.now())


@router.get("/{asset_id}")
def get_asset(
    asset_id: uuid.UUID,
    _principal: Annotated[Principal, require(Permission.ASSETS_READ)],
    session: DbSession,
    clock: AppClock,
) -> AssetOut:
    return AssetOut.from_asset(service.get_asset(session, asset_id), clock.now())


@router.post("/{asset_id}/scope-approval")
def decide_scope(
    asset_id: uuid.UUID,
    body: ScopeDecision,
    principal: Annotated[Principal, require(Permission.ASSETS_APPROVE)],
    session: DbSession,
    clock: AppClock,
    settings: AppSettings,
) -> AssetOut:
    asset = service.decide_scope(session, asset_id, body, principal, clock, settings)
    return AssetOut.from_asset(asset, clock.now())
