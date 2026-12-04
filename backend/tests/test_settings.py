from pathlib import Path

import pytest

from carat_backend.settings import load_settings

BACKEND_DIR = Path(__file__).parent.parent


def test_committed_settings_file_loads() -> None:
    settings = load_settings(BACKEND_DIR / "settings.toml")

    assert settings.weights.dir == BACKEND_DIR / "../weights"


def test_relative_weights_dir_resolves_against_the_file(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("WEIGHTS_DIR", "models")
    settings_file = tmp_path / "settings.toml"
    settings_file.write_text("[checks]\nconcurrency = 4\n")

    settings = load_settings(settings_file)

    assert settings.weights.dir == tmp_path / "models"
    assert settings.checks.concurrency == 4


def test_absolute_weights_dir_is_kept(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    weights_dir = tmp_path / "weights"
    monkeypatch.setenv("WEIGHTS_DIR", str(weights_dir))
    settings_file = tmp_path / "settings.toml"
    settings_file.write_text("")

    assert load_settings(settings_file).weights.dir == weights_dir


def test_database_and_object_storage_come_from_the_environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("DB_HOST", "db")
    monkeypatch.setenv("DB_PASSWORD", "secret")
    monkeypatch.setenv("S3_ENDPOINT", "s3:9000")
    monkeypatch.setenv("S3_SECURE", "true")
    monkeypatch.setenv("S3_ACCESS_KEY", "key")
    settings_file = tmp_path / "settings.toml"
    settings_file.write_text("")

    settings = load_settings(settings_file)

    assert settings.database.url.host == "db"
    assert settings.database.url.password == "secret"
    assert settings.object_storage.endpoint == "s3:9000"
    assert settings.object_storage.secure is True
    assert settings.object_storage.bucket == "carat-photos"
    assert settings.object_storage.access_key == "key"


def test_token_lifetimes_come_from_the_settings_file(tmp_path: Path) -> None:
    settings_file = tmp_path / "settings.toml"
    settings_file.write_text("[tokens]\naccess_token_minutes = 5\nrefresh_token_days = 2\nsession_max_days = 14\n")

    settings = load_settings(settings_file)

    assert settings.tokens.access_token_minutes == 5
    assert settings.tokens.refresh_token_days == 2
    assert settings.tokens.session_max_days == 14


def test_token_lifetimes_are_not_read_from_the_environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("JWT_ACCESS_TOKEN_MINUTES", "99")
    monkeypatch.setenv("JWT_REFRESH_TOKEN_DAYS", "99")
    monkeypatch.setenv("JWT_SESSION_MAX_DAYS", "99")
    settings_file = tmp_path / "settings.toml"
    settings_file.write_text("")

    settings = load_settings(settings_file)

    assert (
        settings.tokens.access_token_minutes,
        settings.tokens.refresh_token_days,
        settings.tokens.session_max_days,
    ) == (15, 7, 30)
