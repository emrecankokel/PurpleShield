"""Liveness and readiness probes. Both are public: they reveal no data."""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Response, status
from pydantic import BaseModel
from sqlalchemy import Engine

from purpleshield.core.db import get_engine, ping
from purpleshield.modules.auth.deps import PUBLIC

router = APIRouter(prefix="/health", tags=["health"], dependencies=[PUBLIC])


class LiveStatus(BaseModel):
    status: Literal["ok"]


class ReadyStatus(BaseModel):
    status: Literal["ok", "unavailable"]
    database: Literal["ok", "unreachable", "not_configured"]


@router.get("/live")
def live() -> LiveStatus:
    """The process is up and serving requests."""
    return LiveStatus(status="ok")


@router.get(
    "/ready",
    responses={status.HTTP_503_SERVICE_UNAVAILABLE: {"model": ReadyStatus}},
)
def ready(
    response: Response,
    engine: Annotated[Engine | None, Depends(get_engine)],
) -> ReadyStatus:
    """The process can do useful work: its dependencies are reachable."""
    if engine is None:
        database: Literal["ok", "unreachable", "not_configured"] = "not_configured"
    elif ping(engine):
        database = "ok"
    else:
        database = "unreachable"

    if database != "ok":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return ReadyStatus(status="unavailable", database=database)
    return ReadyStatus(status="ok", database=database)
