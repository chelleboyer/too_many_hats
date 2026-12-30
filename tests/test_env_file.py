"""The `.env` file: where it is looked for, what wins, and what is skipped."""

import os

import pytest

from too_many_hats import config
from too_many_hats.config import Settings, load_env_file


def write(path, text):
    path.write_text(text, encoding="utf-8")
    return path


def test_values_are_copied_and_the_file_is_reported(tmp_path):
    path = write(
        tmp_path / "keys.env",
        "# a comment\n"
        "\n"
        "ELEVENLABS_API_KEY=abc123\n"
        "export HATS_MODE = personas \n"
        'QUOTED="two words"\n'
        "SINGLE='x=y'\n"
        "EMPTY=\n"
        "not a setting\n"
        "=orphan\n",
    )
    environ = {"HATS_ENV_FILE": str(path)}
    assert load_env_file(environ) == path
    assert environ == {
        "HATS_ENV_FILE": str(path),
        "ELEVENLABS_API_KEY": "abc123",
        "HATS_MODE": "personas",
        "QUOTED": "two words",
        "SINGLE": "x=y",
    }


def test_a_variable_that_is_already_set_wins_but_a_blank_one_does_not(tmp_path):
    path = write(tmp_path / ".env", "HATS_MODE=personas\nHATS_THRESHOLD=5\n")
    environ = {"HATS_ENV_FILE": str(path), "HATS_MODE": "story", "HATS_THRESHOLD": ""}
    load_env_file(environ)
    assert (environ["HATS_MODE"], environ["HATS_THRESHOLD"]) == ("story", "5")


def test_off_reads_nothing_and_a_missing_named_file_is_an_error(tmp_path):
    assert load_env_file({"HATS_ENV_FILE": "OFF"}) is None
    with pytest.raises(ValueError, match="HATS_ENV_FILE"):
        load_env_file({"HATS_ENV_FILE": str(tmp_path / "nowhere.env")})


def test_the_start_folder_is_tried_before_the_project_folder(tmp_path, monkeypatch):
    project = write(tmp_path / "project.env", "HATS_MODE=story\n")
    monkeypatch.setattr(config, "PROJECT_ENV_FILE", project)
    monkeypatch.chdir(tmp_path)
    environ: dict[str, str] = {}
    assert load_env_file(environ) == project and environ == {"HATS_MODE": "story"}

    local = write(tmp_path / ".env", "HATS_MODE=personas\n")
    environ = {}
    assert load_env_file(environ) == local and environ == {"HATS_MODE": "personas"}


def test_no_file_anywhere_is_fine(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "PROJECT_ENV_FILE", tmp_path / "missing.env")
    monkeypatch.chdir(tmp_path)
    assert load_env_file({}) is None


def test_settings_read_the_file_only_for_the_real_environment(tmp_path, monkeypatch):
    path = write(tmp_path / ".env", "﻿HATS_THRESHOLD=7\nSOME_API_KEY=secret\n")
    monkeypatch.delenv("HATS_THRESHOLD", raising=False)
    monkeypatch.delenv("SOME_API_KEY", raising=False)
    for name in ("HATS_MODE", "HATS_MODEL", "HATS_PORT", "HATS_INPUT", "HATS_OUTPUT", "HATS_LOG_LEVEL"):
        monkeypatch.delenv(name, raising=False)
    assert Settings.from_env({"HATS_ENV_FILE": str(path)}).threshold == 3  # a mapping is used as it is

    monkeypatch.setenv("HATS_ENV_FILE", str(path))
    assert Settings.from_env().threshold == 7
    assert os.environ["SOME_API_KEY"] == "secret"  # where other libraries look for their keys
    monkeypatch.delenv("HATS_THRESHOLD")
    monkeypatch.delenv("SOME_API_KEY")
