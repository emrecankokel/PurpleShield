import uuid
from collections.abc import Mapping
from typing import Any

from sqlalchemy.orm import Session

from purpleshield.core import audit
from purpleshield.core.audit import AuditEvent, AuditResult
from purpleshield.core.clock import Clock
from purpleshield.core.errors import NotFound
from purpleshield.modules.assets.service import ensure_in_scope, get_asset
from purpleshield.modules.auth.principal import Principal
from purpleshield.modules.jobs import repository
from purpleshield.modules.jobs.models import Job


def submit(
    session: Session,
    *,
    job_type: str,
    actor: Principal,
    clock: Clock,
    asset_id: uuid.UUID | None = None,
    payload: Mapping[str, Any] | None = None,
    idempotency_key: str | None = None,
) -> Job:
    """Queue work on behalf of a user. Work aimed at an asset requires it to be in scope.

    Resubmitting with the same idempotency key returns the original job. Keys are
    per user, so one user can never receive another user's job through a key clash.
    """
    action = f"job.submit.{job_type}"
    if asset_id is not None:
        asset = get_asset(session, asset_id)
        ensure_in_scope(
            asset, clock.now(), actor_id=actor.user_id, actor_label=actor.username, action=action
        )
    job, created = repository.enqueue(
        session,
        job_type=job_type,
        payload=payload,
        asset_id=asset_id,
        idempotency_key=f"{actor.user_id}:{idempotency_key}" if idempotency_key else None,
        created_by=actor.user_id,
    )
    if created:
        audit.record(
            session,
            AuditEvent(
                action=action,
                result=AuditResult.SUCCESS,
                actor_id=actor.user_id,
                actor_label=actor.username,
                resource_type="job",
                resource_id=str(job.id),
                details={"asset_id": str(asset_id) if asset_id else None},
            ),
        )
    session.commit()
    return job


def get_job(session: Session, job_id: uuid.UUID) -> Job:
    job = session.get(Job, job_id)
    if job is None:
        raise NotFound("Job not found.")
    return job
