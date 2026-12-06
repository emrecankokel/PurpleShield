"""The job queue and runner, including acceptance test T07.

T07: a job survives a worker crash, and running it again never produces a
second result.
"""

import threading
import time
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

import pytest
from sqlalchemy import Engine, func, select, update
from sqlalchemy.orm import Session, sessionmaker

from purpleshield.core import audit
from purpleshield.core.audit import AuditEvent, AuditLog, AuditResult
from purpleshield.core.db import libpq_dsn
from purpleshield.modules.jobs import repository
from purpleshield.modules.jobs.models import Job, JobStatus, WorkerHeartbeat
from purpleshield.worker.handlers import (
    DEFAULT_HANDLERS,
    Handler,
    HandlerResult,
    JobContext,
    PermanentJobError,
)
from purpleshield.worker.runner import JobRunner, Outcome

pytestmark = pytest.mark.integration

EFFECT = "test.job_effect"


@pytest.fixture
def factory(db: Session) -> sessionmaker[Session]:
    return sessionmaker(bind=db.get_bind(), expire_on_commit=False)


@pytest.fixture
def make_runner(factory: sessionmaker[Session]) -> Callable[..., JobRunner]:
    def _make(handlers: dict[str, Handler] | None = None, **kwargs: Any) -> JobRunner:
        return JobRunner(factory, handlers or dict(DEFAULT_HANDLERS), **kwargs)

    return _make


def _enqueue(db: Session, job_type: str = "noop", **kwargs: Any) -> uuid.UUID:
    job, _ = repository.enqueue(db, job_type=job_type, **kwargs)
    db.commit()
    return job.id


def _job(db: Session, job_id: uuid.UUID) -> Job:
    db.expire_all()
    job = db.get(Job, job_id)
    assert job is not None
    return job


def _expire_lease(db: Session, job_id: uuid.UUID) -> None:
    """What the passage of time does to a crashed worker's lease."""
    db.execute(
        update(Job).where(Job.id == job_id).values(locked_until=func.now() - timedelta(seconds=1))
    )
    db.commit()


def _make_runnable(db: Session, job_id: uuid.UUID) -> None:
    """Skip the retry backoff."""
    db.execute(update(Job).where(Job.id == job_id).values(run_after=func.now()))
    db.commit()


def _claim_and_execute(runner: JobRunner) -> Outcome:
    claimed = runner.claim_next()
    assert claimed is not None
    return runner.execute(claimed)


def _effect_handler(ctx: JobContext) -> HandlerResult:
    """Writes a row through the job's session: the stand-in for a result table."""
    audit.record(
        ctx.session,
        AuditEvent(
            action=EFFECT,
            result=AuditResult.SUCCESS,
            actor_label=ctx.worker_id,
            resource_id=str(ctx.job.id),
        ),
    )
    return {"by": ctx.worker_id}


def _effects(db: Session, job_id: uuid.UUID) -> int:
    count = db.scalar(
        select(func.count()).where(AuditLog.action == EFFECT, AuditLog.resource_id == str(job_id))
    )
    return count or 0


# --- Basics ----------------------------------------------------------------------------


def test_noop_job_runs_to_completion(db: Session, make_runner: Callable[..., JobRunner]) -> None:
    job_id = _enqueue(db)
    runner = make_runner()

    assert runner.run_once() is True
    assert runner.run_once() is False  # queue is empty

    job = _job(db, job_id)
    assert job.status is JobStatus.SUCCEEDED
    assert job.attempts == 1
    assert job.result_ref == {"handled_by": runner.worker_id, "attempt": 1}
    assert job.locked_by is None
    assert job.finished_at is not None


def test_same_idempotency_key_returns_the_same_job(db: Session) -> None:
    first, created_first = repository.enqueue(db, job_type="noop", idempotency_key="k-1")
    second, created_second = repository.enqueue(db, job_type="noop", idempotency_key="k-1")
    db.commit()

    assert first.id == second.id
    assert (created_first, created_second) == (True, False)
    assert db.scalar(select(func.count()).select_from(Job)) == 1


def test_concurrent_claims_never_take_the_same_job(
    db: Session, factory: sessionmaker[Session]
) -> None:
    ids = {_enqueue(db), _enqueue(db)}
    lease = timedelta(seconds=60)

    with factory() as one, factory() as two:
        a = repository.claim(one, "worker-a", lease)
        b = repository.claim(two, "worker-b", lease)  # SKIP LOCKED: a's row is locked
        c = repository.claim(two, "worker-b", lease)
        assert a is not None and b is not None
        assert {a.id, b.id} == ids
        assert c is None
        one.commit()
        two.commit()


def test_transient_errors_retry_with_backoff_then_die(
    db: Session, make_runner: Callable[..., JobRunner]
) -> None:
    def flaky(_ctx: JobContext) -> HandlerResult:
        raise ConnectionError("target unreachable")

    job_id = _enqueue(db, "flaky")
    runner = make_runner({"flaky": flaky})

    assert runner.run_once() is True
    job = _job(db, job_id)
    assert job.status is JobStatus.QUEUED
    assert job.last_error == "ConnectionError: target unreachable"
    assert runner.run_once() is False  # backing off: not runnable yet

    _make_runnable(db, job_id)
    assert _claim_and_execute(runner) is Outcome.RETRY
    _make_runnable(db, job_id)
    assert _claim_and_execute(runner) is Outcome.DEAD

    job = _job(db, job_id)
    assert job.status is JobStatus.DEAD
    assert job.attempts == 3


