"""Application errors and the response envelope they map to.

Every error leaves the API as
``{"error_code": ..., "message": ..., "request_id": ..., "details": ...}``
(docs/ARCHITECTURE.md §10.4). An error may carry an ``AuditEvent``; the error
handler records it in its own transaction, so denials are audited even though
the request's own transaction is rolled back.
"""

from collections.abc import Mapping
from typing import Any

from purpleshield.core.audit import AuditEvent


class AppError(Exception):
    status_code = 500
    error_code = "INTERNAL_ERROR"
    default_message = "An unexpected error occurred."

    def __init__(
        self,
        message: str | None = None,
        *,
        error_code: str | None = None,
        details: Mapping[str, Any] | None = None,
        audit: AuditEvent | None = None,
        headers: Mapping[str, str] | None = None,
    ) -> None:
        self.message = message or self.default_message
        if error_code is not None:
            self.error_code = error_code
        self.details = dict(details) if details else None
        self.audit = audit
        self.headers = dict(headers) if headers else None
        super().__init__(self.message)


class NotAuthenticated(AppError):
    status_code = 401
    error_code = "NOT_AUTHENTICATED"
    default_message = "Authentication is required."


class InvalidCredentials(NotAuthenticated):
    error_code = "INVALID_CREDENTIALS"
    default_message = "Invalid username or password."


class PermissionDenied(AppError):
    status_code = 403
    error_code = "PERMISSION_DENIED"
    default_message = "You do not have permission to perform this action."


class NotFound(AppError):
    status_code = 404
    error_code = "NOT_FOUND"
    default_message = "The requested resource was not found."


class Conflict(AppError):
    status_code = 409
    error_code = "CONFLICT"
    default_message = "The request conflicts with the current state of the resource."


class ValidationFailed(AppError):
    status_code = 422
    error_code = "VALIDATION_ERROR"
    default_message = "The request is not valid."


class RateLimited(AppError):
    status_code = 429
    error_code = "RATE_LIMITED"
    default_message = "Too many requests. Try again later."


class ServiceUnavailable(AppError):
    status_code = 503
    error_code = "SERVICE_UNAVAILABLE"
    default_message = "The service is temporarily unavailable."
