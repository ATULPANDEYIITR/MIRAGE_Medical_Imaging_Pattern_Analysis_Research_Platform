"""Bootstrap the first MIRAGE administrator without exposing passwords in CLI arguments."""

from __future__ import annotations

import argparse
import getpass
import sys

from mirage.config import load_settings
from mirage.security import hash_password, normalize_username, validate_password
from mirage.storage import ResearchStore


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Manage the first MIRAGE administrator account.")
    commands = parser.add_subparsers(dest="command", required=True)
    create_admin = commands.add_parser(
        "create-admin",
        help="Create the first active administrator account.",
    )
    create_admin.add_argument("--username", required=True)
    create_admin.add_argument(
        "--password-stdin",
        action="store_true",
        help="Read the initial password from standard input (useful for controlled automation).",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = build_parser().parse_args(argv)
    try:
        username = normalize_username(arguments.username)
        store = ResearchStore(load_settings().database_path)
        if store.active_admin_count() > 0:
            print(
                "An active administrator already exists. Use an administrator account "
                "to create additional users.",
                file=sys.stderr,
            )
            return 2

        if arguments.password_stdin:
            password = sys.stdin.readline()
            if password.endswith("\n"):
                password = password[:-1]
            if password.endswith("\r"):
                password = password[:-1]
        else:
            password = getpass.getpass("Initial administrator password: ")
            confirmation = getpass.getpass("Confirm password: ")
            if password != confirmation:
                print("Passwords do not match.", file=sys.stderr)
                return 2

        validate_password(password)
        user = store.create_user(username, hash_password(password), "admin")
        store.record_audit_event(
            str(user["id"]),
            "administrator_bootstrapped",
            "user",
            str(user["id"]),
            details={"role": "admin"},
        )
    except (OSError, ValueError) as exc:
        print(f"Administrator setup failed: {exc}", file=sys.stderr)
        return 1

    print(f"Administrator account created: {user['username']}")
    print("Sign in at the MIRAGE workspace URL. Store the password in an approved password manager.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
