import pytest
from alembic import command
from sqlalchemy import Engine, func, select, text

from conftest import upgrade
from purpleshield.cli import alembic_config
from purpleshield.modules.auth.models import RoleRecord

pytestmark = pytest.mark.integration


def test_models_and_migrations_agree(migrated_engine: Engine) -> None:
    """Fails when a model changes without a migration (`alembic check`)."""
    config = alembic_config()
    with migrated_engine.connect() as conn:
        config.attributes["connection"] = conn
        command.check(config)


def test_migrations_downgrade_and_upgrade_cleanly(migrated_engine: Engine) -> None:
    config = alembic_config()
    with migrated_engine.begin() as conn:
        config.attributes["connection"] = conn
        command.downgrade(config, "base")
        assert conn.scalar(text("SELECT to_regnamespace('core')")) is None

    upgrade(migrated_engine)

    with migrated_engine.connect() as conn:
        assert conn.scalar(select(func.count()).select_from(RoleRecord)) == 5
