"""Worker entrypoint. Phase 0: a heartbeat loop that shuts down cleanly.

The job runner (Phase 1) and the detection loop (Phase 2) plug in here.
"""

import logging
import signal
import threading
from types import FrameType

from purpleshield.core.config import get_settings
from purpleshield.core.logging import configure_logging

log = logging.getLogger("purpleshield.worker")


def run(stop: threading.Event, heartbeat_seconds: float) -> int:
    """Run until ``stop`` is set. Returns the number of heartbeats emitted."""
    beats = 0
    log.info("worker started")
    while not stop.wait(timeout=heartbeat_seconds):
        beats += 1
        log.debug("worker heartbeat %d", beats)
    log.info("worker stopped after %d heartbeats", beats)
    return beats


def main() -> None:
    configure_logging()
    stop = threading.Event()

    def _request_stop(signum: int, _frame: FrameType | None) -> None:
        log.info("received signal %d, shutting down", signum)
        stop.set()

    signal.signal(signal.SIGTERM, _request_stop)
    signal.signal(signal.SIGINT, _request_stop)
    run(stop, get_settings().worker_heartbeat_seconds)


if __name__ == "__main__":
    main()
