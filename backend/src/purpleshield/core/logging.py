"""Logging setup. Structured JSON logs with masking arrive in Phase 1."""

import logging

from purpleshield.core.config import get_settings


def configure_logging() -> None:
    logging.basicConfig(
        level=get_settings().log_level,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
