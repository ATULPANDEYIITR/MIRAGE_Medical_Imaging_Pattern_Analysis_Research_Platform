"""SQLite persistence for MIRAGE research records, accounts, sessions, and audit events."""

from __future__ import annotations

import json
import os
import sqlite3
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _after_seconds(seconds: int) -> str:
    return (datetime.now(UTC) + timedelta(seconds=seconds)).isoformat(timespec="seconds")


class UnsupportedDatabaseSchema(RuntimeError):
    """Raised when the database was created by a newer MIRAGE schema."""


class LastAdministratorError(ValueError):
    """Raised when an operation would remove the last active administrator."""


class ResearchStore:
    """Transactional SQLite repository with forward-only schema migrations."""

    SCHEMA_VERSION = 2

    def __init__(self, database_path: str | Path) -> None:
        self.database_path = str(Path(database_path).expanduser())
        if self.database_path == ":memory:":
            raise ValueError("MIRAGE_DATABASE_PATH must point to a persistent database file.")
        database_file = Path(self.database_path)
        database_file.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if os.name != "nt":
            descriptor = os.open(self.database_path, os.O_CREAT | os.O_RDWR, 0o600)
            os.close(descriptor)
            os.chmod(self.database_path, 0o600)
        self._initialize()

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        connection = sqlite3.connect(self.database_path, timeout=5.0)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 5000")
        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def _initialize(self) -> None:
        with self._connection() as connection:
            connection.execute("PRAGMA journal_mode = WAL")
            version = int(connection.execute("PRAGMA user_version").fetchone()[0])
            if version > self.SCHEMA_VERSION:
                raise UnsupportedDatabaseSchema(
                    "The MIRAGE database schema is newer than this application supports."
                )
            if version == self.SCHEMA_VERSION:
                return

            connection.execute("BEGIN IMMEDIATE")
            if version == 0:
                connection.execute(
                    """
                    CREATE TABLE studies (
                        id TEXT PRIMARY KEY,
                        name TEXT NOT NULL CHECK(length(name) BETWEEN 1 AND 120),
                        description TEXT NOT NULL DEFAULT '',
                        status TEXT NOT NULL DEFAULT 'active'
                            CHECK(status IN ('active', 'archived')),
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    )
                    """
                )
                connection.execute(
                    """
                    CREATE TABLE analyses (
                        id TEXT PRIMARY KEY,
                        study_id TEXT REFERENCES studies(id) ON DELETE SET NULL,
                        image_format TEXT NOT NULL,
                        modality TEXT,
                        features_json TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    )
                    """
                )
                connection.execute(
                    "CREATE INDEX idx_analyses_study_created "
                    "ON analyses(study_id, created_at DESC)"
                )
                connection.execute(
                    "CREATE INDEX idx_analyses_created ON analyses(created_at DESC)"
                )
                connection.execute("PRAGMA user_version = 1")
                version = 1

            if version == 1:
                connection.execute(
                    """
                    CREATE TABLE users (
                        id TEXT PRIMARY KEY,
                        username TEXT NOT NULL UNIQUE COLLATE NOCASE,
                        password_hash TEXT NOT NULL,
                        role TEXT NOT NULL
                            CHECK(role IN ('admin', 'researcher', 'viewer')),
                        is_active INTEGER NOT NULL DEFAULT 1
                            CHECK(is_active IN (0, 1)),
                        created_at TEXT NOT NULL,
                        updated_at TEXT NOT NULL
                    )
                    """
                )
                connection.execute(
                    """
                    CREATE TABLE sessions (
                        id TEXT PRIMARY KEY,
                        user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                        token_hash TEXT NOT NULL UNIQUE,
                        csrf_hash TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        expires_at TEXT NOT NULL,
                        revoked_at TEXT
                    )
                    """
                )
                connection.execute(
                    "CREATE INDEX idx_sessions_user ON sessions(user_id, expires_at)"
                )
                connection.execute(
                    "CREATE INDEX idx_sessions_expiry ON sessions(expires_at)"
                )
                connection.execute(
                    """
                    CREATE TABLE auth_events (
                        id TEXT PRIMARY KEY,
                        actor_user_id TEXT REFERENCES users(id) ON DELETE SET NULL,
                        action TEXT NOT NULL,
                        resource_type TEXT NOT NULL,
                        resource_id TEXT,
                        request_id TEXT,
                        details_json TEXT NOT NULL DEFAULT '{}',
                        created_at TEXT NOT NULL
                    )
                    """
                )
                connection.execute(
                    "CREATE INDEX idx_auth_events_created ON auth_events(created_at DESC)"
                )
                connection.execute(
                    """
                    CREATE TABLE login_attempts (
                        username_hash TEXT PRIMARY KEY,
                        attempts INTEGER NOT NULL,
                        window_started_at INTEGER NOT NULL,
                        locked_until INTEGER NOT NULL DEFAULT 0
                    )
                    """
                )
                connection.execute("PRAGMA user_version = 2")

    @staticmethod
    def _study_record(row: sqlite3.Row | None) -> dict[str, object] | None:
        return dict(row) if row is not None else None

    @staticmethod
    def _analysis_record(row: sqlite3.Row | None) -> dict[str, object] | None:
        if row is None:
            return None
        record = dict(row)
        record["features"] = json.loads(record.pop("features_json"))
        return record

    @staticmethod
    def _user_record(row: sqlite3.Row | None) -> dict[str, object] | None:
        if row is None:
            return None
        return {
            "id": row["id"],
            "username": row["username"],
            "role": row["role"],
            "is_active": bool(row["is_active"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def health_check(self) -> bool:
        with self._connection() as connection:
            return int(connection.execute("SELECT 1").fetchone()[0]) == 1

    def create_study(self, name: str, description: str = "") -> dict[str, object]:
        cleaned_name = name.strip()
        cleaned_description = description.strip()
        if not cleaned_name or len(cleaned_name) > 120:
            raise ValueError("Study name must contain 1 to 120 characters.")
        if len(cleaned_description) > 500:
            raise ValueError("Study description must be 500 characters or fewer.")
        study_id = str(uuid.uuid4())
        timestamp = _now()
        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO studies(id, name, description, status, created_at, updated_at)
                VALUES (?, ?, ?, 'active', ?, ?)
                """,
                (study_id, cleaned_name, cleaned_description, timestamp, timestamp),
            )
        return self.get_study(study_id)  # type: ignore[return-value]

    def get_study(self, study_id: str) -> dict[str, object] | None:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT id, name, description, status, created_at, updated_at "
                "FROM studies WHERE id = ?",
                (study_id,),
            ).fetchone()
        return self._study_record(row)

    def list_studies(
        self,
        *,
        status: str | None = None,
        query: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[dict[str, object]], int]:
        filters: list[str] = []
        parameters: list[object] = []
        if status is not None:
            filters.append("status = ?")
            parameters.append(status)
        if query:
            filters.append("(name LIKE ? OR description LIKE ?)")
            pattern = f"%{query.strip()}%"
            parameters.extend((pattern, pattern))
        where_clause = f" WHERE {' AND '.join(filters)}" if filters else ""
        with self._connection() as connection:
            total = int(
                connection.execute(
                    f"SELECT COUNT(*) FROM studies{where_clause}", parameters
                ).fetchone()[0]
            )
            rows = connection.execute(
                "SELECT id, name, description, status, created_at, updated_at "
                f"FROM studies{where_clause} ORDER BY updated_at DESC LIMIT ? OFFSET ?",
                [*parameters, limit, offset],
            ).fetchall()
        return [dict(row) for row in rows], total

    def set_study_status(self, study_id: str, status: str) -> dict[str, object] | None:
        if status not in {"active", "archived"}:
            raise ValueError("Study status must be active or archived.")
        with self._connection() as connection:
            result = connection.execute(
                "UPDATE studies SET status = ?, updated_at = ? WHERE id = ?",
                (status, _now(), study_id),
            )
            if result.rowcount == 0:
                return None
        return self.get_study(study_id)

    def save_analysis(
        self,
        analysis_id: str,
        study_id: str | None,
        image_format: str,
        modality: str | None,
        features: dict[str, object],
    ) -> dict[str, object]:
        created_at = _now()
        encoded_features = json.dumps(
            features, ensure_ascii=True, allow_nan=False, separators=(",", ":")
        )
        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO analyses(
                    id, study_id, image_format, modality, features_json, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    analysis_id,
                    study_id,
                    image_format,
                    modality,
                    encoded_features,
                    created_at,
                ),
            )
        return self.get_analysis(analysis_id)  # type: ignore[return-value]

    def get_analysis(self, analysis_id: str) -> dict[str, object] | None:
        with self._connection() as connection:
            row = connection.execute(
                """
                SELECT a.id, a.study_id, s.name AS study_name, a.image_format,
                       a.modality, a.features_json, a.created_at
                FROM analyses AS a
                LEFT JOIN studies AS s ON s.id = a.study_id
                WHERE a.id = ?
                """,
                (analysis_id,),
            ).fetchone()
        return self._analysis_record(row)

    def list_analyses(
        self,
        *,
        study_id: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[dict[str, object]], int]:
        where_clause = " WHERE a.study_id = ?" if study_id is not None else ""
        parameters: list[object] = [study_id] if study_id is not None else []
        with self._connection() as connection:
            total = int(
                connection.execute(
                    f"SELECT COUNT(*) FROM analyses AS a{where_clause}", parameters
                ).fetchone()[0]
            )
            rows = connection.execute(
                """
                SELECT a.id, a.study_id, s.name AS study_name, a.image_format,
                       a.modality, a.features_json, a.created_at
                FROM analyses AS a
                LEFT JOIN studies AS s ON s.id = a.study_id
                """
                + where_clause
                + " ORDER BY a.created_at DESC LIMIT ? OFFSET ?",
                [*parameters, limit, offset],
            ).fetchall()
        return [self._analysis_record(row) for row in rows], total  # type: ignore[misc]

    def dashboard_summary(self) -> dict[str, object]:
        with self._connection() as connection:
            study_counts = connection.execute(
                "SELECT status, COUNT(*) AS count FROM studies GROUP BY status"
            ).fetchall()
            analysis_count = int(
                connection.execute("SELECT COUNT(*) FROM analyses").fetchone()[0]
            )
            latest = connection.execute(
                "SELECT created_at FROM analyses ORDER BY created_at DESC LIMIT 1"
            ).fetchone()
        counts = {row["status"]: int(row["count"]) for row in study_counts}
        return {
            "active_studies": counts.get("active", 0),
            "archived_studies": counts.get("archived", 0),
            "total_analyses": analysis_count,
            "latest_analysis_at": latest["created_at"] if latest else None,
        }

    def user_count(self) -> int:
        with self._connection() as connection:
            return int(connection.execute("SELECT COUNT(*) FROM users").fetchone()[0])

    def active_admin_count(self) -> int:
        with self._connection() as connection:
            return int(
                connection.execute(
                    "SELECT COUNT(*) FROM users WHERE role = 'admin' AND is_active = 1"
                ).fetchone()[0]
            )

    def create_first_admin(self, username: str, password_hash: str) -> dict[str, object]:
        """Atomically bootstrap the first active administrator account."""
        user_id = str(uuid.uuid4())
        timestamp = _now()
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            existing = int(
                connection.execute(
                    "SELECT COUNT(*) FROM users WHERE role = 'admin' AND is_active = 1"
                ).fetchone()[0]
            )
            if existing:
                raise ValueError("An active administrator already exists.")
            connection.execute(
                """
                INSERT INTO users(
                    id, username, password_hash, role, is_active, created_at, updated_at
                )
                VALUES (?, ?, ?, 'admin', 1, ?, ?)
                """,
                (user_id, username.casefold(), password_hash, timestamp, timestamp),
            )
            row = connection.execute(
                "SELECT id, username, role, is_active, created_at, updated_at "
                "FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
        return self._user_record(row)  # type: ignore[return-value]

    def create_user(
        self, username: str, password_hash: str, role: str = "researcher"
    ) -> dict[str, object]:
        if role not in {"admin", "researcher", "viewer"}:
            raise ValueError("Role must be admin, researcher, or viewer.")
        user_id = str(uuid.uuid4())
        timestamp = _now()
        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO users(
                    id, username, password_hash, role, is_active, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, 1, ?, ?)
                """,
                (user_id, username.casefold(), password_hash, role, timestamp, timestamp),
            )
            row = connection.execute(
                "SELECT id, username, role, is_active, created_at, updated_at "
                "FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
        return self._user_record(row)  # type: ignore[return-value]

    def get_user(self, user_id: str) -> dict[str, object] | None:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT id, username, role, is_active, created_at, updated_at "
                "FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
        return self._user_record(row)

    def get_user_by_username(self, username: str) -> dict[str, object] | None:
        with self._connection() as connection:
            row = connection.execute(
                "SELECT id, username, password_hash, role, is_active, created_at, updated_at "
                "FROM users WHERE username = ? COLLATE NOCASE",
                (username.casefold(),),
            ).fetchone()
        if row is None:
            return None
        record = self._user_record(row)
        record["password_hash"] = row["password_hash"]
        return record

    def list_users(self, limit: int = 100, offset: int = 0) -> tuple[list[dict[str, object]], int]:
        with self._connection() as connection:
            total = int(connection.execute("SELECT COUNT(*) FROM users").fetchone()[0])
            rows = connection.execute(
                """
                SELECT id, username, role, is_active, created_at, updated_at
                FROM users ORDER BY username COLLATE NOCASE LIMIT ? OFFSET ?
                """,
                (limit, offset),
            ).fetchall()
        return [self._user_record(row) for row in rows], total  # type: ignore[misc]

    def update_user(
        self,
        user_id: str,
        *,
        role: str | None = None,
        is_active: bool | None = None,
    ) -> dict[str, object] | None:
        if role is not None and role not in {"admin", "researcher", "viewer"}:
            raise ValueError("Role must be admin, researcher, or viewer.")
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            current = connection.execute(
                "SELECT role, is_active FROM users WHERE id = ?", (user_id,)
            ).fetchone()
            if current is None:
                return None
            new_role = role if role is not None else current["role"]
            new_active = int(is_active) if is_active is not None else int(current["is_active"])
            if current["role"] == "admin" and current["is_active"] and (
                new_role != "admin" or not new_active
            ):
                admins = int(
                    connection.execute(
                        "SELECT COUNT(*) FROM users WHERE role = 'admin' AND is_active = 1"
                    ).fetchone()[0]
                )
                if admins <= 1:
                    raise LastAdministratorError(
                        "The last active administrator cannot be demoted or disabled."
                    )
            connection.execute(
                "UPDATE users SET role = ?, is_active = ?, updated_at = ? WHERE id = ?",
                (new_role, new_active, _now(), user_id),
            )
            row = connection.execute(
                "SELECT id, username, role, is_active, created_at, updated_at "
                "FROM users WHERE id = ?",
                (user_id,),
            ).fetchone()
        return self._user_record(row)

    def update_password(self, user_id: str, password_hash: str) -> None:
        with self._connection() as connection:
            connection.execute(
                "UPDATE users SET password_hash = ?, updated_at = ? WHERE id = ?",
                (password_hash, _now(), user_id),
            )
            connection.execute(
                "UPDATE sessions SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL",
                (_now(), user_id),
            )

    def create_session(
        self,
        user_id: str,
        token_hash: str,
        csrf_hash: str,
        ttl_seconds: int,
    ) -> dict[str, object]:
        session_id = str(uuid.uuid4())
        created_at = _now()
        expires_at = _after_seconds(ttl_seconds)
        with self._connection() as connection:
            connection.execute("DELETE FROM sessions WHERE expires_at <= ?", (created_at,))
            connection.execute(
                """
                INSERT INTO sessions(id, user_id, token_hash, csrf_hash, created_at, expires_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (session_id, user_id, token_hash, csrf_hash, created_at, expires_at),
            )
        return {"id": session_id, "created_at": created_at, "expires_at": expires_at}

    def get_session(self, token_hash: str) -> dict[str, object] | None:
        now = _now()
        with self._connection() as connection:
            row = connection.execute(
                """
                SELECT s.id AS session_id, s.user_id, s.csrf_hash, s.created_at,
                       s.expires_at, u.username, u.role, u.is_active
                FROM sessions AS s
                JOIN users AS u ON u.id = s.user_id
                WHERE s.token_hash = ? AND s.revoked_at IS NULL
                  AND s.expires_at > ? AND u.is_active = 1
                """,
                (token_hash, now),
            ).fetchone()
        return dict(row) if row is not None else None

    def revoke_session(self, token_hash: str) -> None:
        with self._connection() as connection:
            connection.execute(
                "UPDATE sessions SET revoked_at = ? WHERE token_hash = ? AND revoked_at IS NULL",
                (_now(), token_hash),
            )

    def revoke_user_sessions(self, user_id: str) -> None:
        with self._connection() as connection:
            connection.execute(
                "UPDATE sessions SET revoked_at = ? WHERE user_id = ? AND revoked_at IS NULL",
                (_now(), user_id),
            )

    def login_lock_remaining(self, username_hash: str) -> int:
        now = int(time.time())
        with self._connection() as connection:
            row = connection.execute(
                "SELECT locked_until FROM login_attempts WHERE username_hash = ?",
                (username_hash,),
            ).fetchone()
        return max(0, int(row["locked_until"]) - now) if row else 0

    def record_login_failure(
        self,
        username_hash: str,
        *,
        max_attempts: int,
        window_seconds: int,
        lock_seconds: int,
    ) -> bool:
        now = int(time.time())
        with self._connection() as connection:
            connection.execute("BEGIN IMMEDIATE")
            row = connection.execute(
                "SELECT attempts, window_started_at FROM login_attempts WHERE username_hash = ?",
                (username_hash,),
            ).fetchone()
            if row is None or now - int(row["window_started_at"]) > window_seconds:
                attempts = 1
                window_started = now
            else:
                attempts = int(row["attempts"]) + 1
                window_started = int(row["window_started_at"])
            locked_until = now + lock_seconds if attempts >= max_attempts else 0
            connection.execute(
                """
                INSERT INTO login_attempts(username_hash, attempts, window_started_at, locked_until)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(username_hash) DO UPDATE SET
                    attempts = excluded.attempts,
                    window_started_at = excluded.window_started_at,
                    locked_until = excluded.locked_until
                """,
                (username_hash, attempts, window_started, locked_until),
            )
        return locked_until > now

    def clear_login_failures(self, username_hash: str) -> None:
        with self._connection() as connection:
            connection.execute(
                "DELETE FROM login_attempts WHERE username_hash = ?", (username_hash,)
            )

    def record_audit_event(
        self,
        actor_user_id: str | None,
        action: str,
        resource_type: str,
        resource_id: str | None = None,
        request_id: str | None = None,
        details: dict[str, object] | None = None,
    ) -> None:
        with self._connection() as connection:
            connection.execute(
                """
                INSERT INTO auth_events(
                    id, actor_user_id, action, resource_type, resource_id,
                    request_id, details_json, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    str(uuid.uuid4()),
                    actor_user_id,
                    action,
                    resource_type,
                    resource_id,
                    request_id,
                    json.dumps(details or {}, ensure_ascii=True, separators=(",", ":")),
                    _now(),
                ),
            )

    def list_audit_events(
        self, limit: int = 100, offset: int = 0
    ) -> tuple[list[dict[str, object]], int]:
        with self._connection() as connection:
            total = int(connection.execute("SELECT COUNT(*) FROM auth_events").fetchone()[0])
            rows = connection.execute(
                """
                SELECT e.id, e.actor_user_id, u.username AS actor_username,
                       e.action, e.resource_type, e.resource_id, e.request_id,
                       e.details_json, e.created_at
                FROM auth_events AS e
                LEFT JOIN users AS u ON u.id = e.actor_user_id
                ORDER BY e.created_at DESC, e.id DESC LIMIT ? OFFSET ?
                """,
                (limit, offset),
            ).fetchall()
        events = []
        for row in rows:
            record = dict(row)
            record["details"] = json.loads(record.pop("details_json"))
            events.append(record)
        return events, total