def test_backoff_doubles(db: Session, make_runner: Callable[..., JobRunner]) -> None:
    def flaky(_ctx: JobContext) -> HandlerResult:
        raise TimeoutError

    job_id = _enqueue(db, "flaky", max_attempts=5)
    runner = make_runner({"flaky": flaky})
    delays: list[int] = []
    for _ in range(3):
        _make_runnable(db, job_id)
        runner.run_once()
        job = _job(db, job_id)
        now = db.scalar(select(func.now()))
        assert now is not None
        delays.append(round((job.run_after - now).total_seconds()))

    assert delays == [5, 10, 20]


@pytest.mark.parametrize("job_type", ["broken", "unknown-type"])
def test_permanent_errors_are_not_retried(
    db: Session, make_runner: Callable[..., JobRunner], job_type: str
) -> None:
    def broken(_ctx: JobContext) -> HandlerResult:
        raise PermanentJobError("payload is missing 'target'")

    job_id = _enqueue(db, job_type)

    make_runner({"broken": broken}).run_once()

    job = _job(db, job_id)
    assert job.status is JobStatus.DEAD
    assert job.attempts == 1


def test_handler_writes_roll_back_when_the_job_fails(
    db: Session, make_runner: Callable[..., JobRunner]
) -> None:
    def half_done(ctx: JobContext) -> HandlerResult:
        _effect_handler(ctx)
        raise ValueError("failed after writing")

    job_id = _enqueue(db, "half")

    make_runner({"half": half_done}).run_once()

    assert _effects(db, job_id) == 0


# --- T07 -------------------------------------------------------------------------------


def test_t07_a_crashed_workers_job_is_reclaimed_and_runs_once(
    db: Session, make_runner: Callable[..., JobRunner]
) -> None:
    handlers = {"effect": _effect_handler}
    crashed, survivor = make_runner(handlers), make_runner(handlers)
    job_id = _enqueue(db, "effect")

    claimed = crashed.claim_next()  # ...and then the process dies
    assert claimed is not None
    assert survivor.run_once() is False  # the lease still protects the job

    _expire_lease(db, job_id)
    assert survivor.run_once() is True

    job = _job(db, job_id)
    assert job.status is JobStatus.SUCCEEDED
    assert job.attempts == 2
    assert job.result_ref == {"by": survivor.worker_id}
    assert _effects(db, job_id) == 1


def test_t07_a_worker_that_lost_its_lease_cannot_write_a_second_result(
    db: Session, make_runner: Callable[..., JobRunner]
) -> None:
    handlers = {"effect": _effect_handler}
    stalled, survivor = make_runner(handlers), make_runner(handlers)
    job_id = _enqueue(db, "effect")

    claimed = stalled.claim_next()  # stalls (GC pause, network partition) past its lease
    assert claimed is not None
    _expire_lease(db, job_id)
    survivor.run_once()

    # The stalled worker wakes up and finishes its run.
    assert stalled.execute(claimed) is Outcome.LEASE_LOST

    job = _job(db, job_id)
    assert job.status is JobStatus.SUCCEEDED
    assert job.result_ref == {"by": survivor.worker_id}
    assert _effects(db, job_id) == 1


def test_t07_a_job_that_keeps_killing_workers_ends_up_dead(
    db: Session, make_runner: Callable[..., JobRunner]
) -> None:
    job_id = _enqueue(db)
    for _ in range(3):  # max_attempts: every worker that takes it crashes
        assert make_runner().claim_next() is not None
        _expire_lease(db, job_id)

    assert make_runner().claim_next() is None

    job = _job(db, job_id)
    assert job.status is JobStatus.DEAD
    assert job.last_error is not None


def test_lease_is_extended_while_a_long_job_runs(
    db: Session, make_runner: Callable[..., JobRunner]
) -> None:
    rival = make_runner()
    stolen: list[bool] = []

    def slow(ctx: JobContext) -> HandlerResult:
        time.sleep(1.5)  # far longer than the 0.6 s lease
        stolen.append(rival.claim_next() is not None)
        return None

    job_id = _enqueue(db, "slow")
    runner = make_runner({"slow": slow}, lease_seconds=0.6)

    assert runner.run_once() is True
    assert stolen == [False]
    assert _job(db, job_id).status is JobStatus.SUCCEEDED


# --- The loop --------------------------------------------------------------------------


@dataclass
class RunningWorker:
    runner: JobRunner
    stop: threading.Event
    thread: threading.Thread


@pytest.fixture
def running_worker(
    make_runner: Callable[..., JobRunner], migrated_engine: Engine
) -> Iterator[RunningWorker]:
    runner = make_runner(
        poll_seconds=5, heartbeat_seconds=0.2, listen_dsn=libpq_dsn(migrated_engine)
    )
    stop = threading.Event()
    thread = threading.Thread(target=runner.run, args=(stop,), daemon=True)
    thread.start()
    yield RunningWorker(runner, stop, thread)
    stop.set()
    thread.join(timeout=10)
    assert not thread.is_alive()


def _wait_for(predicate: Callable[[], bool], timeout: float = 3.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.05)
    return False


def test_worker_loop_wakes_on_notify_and_beats(db: Session, running_worker: RunningWorker) -> None:
    time.sleep(0.3)  # let the worker go idle on LISTEN
    job_id = _enqueue(db)

    # Well under the 5 s poll interval: only NOTIFY can explain it.
    assert _wait_for(lambda: _job(db, job_id).status is JobStatus.SUCCEEDED)
    beat = db.get(WorkerHeartbeat, running_worker.runner.worker_id)
    assert beat is not None
    assert beat.last_seen_at > beat.started_at


def test_worker_loop_stops_promptly_while_idle(running_worker: RunningWorker) -> None:
    time.sleep(0.3)  # idle on LISTEN, with a 5 s poll interval

    started = time.monotonic()
    running_worker.stop.set()
    running_worker.thread.join(timeout=2)

    assert not running_worker.thread.is_alive()
    assert time.monotonic() - started < 1.5
