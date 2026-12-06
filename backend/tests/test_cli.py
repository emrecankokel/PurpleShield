import io
import json
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from purpleshield.cli import main
from purpleshield.modules.auth.models import User


def test_openapi_command_writes_the_schema(tmp_path: Path) -> None:
    target = tmp_path / "openapi.json"

    assert main(["openapi", "-o", str(target)]) == 0

    schema = json.loads(target.read_text(encoding="utf-8"))
    assert schema["info"]["title"] == "PurpleShield API"
    assert "/api/v1/assets" in schema["paths"]


@pytest.mark.integration
def test_create_admin_reads_the_password_from_stdin(
    db: Session, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO("a-long-enough-password\n"))

    code = main(["create-admin", "Boss", "boss@example.com", "--password-stdin"])

    assert code == 0
    assert "boss" in capsys.readouterr().out
    user = db.scalar(select(User).where(User.username == "boss"))
    assert user is not None
    assert user.roles == ["admin"]


@pytest.mark.integration
def test_create_user_rejects_a_weak_password_without_echoing_it(
    db: Session, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO("tiny\n"))

    code = main(["create-user", "weak", "weak@example.com", "-r", "viewer", "--password-stdin"])

    assert code == 2
    err = capsys.readouterr().err
    assert "password" in err
    assert "tiny" not in err
    assert db.scalar(select(User).where(User.username == "weak")) is None
