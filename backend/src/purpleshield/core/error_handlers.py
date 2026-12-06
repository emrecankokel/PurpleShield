"""Exception handlers that turn every failure into the standard error envelope."""

from typing import Any

import structlog
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from purpleshield.core import audit
from purpleshield.core.db import get_session_factory
from purpleshield.core.errors import AppError
from purpleshield.core.request_context import (
    INTERNAL_ERROR_CODE,
    INTERNAL_ERROR_MESSAGE,
    current_request_id,
)

log = structlog.get_logger("purpleshield.errors")

_HTTP_ERROR_CODES = {
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    413: "PAYLOAD_TOO_LARGE",
    415: "UNSUPPORTED_MEDIA_TYPE",
}


def _envelope(
    status_code: int,
    error_code: str,
    message: str,
    details: Any = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    body: dict[str, Any] = {
        "error_code": error_code,
        "message": message,
        "request_id": current_request_id(),
    }
    if details is not None:
        body["details"] = details
    return JSONResponse(status_code=status_code, content=body, headers=headers)


def _persist_audit(event: audit.AuditEvent) -> None:
    # A failure to audit must never hide the original error from the client.
    try:
        with get_session_factory()() as session:
            audit.record(session, event)
            session.commit()
    except Exception:
        log.exception("audit_write_failed", action=event.action)


# Starlette registers handlers as (Request, Exception); each one narrows the type
# itself and defers anything unexpected to the generic 500 path.


def handle_app_error(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, AppError):
        return handle_unexpected(request, exc)
    if exc.audit is not None:
        _persist_audit(exc.audit)
    if exc.status_code >= 500:
        log.error("app_error", error_code=exc.error_code, message=exc.message)
    return _envelope(exc.status_code, exc.error_code, exc.message, exc.details, exc.headers)


def handle_validation_error(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, RequestValidationError):
        return handle_unexpected(request, exc)
    # The offending input is dropped on purpose: it may be a password or token.
    details = [
        {"loc": list(err.get("loc", ())), "msg": err.get("msg"), "type": err.get("type")}
        for err in exc.errors()
    ]
    return _envelope(422, "VALIDATION_ERROR", "The request is not valid.", details)


def handle_http_exception(request: Request, exc: Exception) -> JSONResponse:
    if not isinstance(exc, StarletteHTTPException):
        return handle_unexpected(request, exc)
    code = _HTTP_ERROR_CODES.get(exc.status_code, "HTTP_ERROR")
    headers = dict(exc.headers) if exc.headers else None
    return _envelope(exc.status_code, code, str(exc.detail), headers=headers)


def handle_unexpected(_request: Request, exc: Exception) -> JSONResponse:
    log.error("unhandled_error", exc_info=exc)
    return _envelope(500, INTERNAL_ERROR_CODE, INTERNAL_ERROR_MESSAGE)


def register_error_handlers(app: FastAPI) -> None:
    """Expected errors. Unhandled exceptions are answered by RequestContextMiddleware,
    which still knows the request id when they reach it."""
    app.add_exception_handler(AppError, handle_app_error)
    app.add_exception_handler(RequestValidationError, handle_validation_error)
    app.add_exception_handler(StarletteHTTPException, handle_http_exception)
