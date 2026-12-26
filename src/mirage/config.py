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


def _boolean(name: str, default: bool) -> bool:
    raw_value = os.getenv(name)
    if raw_value is None:
        return default
    normalized = raw_value.strip().casefold()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise ValueError(f"{name} must be a boolean value")


def _database_path() -> str:
    value = os.getenv("MIRAGE_DATABASE_PATH", "data/mirage.sqlite3").strip()
    if not value or value == ":memory:":
        raise ValueError("MIRAGE_DATABASE_PATH must be a persistent database file path")
    return value


@dataclass(frozen=True)
class Settings:
    """Resource, authentication, cookie, and persistent-store configuration."""

    max_upload_bytes: int = 25 * 1024 * 1024
    max_voxels: int = 10_000_000
    max_concurrent_analyses: int = 2
    database_path: str = "data/mirage.sqlite3"
    session_ttl_seconds: int = 8 * 60 * 60
    login_max_attempts: int = 5
    login_window_seconds: int = 15 * 60
    login_lock_seconds: int = 15 * 60
    cookie_secure: bool = False


def load_settings() -> Settings:
    return Settings(
        max_upload_bytes=_positive_int("MIRAGE_MAX_UPLOAD_BYTES", 25 * 1024 * 1024),
        max_voxels=_positive_int("MIRAGE_MAX_VOXELS", 10_000_000),
        max_concurrent_analyses=_positive_int("MIRAGE_MAX_CONCURRENT_ANALYSES", 2),
        database_path=_database_path(),
        session_ttl_seconds=_positive_int("MIRAGE_SESSION_TTL_SECONDS", 8 * 60 * 60),
        login_max_attempts=_positive_int("MIRAGE_LOGIN_MAX_ATTEMPTS", 5),
        login_window_seconds=_positive_int("MIRAGE_LOGIN_WINDOW_SECONDS", 15 * 60),
        login_lock_seconds=_positive_int("MIRAGE_LOGIN_LOCK_SECONDS", 15 * 60),
        cookie_secure=_boolean("MIRAGE_COOKIE_SECURE", False),
    )
