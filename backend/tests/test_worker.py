import threading

from purpleshield.worker_main import run


def test_worker_stops_when_signalled() -> None:
    stop = threading.Event()
    stop.set()

    assert run(stop, heartbeat_seconds=0.01) == 0


def test_worker_emits_heartbeats_until_stopped() -> None:
    stop = threading.Event()
    timer = threading.Timer(0.2, stop.set)
    timer.start()
    try:
        beats = run(stop, heartbeat_seconds=0.01)
    finally:
        timer.cancel()

    assert beats > 0
