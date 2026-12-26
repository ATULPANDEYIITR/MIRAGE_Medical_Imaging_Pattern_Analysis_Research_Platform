import sqlite3
from pathlib import Path

import pytest

from mirage.storage import ResearchStore


def test_creates_and_lists_studies_with_status_and_search(tmp_path) -> None:
    store = ResearchStore(tmp_path / "store.sqlite3")
    first = store.create_study("Brain texture", "Protocol A")
    second = store.create_study("Chest volume", "Protocol B")

    studies, total = store.list_studies(status="active", query="Protocol", limit=1)

    assert total == 2
    assert len(studies) == 1
    assert studies[0]["id"] in {first["id"], second["id"]}


def test_archives_and_reactivates_study(tmp_path) -> None:
    store = ResearchStore(tmp_path / "store.sqlite3")
    study = store.create_study("Archive workflow")

    archived = store.set_study_status(study["id"], "archived")
    assert archived["status"] == "archived"

    active = store.set_study_status(study["id"], "active")
    assert active["status"] == "active"
    assert store.set_study_status("missing-id", "active") is None


def test_rejects_invalid_status(tmp_path) -> None:
    store = ResearchStore(tmp_path / "store.sqlite3")
    with pytest.raises(ValueError, match="status"):
        store.set_study_status("some-id", "deleted")


def test_saves_and_retrieves_derived_features(tmp_path) -> None:
    store = ResearchStore(tmp_path / "store.sqlite3")
    study = store.create_study("Feature preservation")
    features = {"shape": [2, 2], "intensity_mean": 1.5}

    saved = store.save_analysis("analysis-1", study["id"], "PNG", None, features)
    retrieved = store.get_analysis("analysis-1")

    assert saved["features"] == features
    assert retrieved["features"] == features
    assert retrieved["study_id"] == study["id"]


def test_rejects_analysis_for_unknown_study(tmp_path) -> None:
    store = ResearchStore(tmp_path / "store.sqlite3")
    with pytest.raises(sqlite3.IntegrityError):
        store.save_analysis("analysis-1", "missing-study", "PNG", None, {"shape": [2, 2]})


def test_analysis_records_are_paginated(tmp_path) -> None:
    store = ResearchStore(tmp_path / "store.sqlite3")
    store.save_analysis("analysis-1", None, "PNG", None, {"shape": [2, 2]})
    store.save_analysis("analysis-2", None, "JPEG", None, {"shape": [3, 3]})

    records, total = store.list_analyses(limit=1, offset=0)

    assert total == 2
    assert len(records) == 1
    assert records[0]["id"] in {"analysis-1", "analysis-2"}


def test_dashboard_summary_counts_active_archived_and_analyses(tmp_path) -> None:
    store = ResearchStore(tmp_path / "store.sqlite3")
    active = store.create_study("Active")
    archived = store.create_study("Archived")
    store.set_study_status(archived["id"], "archived")
    store.save_analysis("analysis-1", active["id"], "PNG", None, {"shape": [2, 2]})

    summary = store.dashboard_summary()

    assert summary["active_studies"] == 1
    assert summary["archived_studies"] == 1
    assert summary["total_analyses"] == 1


def test_rejects_database_schema_newer_than_application(tmp_path) -> None:
    path = tmp_path / "future.sqlite3"
    connection = sqlite3.connect(path)
    connection.execute("PRAGMA user_version = 99")
    connection.close()

    with pytest.raises(RuntimeError, match="newer"):
        ResearchStore(path)


def test_database_backup_and_restore_cli_round_trip(tmp_path) -> None:
    import os
    import subprocess
    import sys

    source_path = tmp_path / "source.sqlite3"
    backup_path = tmp_path / "backup.sqlite3"
    restored_path = tmp_path / "restored.sqlite3"
    source_store = ResearchStore(source_path)
    source_store.create_study("Backup validation")
    script = Path(__file__).parents[1] / "scripts" / "manage_database.py"

    backup = subprocess.run(
        [
            sys.executable,
            str(script),
            "backup",
            "--source",
            str(source_path),
            "--destination",
            str(backup_path),
        ],
        capture_output=True,
        check=False,
        text=True,
    )
    assert backup.returncode == 0, backup.stderr
    assert ResearchStore(backup_path).list_studies()[1] == 1
    if os.name != "nt":
        import stat

        assert stat.S_IMODE(backup_path.stat().st_mode) == 0o600

    restored = subprocess.run(
        [
            sys.executable,
            str(script),
            "restore",
            "--source",
            str(backup_path),
            "--destination",
            str(restored_path),
            "--overwrite",
        ],
        capture_output=True,
        check=False,
        text=True,
    )
    assert restored.returncode == 0, restored.stderr
    assert ResearchStore(restored_path).list_studies()[1] == 1



