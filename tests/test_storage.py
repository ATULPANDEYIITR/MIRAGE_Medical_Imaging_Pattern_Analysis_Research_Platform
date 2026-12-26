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
