from typing import Any

from purpleshield.core.logging import MASK, mask_sensitive
from purpleshield.core.rbac import ROLE_PERMISSIONS, Permission, Role, permissions_for
from purpleshield.core.security import (
    hash_password,
    hash_token,
    new_token,
    token_matches,
    verify_password,
)


def test_password_hash_round_trip() -> None:
    hashed = hash_password("correct-horse-battery")

    assert hashed.startswith("$argon2id$")
    assert verify_password(hashed, "correct-horse-battery")
    assert not verify_password(hashed, "wrong-horse-battery")


def test_tokens_are_stored_hashed_and_compared_safely() -> None:
    token = new_token()

    assert len(token) >= 40
    assert hash_token(token) != token
    assert token_matches(token, hash_token(token))
    assert not token_matches(new_token(), hash_token(token))


def test_log_masking_hides_secrets_at_any_depth() -> None:
    event: dict[str, Any] = {
        "event": "login",
        "password": "hunter2",
        "headers": {"Authorization": "Bearer abc", "Accept": "json"},
        "items": [{"api_key": "k"}, {"name": "ok"}],
    }

    masked = mask_sensitive(None, "info", event)

    assert masked["password"] == MASK
    assert masked["headers"] == {"Authorization": MASK, "Accept": "json"}
    assert masked["items"] == [{"api_key": MASK}, {"name": "ok"}]
    assert masked["event"] == "login"


def test_every_permission_is_granted_to_some_role() -> None:
    granted = set().union(*ROLE_PERMISSIONS.values())

    assert granted == set(Permission)


def test_viewer_is_read_only() -> None:
    assert permissions_for({Role.VIEWER}) == {Permission.REPORTS_READ}


def test_roles_combine() -> None:
    combined = permissions_for({Role.RED_ANALYST, Role.BLUE_ANALYST})

    assert Permission.SCENARIOS_RUN in combined
    assert Permission.RULES_WRITE in combined
    assert Permission.USERS_MANAGE not in combined
