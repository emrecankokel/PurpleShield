"""Worker entrypoint: ``python -m purpleshield.worker_main``.

Phase 1 runs the job loop. The detection loop (Phase 2) joins it here.
"""

import signal
import threading
from types import FrameType

import structlog

from purpleshield.core.config import get_settings
from purpleshield.core.db import get_engine, get_session_factory, libpq_dsn
from purpleshield.core.logging import configure_logging
from purpleshield.worker.handlers import DEFAULT_HANDLERS
from purpleshield.worker.runner import JobRunner

log = structlog.get_logger("purpleshield.worker")


def build_runner() -> JobRunner:
    settings = get_settings()
    engine = get_engine()
    return JobRunner(
        get_session_factory(),
        DEFAULT_HANDLERS,
        lease_seconds=settings.job_lease_seconds,
        poll_seconds=settings.worker_poll_seconds,
        heartbeat_seconds=settings.worker_heartbeat_seconds,
        listen_dsn=libpq_dsn(engine) if engine is not None else None,
    )


def main() -> None:
    configure_logging()
    stop = threading.Event()

    def _request_stop(signum: int, _frame: FrameType | None) -> None:
        log.info("shutdown_requested", signal=signum)
        stop.set()

    signal.signal(signal.SIGTERM, _request_stop)
    signal.signal(signal.SIGINT, _request_stop)
    build_runner().run(stop)


if __name__ == "__main__":
    main()
