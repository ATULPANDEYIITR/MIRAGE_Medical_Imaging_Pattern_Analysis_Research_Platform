"""Runtime configuration for the MIRAGE research API."""

import os
from dataclasses import dataclass


def _positive_int(name: str, default: int) -> int:
    raw_value = os.getenv(name)
    if raw_value is None:
        return default
    try:
        value = int(raw_value)
    except ValueError as exc:
        raise ValueError(f"{name} must be a positive integer") from exc
    if value <= 0:
        raise ValueError(f"{name} must be a positive integer")
    return value


def _database_path() -> str:
    value = os.getenv("MIRAGE_DATABASE_PATH", "data/mirage.sqlite3").strip()
    if not value or value == ":memory:":
        raise ValueError("MIRAGE_DATABASE_PATH must be a persistent database file path")
    return value


@dataclass(frozen=True)
class Settings:
    """Resource limits and persistent store configuration."""

    max_upload_bytes: int = 25 * 1024 * 1024
    max_voxels: int = 10_000_000
    max_concurrent_analyses: int = 2
    database_path: str = "data/mirage.sqlite3"


def load_settings() -> Settings:
    return Settings(
        max_upload_bytes=_positive_int("MIRAGE_MAX_UPLOAD_BYTES", 25 * 1024 * 1024),
        max_voxels=_positive_int("MIRAGE_MAX_VOXELS", 10_000_000),
        max_concurrent_analyses=_positive_int("MIRAGE_MAX_CONCURRENT_ANALYSES", 2),
        database_path=_database_path(),
    )
