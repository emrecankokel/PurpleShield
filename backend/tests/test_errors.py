"""The error envelope and request ids, independent of any database."""

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel

from purpleshield.core.error_handlers import register_error_handlers
from purpleshield.core.errors import Conflict
from purpleshield.core.request_context import RequestContextMiddleware


class Secret(BaseModel):
    password: str
    count: int


def _app() -> FastAPI:
    app = FastAPI()
    app.add_middleware(RequestContextMiddleware)
    register_error_handlers(app)

    @app.get("/conflict")
    def conflict() -> None:
        raise Conflict("Already there.", error_code="THING_EXISTS", details={"field": "name"})

    @app.post("/validate")
    def validate(body: Secret) -> None:
        return None

    @app.get("/boom")
    def boom() -> None:
        raise RuntimeError("database password is hunter2")

    return app


def test_app_error_uses_the_envelope() -> None:
    response = TestClient(_app()).get("/conflict")

    assert response.status_code == 409
    body = response.json()
    assert body == {
        "error_code": "THING_EXISTS",
        "message": "Already there.",
        "request_id": response.headers["X-Request-ID"],
        "details": {"field": "name"},
    }


def test_validation_error_never_echoes_the_input() -> None:
    response = TestClient(_app()).post(
        "/validate", json={"password": "s3cret-value", "count": "many"}
    )

    assert response.status_code == 422
    body = response.json()
    assert body["error_code"] == "VALIDATION_ERROR"
    assert body["details"] == [
        {"loc": ["body", "count"], "msg": body["details"][0]["msg"], "type": "int_parsing"}
    ]
    assert "s3cret-value" not in response.text
    assert "many" not in response.text


def test_unknown_route_uses_the_envelope() -> None:
    response = TestClient(_app()).get("/nope")

    assert response.status_code == 404
    assert response.json()["error_code"] == "NOT_FOUND"


def test_unexpected_error_is_a_generic_500_with_the_request_id() -> None:
    client = TestClient(_app(), raise_server_exceptions=False)

    response = client.get("/boom", headers={"X-Request-ID": "trace-12345678"})

    assert response.status_code == 500
    assert response.headers["X-Request-ID"] == "trace-12345678"
    assert response.json() == {
        "error_code": "INTERNAL_ERROR",
        "message": "An unexpected error occurred.",
        "request_id": "trace-12345678",
    }
    assert "hunter2" not in response.text


def test_a_well_formed_request_id_is_kept() -> None:
    response = TestClient(_app()).get("/conflict", headers={"X-Request-ID": "abc-12345678"})

    assert response.headers["X-Request-ID"] == "abc-12345678"


def test_a_malformed_request_id_is_replaced() -> None:
    response = TestClient(_app()).get("/conflict", headers={"X-Request-ID": "<script>"})

    assert response.headers["X-Request-ID"] != "<script>"
    assert len(response.headers["X-Request-ID"]) == 32
