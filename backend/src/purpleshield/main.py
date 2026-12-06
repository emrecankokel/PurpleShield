"""FastAPI application factory. Run with ``uvicorn purpleshield.main:create_app --factory``."""

from fastapi import FastAPI

from purpleshield import __version__
from purpleshield.core.config import get_settings
from purpleshield.core.logging import configure_logging
from purpleshield.modules.health.router import router as health_router

API_PREFIX = "/api/v1"


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging()

    # Interactive docs only in development; the schema itself stays available
    # so the frontend client can be generated from it.
    app = FastAPI(
        title="PurpleShield API",
        version=__version__,
        docs_url="/api/docs" if settings.is_development else None,
        redoc_url=None,
        openapi_url=f"{API_PREFIX}/openapi.json",
    )
    app.include_router(health_router, prefix=API_PREFIX)
    return app
