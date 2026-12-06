"""FastAPI application factory. Run with ``uvicorn purpleshield.main:create_app --factory``."""

from fastapi import FastAPI

from purpleshield import __version__
from purpleshield.core.config import get_settings
from purpleshield.core.error_handlers import register_error_handlers
from purpleshield.core.logging import configure_logging
from purpleshield.core.request_context import RequestContextMiddleware
from purpleshield.modules.assets.router import router as assets_router
from purpleshield.modules.audit.router import router as audit_router
from purpleshield.modules.auth.router import router as auth_router
from purpleshield.modules.health.router import router as health_router
from purpleshield.modules.jobs.router import router as jobs_router
from purpleshield.modules.users.router import router as users_router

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
    app.add_middleware(RequestContextMiddleware)
    register_error_handlers(app)
    for router in (
        health_router,
        auth_router,
        users_router,
        audit_router,
        assets_router,
        jobs_router,
    ):
        app.include_router(router, prefix=API_PREFIX)
    return app
