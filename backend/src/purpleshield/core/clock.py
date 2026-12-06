"""Injectable time source (docs/adr/0012-injectable-clock.md).

Application logic asks a ``Clock`` for the time instead of calling
``datetime.now()``, so tests can freeze and advance time deterministically.
The job queue is the exception: it uses the database's ``now()`` so that every
worker process agrees on lease expiry.
"""

from datetime import UTC, datetime, timedelta
from typing import Protocol


class Clock(Protocol):
    def now(self) -> datetime: ...


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(UTC)


class FixedClock:
    """A clock that only moves when told to. For tests."""

    def __init__(self, start: datetime) -> None:
        if start.tzinfo is None:
            raise ValueError("FixedClock needs a timezone-aware datetime")
        self._now = start

    def now(self) -> datetime:
        return self._now

    def advance(self, delta: timedelta) -> None:
        self._now += delta


_system_clock = SystemClock()


def get_clock() -> Clock:
    """FastAPI dependency; override it in tests with a ``FixedClock``."""
    return _system_clock
