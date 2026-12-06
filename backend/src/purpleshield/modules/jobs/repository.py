"""Queue primitives. Every function runs in the caller's transaction; the caller commits.

All lease arithmetic uses the database clock (``now()``), so workers on
different hosts agree on when a lease has expired.
"""

import uuid
from collections.abc import Mapping
from datetime import timedelta
from typing import Any

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from purpleshield.modules.jobs.models import Job, JobStatus, WorkerHeartbeat

NOTIFY_CHANNEL = "jobs_new"
BASE_BACKOFF = timedelta(seconds=5)
MAX_ERROR_LENGTH = 2000


def enqueue(
    session: Session,
    *,
    job_type: str,
    payload: Mapping[str, Any] | None = None,
    asset_id: uuid.UUID | None = None,
    idempotency_key: str | None = None,
    created_by: uuid.UUID | None = None,
    max_attempts: int = 3,
) -> tuple[Job, bool]:
    """Insert a job, or return the existing one with the same idempotency key.

    The flag is True when a new job was created.
    """
    stmt = (
        pg_insert(Job)
        .values(
            id=uuid.uuid4(),
            type=job_type,
            status=JobStatus.QUEUED,
            payload=dict(payload or {}),
            asset_id=asset_id,
            idempotency_key=idempotency_key,
            created_by=created_by,
            max_attempts=max_attempts,
        )
        .on_conflict_do_nothing(index_elements=[Job.idempotency_key])
        .returning(Job.id)
    )
    new_id = session.scalar(stmt)
    if new_id is None:
        existing = session.scalar(select(Job).where(Job.idempotency_key == idempotency_key))
        if existing is None:  # pragma: no cover - only if the row vanished mid-transaction
            raise RuntimeError("idempotent insert conflicted but no job was found")
        return existing, False
    # Delivered when the transaction commits; wakes idle workers immediately.
    session.execute(select(func.pg_notify(NOTIFY_CHANNEL, str(new_id))))
    job = session.get(Job, new_id)
    if job is None:  # pragma: no cover - inserted a moment ago in this transaction
        raise RuntimeError("inserted job not found")
    return job, True


def claim(session: Session, worker_id: str, lease: timedelta) -> Job | None:
    """Take the next runnable job, or reclaim one whose worker's lease expired."""
    candidate = (
        select(Job.id)
        .where(
            or_(
                and_(Job.status == JobStatus.QUEUED, Job.run_after <= func.now()),
                and_(Job.status == JobStatus.RUNNING, Job.locked_until < func.now()),
            )
        )
        .order_by(Job.run_after)
        .limit(1)
        .with_for_update(skip_locked=True)
        .scalar_subquery()
    )
    stmt = (
        update(Job)
        .where(Job.id == candidate)
        .values(
            status=JobStatus.RUNNING,
            locked_by=worker_id,
            locked_until=func.now() + lease,
            attempts=Job.attempts + 1,
            started_at=func.coalesce(Job.started_at, func.now()),
        )
        .returning(Job)
        .execution_options(synchronize_session=False, populate_existing=True)
    )
    job = session.scalars(stmt).one_or_none()
    if job is not None and job.attempts > job.max_attempts:
        # Reclaimed after too many expired leases: the job keeps killing workers.
        job.status = JobStatus.DEAD
        job.locked_by = None
        job.locked_until = None
        job.finished_at = func.now()
        job.last_error = "Lease expired on every attempt; giving up."
        return None
    return job


def extend_lease(session: Session, job_id: uuid.UUID, worker_id: str, lease: timedelta) -> bool:
    """Push the lease forward. False means another worker owns the job now."""
    result = session.execute(
        update(Job)
        .where(Job.id == job_id, Job.locked_by == worker_id, Job.status == JobStatus.RUNNING)
        .values(locked_until=func.now() + lease)
        .returning(Job.id)
        .execution_options(synchronize_session=False)
    )
    return result.scalar_one_or_none() is not None


def complete(
    session: Session, job_id: uuid.UUID, worker_id: str, result_ref: Mapping[str, Any] | None
) -> bool:
    """Mark success. False if this worker no longer holds the lease (result discarded)."""
    result = session.execute(
        update(Job)
        .where(Job.id == job_id, Job.locked_by == worker_id, Job.status == JobStatus.RUNNING)
        .values(
            status=JobStatus.SUCCEEDED,
            result_ref=dict(result_ref) if result_ref is not None else None,
            finished_at=func.now(),
            locked_by=None,
            locked_until=None,
            last_error=None,
        )
        .returning(Job.id)
        .execution_options(synchronize_session=False)
    )
    return result.scalar_one_or_none() is not None


def fail(
    session: Session, job_id: uuid.UUID, worker_id: str, error: str, *, retryable: bool
) -> JobStatus | None:
    """Requeue with exponential backoff, or give up. None if the lease was lost."""
    job = session.scalar(
        select(Job)
        .where(Job.id == job_id, Job.locked_by == worker_id, Job.status == JobStatus.RUNNING)
        .with_for_update()
    )
    if job is None:
        return None
    job.last_error = error[:MAX_ERROR_LENGTH]
    job.locked_by = None
    job.locked_until = None
    if retryable and job.attempts < job.max_attempts:
        job.status = JobStatus.QUEUED
        job.run_after = func.now() + BASE_BACKOFF * (2 ** (job.attempts - 1))
    else:
        job.status = JobStatus.DEAD
        job.finished_at = func.now()
    return job.status


def is_cancel_requested(session: Session, job_id: uuid.UUID) -> bool:
    return bool(session.scalar(select(Job.cancel_requested).where(Job.id == job_id)))


def beat(session: Session, *, worker_id: str, hostname: str, version: str) -> None:
    stmt = pg_insert(WorkerHeartbeat).values(
        worker_id=worker_id,
        hostname=hostname,
        version=version,
        started_at=func.now(),
        last_seen_at=func.now(),
    )
    session.execute(
        stmt.on_conflict_do_update(
            index_elements=[WorkerHeartbeat.worker_id], set_={"last_seen_at": func.now()}
        )
    )
