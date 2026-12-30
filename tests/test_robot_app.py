"""The Reachy Mini app wrapper. Needs the SDK installed (the `robot` extra); skipped without it."""

import time
import threading
from importlib.metadata import entry_points

import pytest


pytest.importorskip("reachy_mini")

from fastapi.testclient import TestClient  # noqa: E402

from too_many_hats import main as robot_app  # noqa: E402
from too_many_hats.robot.poses import POSES  # noqa: E402


CROWN_MOVES = len(POSES["regal"]) + 1  # the crown's own gesture, then the upright posture


class FakeMedia:
    def play_sound(self, path):
        pass


class FakeMini:
    def __init__(self):
        self.moves = []
        self.media = FakeMedia()

    def goto_target(self, **kwargs):
        self.moves.append(kwargs)

    def enable_wobbling(self):
        self.wobbling = True

    def disable_wobbling(self):
        self.wobbling = False


@pytest.fixture
def app(monkeypatch):
    for name in ("HATS_DB", "HATS_ROBOT_SESSION", "HATS_THRESHOLD", "HATS_MODEL", "HATS_DAEMON_URL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HATS_SPEECH", "off")
    monkeypatch.setattr(robot_app, "_sdk_head_pose", lambda **kwargs: kwargs, raising=False)
    monkeypatch.setattr("too_many_hats.robot.reachy_output._sdk_head_pose", lambda **kwargs: kwargs)
    app = robot_app.TooManyHats()
    yield app
    app.runtime.close()


def wait_for(condition, seconds=5.0):
    deadline = time.monotonic() + seconds
    while not condition():
        if time.monotonic() > deadline:
            return False
        time.sleep(0.01)
    return True


def run_in_thread(app, mini):
    stop = threading.Event()
    thread = threading.Thread(target=app.run, args=(mini, stop))
    thread.start()
    return stop, thread


def test_the_app_is_registered_for_the_dashboard():
    names = {entry.name: entry.value for entry in entry_points(group="reachy_mini_apps")}
    assert names.get("too_many_hats") == "too_many_hats.main:TooManyHats"


def test_the_app_server_has_the_api_and_the_ui(app):
    paths = set(app.settings_app.openapi()["paths"])
    assert {"/", "/healthz", "/api/hats", "/api/sessions/{sid}", "/api/sessions/{sid}/events"} <= paths
    assert app.settings.db_path == ":memory:"


def test_the_ui_and_api_work_from_a_local_browser(app):
    with TestClient(app.settings_app, base_url="http://127.0.0.1:8765") as client:
        assert "Too Many Hats" in client.get("/").text
        assert client.get("/static/app.js").status_code == 200
        assert client.get("/api/hats").json()["default_session"] == "robot"
        origin = {"origin": "http://127.0.0.1:8765"}
        posted = client.post(
            "/api/sessions/robot/events", json={"kind": "hat_placed", "value": "crown"}, headers=origin
        )
        assert posted.status_code == 200
        with client.websocket_connect("ws://127.0.0.1:8765/api/sessions/robot/ws", headers=origin) as socket:
            assert socket.receive_json()["status"]["active_hat"] == "crown"


def test_run_resets_attaches_the_robot_and_stops(app, monkeypatch, caplog):
    monkeypatch.setattr(robot_app, "nfc_status", lambda url: {"connected": False, "error": "NFC reader disabled"})
    hub = app.runtime.hub
    hub.dispatch("robot", {"kind": "hat_placed", "value": "crown"})  # left over from an earlier demo
    mini = FakeMini()
    started = threading.active_count()
    stop, thread = run_in_thread(app, mini)
    try:
        assert wait_for(lambda: mini.moves)  # the reset has stood the robot up
        assert (mini.moves[0]["head"]["pitch"], mini.moves[0]["head"]["roll"]) == (0, 0)
        assert hub.status("robot")["fatigue_level"] == 0
        result = hub.dispatch("robot", {"kind": "hat_placed", "value": "crown"})
        assert result.status["fatigue_level"] == 1
        assert len(mini.moves) == 1 + CROWN_MOVES
        assert threading.active_count() == started + 1  # no NFC thread
    finally:
        stop.set()
        thread.join(5)
    assert not thread.is_alive()
    assert "NFC reader not available (NFC reader disabled)" in caplog.text
    with pytest.raises(RuntimeError):
        app.runtime.hub


def test_run_reads_hats_from_the_nfc_reader_when_it_is_there(app, monkeypatch):
    monkeypatch.setattr(robot_app, "nfc_status", lambda url: {"connected": True, "enabled": True, "port": "COM7"})
    monkeypatch.setattr(
        robot_app, "daemon_tag_fetcher", lambda url: lambda: {"present": True, "uid": "04AA", "content": "crown"}
    )
    monkeypatch.setenv("HATS_NFC_INTERVAL", "0.01")
    app.settings = robot_app.Settings.from_env(robot=True)
    hub = app.runtime.hub
    mini = FakeMini()
    stop, thread = run_in_thread(app, mini)
    try:
        assert wait_for(lambda: hub.status("robot")["active_hat"] == "crown")
        assert wait_for(lambda: len(mini.moves) == 1 + CROWN_MOVES)  # stood up by the reset, then the crown

        # Reset from the browser with the crown still on the reader: it counts as the first hat again.
        hub.dispatch("robot", robot_app.RESET)
        assert wait_for(lambda: len(mini.moves) == 2 * (1 + CROWN_MOVES))
        status = hub.status("robot")
        assert (status["active_hat"], status["fatigue_level"], status["hat_history"]) == ("crown", 1, ["crown"])
    finally:
        stop.set()
        thread.join(5)
    assert not thread.is_alive()


def test_an_unreachable_daemon_does_not_stop_the_app(app, monkeypatch, caplog):
    def refuse(url):
        raise OSError("connection refused")

    monkeypatch.setattr(robot_app, "nfc_status", refuse)
    stop, thread = run_in_thread(app, FakeMini())
    stop.set()
    thread.join(5)
    assert not thread.is_alive()
    assert "connection refused" in caplog.text


def test_the_robot_app_uses_the_configured_model(monkeypatch):
    from langchain_core.language_models.fake_chat_models import FakeListChatModel

    monkeypatch.setenv("HATS_SPEECH", "off")
    monkeypatch.delenv("HATS_DB", raising=False)
    monkeypatch.setattr(
        robot_app, "build_model", lambda settings: FakeListChatModel(responses=["a model intro"]), raising=False
    )
    app = robot_app.TooManyHats()
    try:
        app.runtime.hub.dispatch("robot", {"kind": "hat_placed", "value": "crown"})
        result = app.runtime.hub.dispatch("robot", {"kind": "question", "value": "What do you do?"})
        assert result.actions == [("say", "a model intro")]
    finally:
        app.runtime.close()


def test_main_exits_2_when_the_model_cannot_be_built(monkeypatch, capsys):
    def no_langchain(settings):
        raise RuntimeError("HATS_MODEL is set but langchain is not installed.")

    def never(self):
        raise AssertionError("main() went on to connect to a robot")

    monkeypatch.setattr(robot_app, "build_model", no_langchain, raising=False)
    monkeypatch.setattr(robot_app.TooManyHats, "wrapped_run", never)
    with pytest.raises(SystemExit) as exit_info:
        robot_app.main()
    assert exit_info.value.code == 2
    assert "HATS_MODEL" in capsys.readouterr().err
