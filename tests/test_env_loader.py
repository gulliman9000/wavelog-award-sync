
import os

import pytest

from wavelog_award_sync.env_loader import load_env_file


def test_loads_environment_variables(tmp_path, monkeypatch):
    env_file = tmp_path / "config.env"
    env_file.write_text(
        "WAVELOG_URL=https://example.com\n"
        "WAVELOG_STATION_ID=1\n",
        encoding="utf-8",
    )

    monkeypatch.delenv("WAVELOG_URL", raising=False)
    monkeypatch.delenv("WAVELOG_STATION_ID", raising=False)

    load_env_file(env_file)

    assert os.environ["WAVELOG_URL"] == "https://example.com"
    assert os.environ["WAVELOG_STATION_ID"] == "1"


def test_existing_environment_variables_take_precedence(
    tmp_path,
    monkeypatch,
):
    env_file = tmp_path / "config.env"
    env_file.write_text(
        "WAVELOG_URL=https://file.example.com\n",
        encoding="utf-8",
    )

    monkeypatch.setenv("WAVELOG_URL", "https://system.example.com")

    load_env_file(env_file)

    assert os.environ["WAVELOG_URL"] == "https://system.example.com"


def test_ignores_comments_and_blank_lines(tmp_path, monkeypatch):
    env_file = tmp_path / "config.env"
    env_file.write_text(
        "# Configuration\n"
        "\n"
        "WAVELOG_STATION_ID=1\n",
        encoding="utf-8",
    )

    monkeypatch.delenv("WAVELOG_STATION_ID", raising=False)

    load_env_file(env_file)

    assert os.environ["WAVELOG_STATION_ID"] == "1"


def test_removes_matching_quotes(tmp_path, monkeypatch):
    env_file = tmp_path / "config.env"
    env_file.write_text(
        'WAVELOG_URL="https://example.com"\n',
        encoding="utf-8",
    )

    monkeypatch.delenv("WAVELOG_URL", raising=False)

    load_env_file(env_file)

    assert os.environ["WAVELOG_URL"] == "https://example.com"


def test_missing_file_is_ignored(tmp_path):
    load_env_file(tmp_path / "missing.env")


def test_invalid_line_raises_error(tmp_path):
    env_file = tmp_path / "config.env"
    env_file.write_text(
        "THIS_IS_NOT_VALID\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="Invalid configuration line"):
        load_env_file(env_file)
