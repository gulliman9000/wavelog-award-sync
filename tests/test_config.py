
import pytest

from wavelog_award_sync.config import Settings


def set_valid_environment(monkeypatch):
    monkeypatch.setenv(
        "WAVELOG_URL",
        "https://wavelog.example.com/",
    )
    monkeypatch.setenv("WAVELOG_API_V2_TOKEN", "test-key")
    monkeypatch.setenv("WAVELOG_STATION_ID", "1")
    monkeypatch.delenv("DATABASE_PATH", raising=False)


def test_load_settings(monkeypatch):
    set_valid_environment(monkeypatch)

    settings = Settings.from_env()

    assert settings.wavelog_url == "https://wavelog.example.com"
    assert settings.wavelog_api_v2_token == "test-key"
    assert settings.wavelog_station_id == "1"
    assert settings.database_path == "./data/awards_v2.db"


def test_database_path_can_be_overridden(monkeypatch):
    set_valid_environment(monkeypatch)
    monkeypatch.setenv("DATABASE_PATH", "/var/lib/awards.db")

    settings = Settings.from_env()

    assert settings.database_path == "/var/lib/awards.db"


def test_missing_api_key_is_rejected(monkeypatch):
    set_valid_environment(monkeypatch)
    monkeypatch.delenv("WAVELOG_API_V2_TOKEN")

    from wavelog_award_sync import config

    monkeypatch.setattr(
        config,
        "load_env_file",
        lambda path: None,
    )

    with pytest.raises(ValueError, match="WAVELOG_API_V2_TOKEN"):
        Settings.from_env()


def test_invalid_url_is_rejected(monkeypatch):
    set_valid_environment(monkeypatch)
    monkeypatch.setenv("WAVELOG_URL", "wavelog.example.com")

    with pytest.raises(ValueError, match="WAVELOG_URL"):
        Settings.from_env()


def test_environment_variables_take_precedence_over_config_file(
    tmp_path,
    monkeypatch,
):
    from wavelog_award_sync import config

    env_file = tmp_path / "config.env"
    env_file.write_text(
        "WAVELOG_URL=https://file.example.com\n"
        "WAVELOG_API_V2_TOKEN=file-key\n"
        "WAVELOG_STATION_ID=2\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(
        config,
        "load_env_file",
        lambda path: __import__(
            "wavelog_award_sync.env_loader",
            fromlist=["load_env_file"],
        ).load_env_file(env_file),
    )

    set_valid_environment(monkeypatch)

    settings = Settings.from_env()

    assert settings.wavelog_url == "https://wavelog.example.com"
    assert settings.wavelog_api_v2_token == "test-key"
    assert settings.wavelog_station_id == "1"


def test_config_file_supplies_missing_environment_variables(
    tmp_path,
    monkeypatch,
):
    from wavelog_award_sync import config
    from wavelog_award_sync.env_loader import load_env_file

    env_file = tmp_path / "config.env"
    env_file.write_text(
        "WAVELOG_URL=https://file.example.com\n"
        "WAVELOG_API_V2_TOKEN=file-key\n"
        "WAVELOG_STATION_ID=2\n"
        "DATABASE_PATH=/tmp/test-awards.db\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(
        config,
        "load_env_file",
        lambda path: load_env_file(env_file),
    )

    for name in (
        "WAVELOG_URL",
        "WAVELOG_API_V2_TOKEN",
        "WAVELOG_STATION_ID",
        "DATABASE_PATH",
    ):
        monkeypatch.delenv(name, raising=False)

    settings = Settings.from_env()

    assert settings.wavelog_url == "https://file.example.com"
    assert settings.wavelog_api_v2_token == "file-key"
    assert settings.wavelog_station_id == "2"
    assert settings.database_path == "/tmp/test-awards.db"
