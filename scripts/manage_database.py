"""Create or restore a consistent SQLite snapshot using SQLite's backup API."""

from __future__ import annotations

import argparse
import os
import sqlite3
import sys
from pathlib import Path


def copy_database(
    source: str | Path,
    destination: str | Path,
    *,
    overwrite: bool = False,
) -> Path:
    source_path = Path(source).expanduser().resolve()
    destination_path = Path(destination).expanduser().resolve()

    if source_path == destination_path:
        raise ValueError("Source and destination database paths must be different.")
    if not source_path.is_file():
        raise FileNotFoundError(f"Source database does not exist: {source_path}")
    if destination_path.exists() and not overwrite:
        raise FileExistsError(
            f"Destination already exists: {destination_path}. Use --overwrite to replace it."
        )

    destination_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = destination_path.with_name(destination_path.name + ".tmp")
    temporary_path.unlink(missing_ok=True)
    source_uri = source_path.as_uri() + "?mode=ro"
    source_connection = sqlite3.connect(source_uri, uri=True, timeout=5.0)
    destination_connection = sqlite3.connect(temporary_path, timeout=5.0)

    try:
        source_connection.backup(destination_connection)
        integrity = destination_connection.execute("PRAGMA integrity_check").fetchone()
        if integrity is None or integrity[0] != "ok":
            raise sqlite3.DatabaseError("The copied database failed its integrity check.")
        destination_connection.commit()
    except Exception:
        destination_connection.close()
        source_connection.close()
        temporary_path.unlink(missing_ok=True)
        raise
    else:
        destination_connection.close()
        source_connection.close()

    if destination_path.exists():
        Path(str(destination_path) + "-wal").unlink(missing_ok=True)
        Path(str(destination_path) + "-shm").unlink(missing_ok=True)
    if os.name != "nt":
        os.chmod(temporary_path, 0o600)
    os.replace(temporary_path, destination_path)
    return destination_path


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Create or restore a verified MIRAGE SQLite database snapshot."
    )
    parser.add_argument("operation", choices=("backup", "restore"))
    parser.add_argument("--source", required=True, help="Existing SQLite database file.")
    parser.add_argument("--destination", required=True, help="Database file to create or replace.")
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Allow replacement of an existing destination database.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    arguments = build_parser().parse_args(argv)
    if arguments.operation == "restore" and not arguments.overwrite:
        print("Restore requires --overwrite so replacement is explicit.", file=sys.stderr)
        return 2
    try:
        destination = copy_database(
            arguments.source,
            arguments.destination,
            overwrite=arguments.overwrite,
        )
    except (OSError, sqlite3.Error, ValueError) as exc:
        print(f"Database operation failed: {exc}", file=sys.stderr)
        return 1
    print(f"Verified database {arguments.operation} written to {destination}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
