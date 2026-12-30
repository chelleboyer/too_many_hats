"""Hat Talk, the conversation app with a hat watcher. Needs the SDK and the conversation app; skipped without them."""

from importlib.metadata import entry_points

import pytest


pytest.importorskip("reachy_mini")
pytest.importorskip("reachy_mini_conversation_app")

from too_many_hats.talk import app as talk  # noqa: E402


def test_hat_talk_is_registered_for_the_dashboard_beside_the_story():
    names = {entry.name: entry.value for entry in entry_points(group="reachy_mini_apps")}
    assert names.get("too_many_hats_talk") == "too_many_hats.talk.app:HatTalk"
    assert names.get("too_many_hats") == "too_many_hats.main:TooManyHats"


def test_hat_talk_serves_the_conversation_apps_page_not_the_storys():
    assert talk.HatTalk.custom_app_url == "http://0.0.0.0:7860/"
    assert not (talk.Path(talk.__file__).parent / "static").exists()


def test_the_instance_folder_can_be_moved(monkeypatch, tmp_path):
    monkeypatch.setenv("HATS_TALK_DIR", str(tmp_path / "talk"))
    assert talk.instance_dir() == tmp_path / "talk" and (tmp_path / "talk").is_dir()


def test_main_exits_2_on_a_bad_setting(monkeypatch, capsys):
    monkeypatch.setenv("HATS_CAMERA_CONFIRM", "0")
    with pytest.raises(SystemExit) as exit_info:
        talk.main()
    assert exit_info.value.code == 2
    assert "HATS_CAMERA_CONFIRM" in capsys.readouterr().err
