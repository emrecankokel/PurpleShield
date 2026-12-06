"""The job loop: claim, run the handler under a lease, record the outcome."""

import os
import socket
import threading
import time
import uuid
from collections.abc import Callable, Mapping
from datetime import timedelta
from enum import StrEnum

import psycopg
import structlog
from psycopg import sql
from psycopg.rows import TupleRow
from sqlalchemy.orm import Session, sessionmaker

from purpleshield import __version__
from purpleshield.modules.jobs import repository
from purpleshield.modules.jobs.models import JobStatus
from purpleshield.worker.handlers import ClaimedJob, Handler, JobContext, PermanentJobError

log = structlog.get_logger("purpleshield.worker")

type Listener = psycopg.Connection[TupleRow]

# Longest a blocking wait may delay shutdown.
STOP_CHECK_SECONDS = 0.5


class Outcome(StrEnum):
    SUCCEEDED = "succeeded"
    RETRY = "retry"
    DEAD = "dead"
    LEASE_LOST = "lease_lost"


def new_worker_id() -> str:
    """Unique per process, so a restarted worker never mistakes an old lease for its own."""
    return f"{socket.gethostname()}:{os.getpid()}:{uuid.uuid4().hex[:8]}"


class _Ticker(threading.Thread):
    """Calls ``tick`` every ``interval`` seconds until stopped. ``tick`` returns False to quit."""

    def __init__(self, name: str, interval: float, tick: Callable[[], bool]) -> None:
        super().__init__(name=name, daemon=True)
        self._interval = interval
        self._tick = tick
        self._done = threading.Event()

    def run(self) -> None:
        while not self._done.wait(self._interval):
            if not self._tick():
                return

    def stop(self) -> None:
        self._done.set()
        self.join()


class JobRunner:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        handlers: Mapping[str, Handler],
        *,
        worker_id: str | None = None,
        lease_seconds: float = 60,
        poll_seconds: float = 2,
        heartbeat_seconds: float = 10,
        listen_dsn: str | None = None,
    ) -> None:
        self._session_factory = session_factory
        self._handlers = dict(handlers)
        self.worker_id = worker_id or new_worker_id()
        self._lease = timedelta(seconds=lease_seconds)
        self._poll_seconds = poll_seconds
        self._heartbeat_seconds = heartbeat_seconds
        self._listen_dsn = listen_dsn

    # --- One job ---------------------------------------------------------------

    def claim_next(self) -> ClaimedJob | None:
        with self._session_factory() as session:
            job = repository.claim(session, self.worker_id, self._lease)
            claimed = (
                None
                if job is None
                else ClaimedJob(
                    id=job.id,
                    type=job.type,
                    payload=dict(job.payload),
                    asset_id=job.asset_id,
                    attempts=job.attempts,
                )
            )
            # Commits a reclaimed job's dead state too, even when nothing is returned.
            session.commit()
            return claimed

    def execute(self, job: ClaimedJob) -> Outcome:
        """Run the handler while a background thread keeps the lease alive."""
        bound = log.bind(job_id=str(job.id), job_type=job.type, attempt=job.attempts)
        lost = threading.Event()

        def extend() -> bool:
            try:
                with self._session_factory() as session:
                    ours = repository.extend_lease(session, job.id, self.worker_id, self._lease)
                    session.commit()
            except Exception:
                # A transient DB error is not a lost lease; try again next tick.
                bound.warning("lease_extend_failed", exc_info=True)
                return True
            if not ours:
                bound.warning("lease_lost")
                lost.set()
            return ours

        keeper = _Ticker(f"lease-{job.id}", self._lease.total_seconds() / 3, extend)
        keeper.start()
        try:
            return self._execute(job, lost, bound)
        finally:
            keeper.stop()

    def _execute(
        self, job: ClaimedJob, lost: threading.Event, bound: structlog.typing.FilteringBoundLogger
    ) -> Outcome:
        with self._session_factory() as session:
            try:
                handler = self._handlers.get(job.type)
                if handler is None:
                    raise PermanentJobError(f"No handler for job type {job.type!r}")

                def should_stop() -> bool:
                    return lost.is_set() or repository.is_cancel_requested(session, job.id)

                result = handler(JobContext(job, session, self.worker_id, should_stop))
                # The completion is guarded by locked_by, so a worker whose lease was
                # taken over cannot overwrite the new owner's run.
                if not lost.is_set() and repository.complete(
                    session, job.id, self.worker_id, result
                ):
                    session.commit()
                    bound.info("job_succeeded")
                    return Outcome.SUCCEEDED
                session.rollback()
                bound.warning("job_result_discarded", reason="lease_lost")
                return Outcome.LEASE_LOST
            except Exception as exc:
                session.rollback()
                status = repository.fail(
                    session,
                    job.id,
                    self.worker_id,
                    f"{type(exc).__name__}: {exc}",
                    retryable=not isinstance(exc, PermanentJobError),
                )
                session.commit()
                if status is None:
                    bound.warning("job_failure_discarded", reason="lease_lost")
                    return Outcome.LEASE_LOST
                bound.warning("job_failed", status=status.value, exc_info=True)
                return Outcome.RETRY if status is JobStatus.QUEUED else Outcome.DEAD

    def run_once(self) -> bool:
        """Run one job if any is ready. Returns False when the queue had nothing."""
        job = self.claim_next()
        if job is None:
            return False
        self.execute(job)
        return True

    # --- The loop --------------------------------------------------------------------

    def beat(self) -> bool:
        try:
            with self._session_factory() as session:
                repository.beat(
                    session,
                    worker_id=self.worker_id,
                    hostname=socket.gethostname(),
                    version=__version__,
                )
                session.commit()
        except Exception:
            log.warning("heartbeat_failed", exc_info=True)
        return True

    def run(self, stop: threading.Event) -> None:
        """Process jobs until ``stop`` is set. Idle waits wake on NOTIFY or after a poll."""
        log.info("worker_started", worker_id=self.worker_id)
        self.beat()
        heart = _Ticker("heartbeat", self._heartbeat_seconds, self.beat)
        heart.start()
        listener: Listener | None = None
        try:
            while not stop.is_set():
                try:
                    if self.run_once():
                        continue  # more work may be waiting: drain before sleeping
                except Exception:
                    log.exception("job_loop_failed")
                if listener is None or listener.closed:
                    listener = self._listen()
                if listener is None:
                    stop.wait(self._poll_seconds)
                else:
                    self._wait_for_notify(listener, stop)
        finally:
            heart.stop()
            if listener is not None:
                listener.close()
            log.info("worker_stopped", worker_id=self.worker_id)

    def _listen(self) -> Listener | None:
        if self._listen_dsn is None:
            return None
        try:
            conn = psycopg.connect(self._listen_dsn, autocommit=True, connect_timeout=5)
            conn.execute(sql.SQL("LISTEN {}").format(sql.Identifier(repository.NOTIFY_CHANNEL)))
        except psycopg.Error:
            log.warning("listen_unavailable", exc_info=True)
            return None
        return conn

    def _wait_for_notify(self, listener: Listener, stop: threading.Event) -> None:
        """Return on a NOTIFY, on ``stop``, or after one poll interval (the fallback
        for a missed notification). Waits in short slices so shutdown stays quick."""
        deadline = time.monotonic() + self._poll_seconds
        try:
            while not stop.is_set():
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return
                slice_seconds = min(remaining, STOP_CHECK_SECONDS)
                for _ in listener.notifies(timeout=slice_seconds, stop_after=1):
                    return
        except psycopg.Error:
            log.warning("listen_lost", exc_info=True)
            listener.close()
            stop.wait(self._poll_seconds)
