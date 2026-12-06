"""Operator commands: ``purpleshield <command>``.

purpleshield migrate                      apply database migrations
purpleshield create-admin USER EMAIL      first administrator (password prompted)
purpleshield create-user USER EMAIL -r R  any user; repeat -r for more roles
purpleshield openapi [-o FILE]            write the OpenAPI schema
"""

import argparse
import getpass
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from alembic import command
from alembic.config import Config
from pydantic import ValidationError

from purpleshield.core.db import get_session_factory
from purpleshield.core.errors import Conflict
from purpleshield.core.logging import configure_logging
from purpleshield.core.rbac import Role


def alembic_config() -> Config:
    config = Config()
    config.set_main_option("script_location", "purpleshield:migrations")
    return config


def _migrate(args: argparse.Namespace) -> int:
    command.upgrade(alembic_config(), args.revision)
    return 0


def _read_password(from_stdin: bool) -> str:
    if from_stdin:
        return sys.stdin.readline().rstrip("\r\n")
    first = getpass.getpass("Password: ")
    if getpass.getpass("Repeat password: ") != first:
        raise SystemExit("Passwords do not match.")
    return first


def _create_user(args: argparse.Namespace, roles: Sequence[Role]) -> int:
    # Imported here so `migrate` and `openapi` do not pay for the feature modules.
    from purpleshield.modules.users import service
    from purpleshield.modules.users.schemas import UserCreate

    try:
        data = UserCreate(
            username=args.username,
            email=args.email,
            password=_read_password(args.password_stdin),
            roles=list(roles),
        )
    except ValidationError as exc:
        for err in exc.errors():  # never echo the input: it may be the password
            field = ".".join(str(part) for part in err["loc"])
            print(f"{field}: {err['msg']}", file=sys.stderr)
        return 2

    with get_session_factory()() as session:
        try:
            user = service.create_user(
                session,
                username=data.username,
                email=str(data.email),
                password=data.password,
                roles=data.roles,
                actor=None,
            )
        except Conflict as exc:
            print(exc.message, file=sys.stderr)
            return 1
        print(f"Created {user.username} with roles: {', '.join(sorted(user.roles))}")
    return 0


def _openapi(args: argparse.Namespace) -> int:
    from purpleshield.main import create_app

    text = json.dumps(create_app().openapi(), indent=2, ensure_ascii=False) + "\n"
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="purpleshield", description="PurpleShield operator CLI")
    commands = parser.add_subparsers(dest="command", required=True)

    migrate = commands.add_parser("migrate", help="apply database migrations")
    migrate.add_argument("revision", nargs="?", default="head")
    migrate.set_defaults(handler=_migrate)

    for name, help_text in (
        ("create-admin", "create an administrator"),
        ("create-user", "create a user with the given roles"),
    ):
        sub = commands.add_parser(name, help=help_text)
        sub.add_argument("username")
        sub.add_argument("email")
        sub.add_argument(
            "--password-stdin",
            action="store_true",
            help="read the password from the first line of stdin (for scripts)",
        )
        if name == "create-admin":
            sub.set_defaults(handler=lambda a: _create_user(a, [Role.ADMIN]))
        else:
            sub.add_argument(
                "-r",
                "--role",
                dest="roles",
                action="append",
                required=True,
                choices=[r.value for r in Role],
            )
            sub.set_defaults(handler=lambda a: _create_user(a, [Role(r) for r in a.roles]))

    openapi = commands.add_parser("openapi", help="write the OpenAPI schema as JSON")
    openapi.add_argument("-o", "--output", help="file to write (default: stdout)")
    openapi.set_defaults(handler=_openapi)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    configure_logging()
    code: int = args.handler(args)
    return code


if __name__ == "__main__":
    sys.exit(main())