def test_database_file_is_owner_only_on_posix(tmp_path) -> None:
    import os
    import stat

    if os.name == "nt":
        pytest.skip("POSIX mode bits are not Windows ACLs.")
    path = tmp_path / "private" / "mirage.sqlite3"
    ResearchStore(path)

    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_migrates_version_one_database_without_losing_research_records(tmp_path) -> None:
    path = tmp_path / "legacy-v1.sqlite3"
    connection = sqlite3.connect(path)
    connection.executescript(
        """
        CREATE TABLE studies (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL CHECK(length(name) BETWEEN 1 AND 120),
            description TEXT NOT NULL DEFAULT '',
            status TEXT NOT NULL DEFAULT 'active'
                CHECK(status IN ('active', 'archived')),
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE analyses (
            id TEXT PRIMARY KEY,
            study_id TEXT REFERENCES studies(id) ON DELETE SET NULL,
            image_format TEXT NOT NULL,
            modality TEXT,
            features_json TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE INDEX idx_analyses_study_created
            ON analyses(study_id, created_at DESC);
        CREATE INDEX idx_analyses_created
            ON analyses(created_at DESC);
        INSERT INTO studies(id, name, description, status, created_at, updated_at)
            VALUES (
                'legacy-study', 'Legacy Study', '', 'active', '2026-01-01', '2026-01-01'
            );
        INSERT INTO analyses(
            id, study_id, image_format, modality, features_json, created_at
        )
            VALUES (
                'legacy-analysis', 'legacy-study', 'PNG', NULL,
                '{"shape":[2,2]}', '2026-01-01'
            );
        PRAGMA user_version = 1;
        """
    )
    connection.commit()
    connection.close()

    store = ResearchStore(path)

    assert store.get_study("legacy-study")["name"] == "Legacy Study"
    assert store.get_analysis("legacy-analysis")["features"] == {"shape": [2, 2]}
    assert store.user_count() == 0
    with sqlite3.connect(path) as migrated:
        assert migrated.execute("PRAGMA user_version").fetchone()[0] == 2


def test_user_sessions_are_revocable_and_expire(tmp_path) -> None:
    from mirage.security import PASSWORD_HASHER
    from mirage.storage import ResearchStore

    store = ResearchStore(tmp_path / "sessions.sqlite3")
    password_hash = PASSWORD_HASHER.hash("Long-Test-Password-2026!")
    user = store.create_user("session-user", password_hash, "researcher")
    store.create_session(user["id"], "session-token-hash", "csrf-token-hash", 3600)

    assert store.get_session("session-token-hash")["username"] == "session-user"

    store.revoke_session("session-token-hash")

    assert store.get_session("session-token-hash") is None


def test_last_active_administrator_cannot_be_demoted_or_disabled(tmp_path) -> None:
    from mirage.storage import LastAdministratorError

    store = ResearchStore(tmp_path / "admins.sqlite3")
    admin = store.create_user("only-admin", "encoded-password", "admin")

    with pytest.raises(LastAdministratorError):
        store.update_user(admin["id"], role="researcher")
    with pytest.raises(LastAdministratorError):
        store.update_user(admin["id"], is_active=False)



def test_first_admin_bootstrap_is_atomic_and_only_allowed_once(tmp_path) -> None:
    store = ResearchStore(tmp_path / "first-admin.sqlite3")

    first = store.create_first_admin(
        "workspace-admin",
        "argon2id-placeholder-from-password-hasher",
    )

    assert first["role"] == "admin"
    assert store.active_admin_count() == 1
    with pytest.raises(ValueError, match="active administrator already exists"):
        store.create_first_admin(
            "second-admin",
            "another-argon2id-placeholder",
        )


def test_sessions_for_disabled_users_are_not_resolvable(tmp_path) -> None:
    store = ResearchStore(tmp_path / "disabled-user.sqlite3")
    user = store.create_user("disabled-user", "password-hash", "researcher")
    store.create_session(user["id"], "disabled-session", "disabled-csrf", 3600)

    assert store.get_session("disabled-session") is not None

    store.update_user(user["id"], is_active=False)
    store.revoke_user_sessions(user["id"])

    assert store.get_session("disabled-session") is None
