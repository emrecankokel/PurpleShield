"""Job handlers: one function per job type.

A handler receives the job and an open database session. Anything it writes
through that session commits together with the job's completion, and is rolled
back if this worker lost the lease in the meantime. That is what keeps a job
that ran twice from producing two results (ARCHITECTURE §5).
"""

import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session


class PermanentJobError(Exception):
    """The job can never succeed (bad payload, unknown type): do not retry it."""


@dataclass(frozen=True)
class ClaimedJob:
    id: uuid.UUID
    type: str
    payload: Mapping[str, Any]
    asset_id: uuid.UUID | None
    attempts: int


@dataclass(frozen=True)
class JobContext:
    job: ClaimedJob
    session: Session
    worker_id: str
    # True once the lease is lost or a user asked to cancel; long handlers poll it
    # between steps and stop early.
    should_stop: Callable[[], bool]


type HandlerResult = Mapping[str, Any] | None
type Handler = Callable[[JobContext], HandlerResult]


def noop(ctx: JobContext) -> HandlerResult:
    """Does nothing. Exercises the queue end to end (claim, lease, complete)."""
    return {"handled_by": ctx.worker_id, "attempt": ctx.job.attempts}


DEFAULT_HANDLERS: Mapping[str, Handler] = {"noop": noop}
