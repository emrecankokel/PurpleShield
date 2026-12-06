"""Application settings, read from environment variables prefixed with ``PS_``."""

from functools import lru_cache
from typing import Literal

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="PS_", extra="ignore")

    env: Literal["development", "test", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    log_format: Literal["json", "console"] = "json"
    # SecretStr keeps the password out of reprs and logs.
    database_url: SecretStr | None = None

    # --- Sessions ------------------------------------------------------------
    session_idle_minutes: int = 8 * 60
    session_absolute_hours: int = 24
    # Browsers only send Secure cookies over HTTPS (localhost aside), so local
    # http development turns this off explicitly. Production must keep it on.
    cookie_secure: bool = True

    # --- Login protection ------------------------------------------------------
    login_max_attempts_per_ip_per_minute: int = 20
    login_max_failures_per_user_per_minute: int = 5
    login_lockout_threshold: int = 10
    login_lockout_minutes: int = 15

    # --- Assets ------------------------------------------------------------------
    scope_approval_max_days: int = 90

    # --- Worker --------------------------------------------------------------------
    worker_heartbeat_seconds: float = 10.0
    worker_poll_seconds: float = 2.0
    job_lease_seconds: int = 60

    @property
    def is_development(self) -> bool:
        return self.env == "development"


@lru_cache
def get_settings() -> Settings:
    return Settings()
