"""SQLite persistence for research metadata and derived image-analysis results.

Uploaded source images and patient-identifying DICOM attributes are never stored here.
"""

from __future__ import annotations

import json
import os
import sqlite3
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


class UnsupportedDatabaseSchema(RuntimeError):
    """Raised when the database was created by a newer MIRAGE schema."""


class ResearchStore:
    """Small transactional repository using one short-lived SQLite connection per call."""

    SCHEMA_VERSION = 1

    def __init__(self, database_path: str | Path) -> None:
        self.database_path = str(Path(database_path).expanduser())
        if self.database_path == ":memory:":
            raise ValueError("MIRAGE_DATABASE_PATH must point to a persistent database file.")
        database_file = Path(self.database_path)
        database_file.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        if os.name != "nt":
            descriptor = os.open(
                self.database_path,
                os.O_CREAT | os.O_RDWR,
                0o600,
            )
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
            connection.execute(f"PRAGMA user_version = {self.SCHEMA_VERSION}")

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
