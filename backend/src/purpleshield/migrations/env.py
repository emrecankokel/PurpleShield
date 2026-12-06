"""Alembic environment. Migrations ship inside the package (``purpleshield:migrations``)
so the runtime image can apply them without the source tree."""

from alembic import context
from sqlalchemy import Connection, create_engine, pool

from purpleshield.core.config import get_settings
from purpleshield.core.models import SCHEMAS
from purpleshield.models import Base

config = context.config
target_metadata = Base.metadata


def _include_name(name: str | None, type_: str, _parent_names: object) -> bool:
    # Only our schemas; the default schema holds nothing but alembic_version.
    if type_ == "schema":
        return name in SCHEMAS
    return True


def _url() -> str:
    url = config.get_main_option("sqlalchemy.url")
    if url:
        return url
    configured = get_settings().database_url
    if configured is None:
        raise RuntimeError("PS_DATABASE_URL is not set")
    return configured.get_secret_value()


def _configure(**kwargs: object) -> None:
    context.configure(
        target_metadata=target_metadata,
        include_schemas=True,
        include_name=_include_name,
        compare_type=True,
        **kwargs,  # type: ignore[arg-type]
    )


def _run(connection: Connection) -> None:
    _configure(connection=connection)
    with context.begin_transaction():
        context.run_migrations()


def run_offline() -> None:
    _configure(url=_url(), literal_binds=True, dialect_opts={"paramstyle": "named"})
    with context.begin_transaction():
        context.run_migrations()


def run_online() -> None:
    # Callers (tests, the CLI) may hand over an open connection.
    connection = config.attributes.get("connection")
    if connection is not None:
        _run(connection)
        return
    engine = create_engine(_url(), poolclass=pool.NullPool)
    with engine.connect() as conn:
        _run(conn)


if context.is_offline_mode():
    run_offline()
else:
    run_online()
