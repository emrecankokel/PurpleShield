"""Every route must declare who may call it, and the declarations are pinned here.

Adding a route without an access marker fails the first test. Changing who can
reach a route fails the second until this table is updated on purpose, so an
access change is always visible in review.
"""

from fastapi.dependencies.models import Dependant
from fastapi.routing import APIRoute, iter_route_contexts

from purpleshield.main import create_app
from purpleshield.modules.auth.deps import AuthenticatedAccess, PublicAccess, RequirePermission

PUBLIC = "public"
SIGNED_IN = "signed-in"

EXPECTED_ACCESS = {
    ("GET", "/api/v1/health/live"): PUBLIC,
    ("GET", "/api/v1/health/ready"): PUBLIC,
    ("POST", "/api/v1/auth/login"): PUBLIC,
    ("POST", "/api/v1/auth/logout"): SIGNED_IN,
    ("GET", "/api/v1/auth/me"): SIGNED_IN,
    ("GET", "/api/v1/users"): "users:manage",
    ("POST", "/api/v1/users"): "users:manage",
    ("PUT", "/api/v1/users/{user_id}/roles"): "users:manage",
    ("PATCH", "/api/v1/users/{user_id}"): "users:manage",
    ("GET", "/api/v1/audit-logs"): "audit:read",
    ("GET", "/api/v1/assets"): "assets:read",
    ("POST", "/api/v1/assets"): "assets:create",
    ("GET", "/api/v1/assets/{asset_id}"): "assets:read",
    ("POST", "/api/v1/assets/{asset_id}/scope-approval"): "assets:approve",
    ("POST", "/api/v1/jobs"): "assessments:run",
    ("GET", "/api/v1/jobs/{job_id}"): "jobs:read",
}


def _access_markers(dependant: Dependant) -> set[str]:
    found: set[str] = set()
    stack = [dependant]
    while stack:
        current = stack.pop()
        call = current.call
        if isinstance(call, PublicAccess):
            found.add(PUBLIC)
        elif isinstance(call, AuthenticatedAccess):
            found.add(SIGNED_IN)
        elif isinstance(call, RequirePermission):
            found.add(call.permission.value)
        stack.extend(current.dependencies)
    return found


def _route_access() -> dict[tuple[str, str], set[str]]:
    # FastAPI includes routers lazily; route contexts carry the effective path and
    # dependencies, including anything added by include_router().
    access: dict[tuple[str, str], set[str]] = {}
    for context in iter_route_contexts(create_app().routes):
        if not isinstance(context.original_route, APIRoute):
            continue  # the OpenAPI document and docs pages
        dependant: Dependant = context.dependant
        for method in context.methods or ():
            access[(method, str(context.path))] = _access_markers(dependant)
    assert access, "no API routes found: the route walk is broken"
    return access


def test_every_route_declares_exactly_one_access_rule() -> None:
    undeclared = sorted(key for key, markers in _route_access().items() if not markers)
    ambiguous = sorted(key for key, markers in _route_access().items() if len(markers) > 1)

    assert undeclared == [], f"routes without an access marker: {undeclared}"
    assert ambiguous == [], f"routes with conflicting access markers: {ambiguous}"


def test_route_access_matches_the_reviewed_table() -> None:
    actual = {key: next(iter(markers)) for key, markers in _route_access().items() if markers}

    assert actual == EXPECTED_ACCESS
