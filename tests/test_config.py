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


def test_load_settings_authentication_defaults_and_cookie_override(monkeypatch) -> None:
    for key in (
        "MIRAGE_SESSION_TTL_SECONDS",
        "MIRAGE_LOGIN_MAX_ATTEMPTS",
        "MIRAGE_LOGIN_WINDOW_SECONDS",
        "MIRAGE_LOGIN_LOCK_SECONDS",
        "MIRAGE_COOKIE_SECURE",
    ):
        monkeypatch.delenv(key, raising=False)
    defaults = load_settings()
    assert defaults.session_ttl_seconds == 28800
    assert defaults.login_max_attempts == 5
    assert defaults.cookie_secure is False

    monkeypatch.setenv("MIRAGE_COOKIE_SECURE", "true")
    monkeypatch.setenv("MIRAGE_SESSION_TTL_SECONDS", "3600")
    configured = load_settings()
    assert configured.cookie_secure is True
    assert configured.session_ttl_seconds == 3600


@pytest.mark.parametrize("value", ["maybe", "enabled", "2"])
def test_load_settings_rejects_invalid_cookie_secure_value(monkeypatch, value: str) -> None:
    monkeypatch.setenv("MIRAGE_COOKIE_SECURE", value)
    with pytest.raises(ValueError, match="MIRAGE_COOKIE_SECURE"):
        load_settings()
