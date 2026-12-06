import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, status
from pydantic import BaseModel, ConfigDict, Field

from purpleshield.core.rbac import Permission
from purpleshield.modules.auth.deps import AppClock, DbSession, require
from purpleshield.modules.auth.principal import Principal
from purpleshield.modules.jobs import service
from purpleshield.modules.jobs.models import JobStatus

router = APIRouter(prefix="/jobs", tags=["jobs"])


class JobSubmit(BaseModel):
    # Only the diagnostic job is submittable directly. Real work (assessments,
    # scenario runs) gets its own endpoints, which queue jobs internally.
    type: Literal["noop"]
    asset_id: uuid.UUID | None = None
    payload: dict[str, Any] = Field(default_factory=dict)
    idempotency_key: str | None = Field(
        default=None, min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_-]+$"
    )


class JobOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    type: str
    status: JobStatus
    asset_id: uuid.UUID | None
    attempts: int
    max_attempts: int
    run_after: datetime
    last_error: str | None
    result_ref: dict[str, Any] | None
    cancel_requested: bool
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None


@router.post("", status_code=status.HTTP_202_ACCEPTED)
def submit_job(
    body: JobSubmit,
    principal: Annotated[Principal, require(Permission.ASSESSMENTS_RUN)],
    session: DbSession,
    clock: AppClock,
) -> JobOut:
    job = service.submit(
        session,
        job_type=body.type,
        actor=principal,
        clock=clock,
        asset_id=body.asset_id,
        payload=body.payload,
        idempotency_key=body.idempotency_key,
    )
    return JobOut.model_validate(job)


@router.get("/{job_id}")
def get_job(
    job_id: uuid.UUID,
    _principal: Annotated[Principal, require(Permission.JOBS_READ)],
    session: DbSession,
) -> JobOut:
    return JobOut.model_validate(service.get_job(session, job_id))
