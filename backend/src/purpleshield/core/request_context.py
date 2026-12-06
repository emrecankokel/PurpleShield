"""Per-request context: request id and client address.

A pure ASGI middleware (no BaseHTTPMiddleware) so context variables reach
every log line and audit record, including those written from the thread pool.
"""

import re
import uuid
from contextvars import ContextVar

import structlog
from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

REQUEST_ID_HEADER = "X-Request-ID"
INTERNAL_ERROR_CODE = "INTERNAL_ERROR"
INTERNAL_ERROR_MESSAGE = "An unexpected error occurred."
_VALID_REQUEST_ID = re.compile(r"^[A-Za-z0-9-]{8,64}$")

_request_id: ContextVar[str | None] = ContextVar("request_id", default=None)
_client_ip: ContextVar[str | None] = ContextVar("client_ip", default=None)


def current_request_id() -> str | None:
    return _request_id.get()


def current_client_ip() -> str | None:
    return _client_ip.get()


def _pick_request_id(incoming: str | None) -> str:
    # Accept the id set by the nginx proxy; never trust arbitrary input.
    if incoming and _VALID_REQUEST_ID.match(incoming):
        return incoming
    return uuid.uuid4().hex


class RequestContextMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        request_id = _pick_request_id(Headers(scope=scope).get(REQUEST_ID_HEADER))
        client = scope.get("client")
        rid_token = _request_id.set(request_id)
        ip_token = _client_ip.set(client[0] if client else None)
        structlog.contextvars.bind_contextvars(request_id=request_id)

        response_started = False

        async def send_with_request_id(message: Message) -> None:
            nonlocal response_started
            if message["type"] == "http.response.start":
                response_started = True
                MutableHeaders(scope=message).append(REQUEST_ID_HEADER, request_id)
            await send(message)

        try:
            await self.app(scope, receive, send_with_request_id)
        except Exception:
            # Answer here rather than in Starlette's outer error middleware, which
            # runs after this context is gone and would lose the request id.
            if not response_started:
                structlog.get_logger("purpleshield.errors").exception("unhandled_error")
                body = {
                    "error_code": INTERNAL_ERROR_CODE,
                    "message": INTERNAL_ERROR_MESSAGE,
                    "request_id": request_id,
                }
                await JSONResponse(body, status_code=500)(scope, receive, send_with_request_id)
            raise  # still reported by the server; it sees the response already sent
        finally:
            structlog.contextvars.unbind_contextvars("request_id")
            _client_ip.reset(ip_token)
            _request_id.reset(rid_token)
