import pytest

from mirage.config import load_settings


def test_load_settings_defaults(monkeypatch) -> None:
    monkeypatch.delenv("MIRAGE_MAX_UPLOAD_BYTES", raising=False)
    monkeypatch.delenv("MIRAGE_MAX_VOXELS", raising=False)

    settings = load_settings()

    assert settings.max_upload_bytes == 25 * 1024 * 1024
    assert settings.max_voxels == 10_000_000


def test_load_settings_accepts_positive_overrides(monkeypatch) -> None:
    monkeypatch.setenv("MIRAGE_MAX_UPLOAD_BYTES", "1024")
    monkeypatch.setenv("MIRAGE_MAX_VOXELS", "2048")

    settings = load_settings()

    assert settings.max_upload_bytes == 1024
    assert settings.max_voxels == 2048


@pytest.mark.parametrize("invalid_value", ["0", "-1", "invalid"])
def test_load_settings_rejects_invalid_limits(monkeypatch, invalid_value: str) -> None:
    monkeypatch.setenv("MIRAGE_MAX_UPLOAD_BYTES", invalid_value)

    with pytest.raises(ValueError, match="MIRAGE_MAX_UPLOAD_BYTES"):
        load_settings()

def test_load_settings_includes_default_and_override_for_analysis_concurrency(
    monkeypatch,
) -> None:
    monkeypatch.delenv("MIRAGE_MAX_CONCURRENT_ANALYSES", raising=False)
    assert load_settings().max_concurrent_analyses == 2

    monkeypatch.setenv("MIRAGE_MAX_CONCURRENT_ANALYSES", "4")
    assert load_settings().max_concurrent_analyses == 4


@pytest.mark.parametrize("invalid_value", ["0", "-1", "invalid"])
def test_load_settings_rejects_invalid_analysis_concurrency(
    monkeypatch, invalid_value: str
) -> None:
    monkeypatch.setenv("MIRAGE_MAX_CONCURRENT_ANALYSES", invalid_value)

    with pytest.raises(ValueError, match="MIRAGE_MAX_CONCURRENT_ANALYSES"):
        load_settings()



def test_load_settings_includes_database_path(monkeypatch, tmp_path) -> None:
    database_path = tmp_path / "research.sqlite3"
    monkeypatch.setenv("MIRAGE_DATABASE_PATH", str(database_path))

    settings = load_settings()

    assert settings.database_path == str(database_path)


@pytest.mark.parametrize("invalid_path", ["", ":memory:"])
def test_load_settings_rejects_non_persistent_database_paths(
    monkeypatch, invalid_path: str
) -> None:
    monkeypatch.setenv("MIRAGE_DATABASE_PATH", invalid_path)

    with pytest.raises(ValueError, match="MIRAGE_DATABASE_PATH"):
        load_settings()
