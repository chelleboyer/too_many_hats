"""The HTTP API, the WebSocket push channel and the static UI, through FastAPI's TestClient."""

import re
import sys
import time
import threading

import pytest
import uvicorn
from wardrobe import TEST_HATS, TEST_MODES
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from too_many_hats.web import app as web_app
from too_many_hats.graph import FINALE
from too_many_hats.config import Settings
from too_many_hats.web.app import STATIC_DIR, create_app
from too_many_hats.adapters import POSTURES


EMPTY = {
    "mode": "story",
    "active_hat": "",
    "active_persona": "",
    "responsibilities": [],
    "hat_history": [],
    "switch_count": 0,
    "fatigue_level": 0,
    "finale_delivered": False,
    "threshold": 3,
}


def memory_app(**overrides):
    return create_app(Settings(db_path=":memory:", **overrides), modes=TEST_MODES)


@pytest.fixture
def client():
    with TestClient(memory_app()) as client:
        yield client


def post(client, sid, kind, value=""):
    return client.post(f"/api/sessions/{sid}/events", json={"kind": kind, "value": value})


def test_healthz(client):
    assert client.get("/healthz").json() == {"status": "ok"}


def test_hats_lists_the_wardrobe(client):
    body = client.get("/api/hats").json()
    assert list(body["modes"]) == ["story", "personas"]
    assert body["modes"]["story"] == {
        "title": "Too Many Hats",
        "rules": "story",
        "hats": {name: {**hat, "greeting": ""} for name, hat in TEST_HATS.items()},
    }
    assert body["modes"]["personas"]["hats"]["santa"] == {
        "persona": "Santa",
        "capabilities": [],
        "greeting": "Ho, ho, ho!",
    }
    del body["modes"]
    assert body == {
        "default_mode": "story",
        "voice": False,
        "threshold": 3,
        "postures": list(POSTURES),
        "default_session": None,
    }


def test_fresh_session_is_empty(client):
    assert client.get("/api/sessions/new-one").json() == EMPTY


def test_three_hats_reach_the_finale(client):
    responses = [post(client, "a", "hat_placed", hat) for hat in TEST_HATS]
    assert [response.status_code for response in responses] == [200, 200, 200]
    bodies = [response.json() for response in responses]
    assert bodies[-1]["actions"][-1] == {"kind": "say", "value": FINALE}
    assert bodies[-1]["actions"][-2] == {"kind": "pause", "value": 3}
    assert len({body["event_id"] for body in bodies}) == 3
    assert bodies[-1]["status"]["fatigue_level"] == 3
    assert client.get("/api/sessions/a").json()["finale_delivered"] is True


def test_question_remove_and_reset(client):
    post(client, "a", "hat_placed", "pirate")
    answer = post(client, "a", "question", "  Can I expense a parrot?  ").json()
    assert "Finance Manager" in answer["actions"][0]["value"]
    assert answer["status"]["fatigue_level"] == 1

    removed = post(client, "a", "hat_removed", "ignored").json()
    assert (removed["message"], removed["actions"]) == ("Hat removed.", [])
    assert removed["status"]["active_hat"] == ""
    assert removed["status"]["responsibilities"] == TEST_HATS["pirate"]["capabilities"]

    reset = post(client, "a", "reset").json()
    assert reset["message"] == "Session cleared."
    assert reset["session_id"] == "a"
    assert client.get("/api/sessions/a").json() == EMPTY


@pytest.mark.parametrize(
    "body",
    [
        {"kind": "hat_placed", "value": "sombrero"},
        {"kind": "hat_placed"},
        {"kind": "question", "value": "   "},
        {"kind": "question", "value": "x" * 501},
        {"kind": "status", "value": ""},
        {"kind": "dance", "value": ""},
        {},
    ],
)
def test_invalid_events_are_rejected_and_change_nothing(client, body):
    post(client, "a", "hat_placed", "crown")
    before = client.get("/api/sessions/a").json()
    response = client.post("/api/sessions/a/events", json=body)
    assert response.status_code == 422
    assert response.json()["detail"]
    assert client.get("/api/sessions/a").json() == before


def test_a_500_character_question_is_accepted(client):
    post(client, "a", "hat_placed", "crown")
    assert post(client, "a", "question", "x" * 500).status_code == 200


def test_unknown_hat_is_named(client):
    assert post(client, "a", "hat_placed", "sombrero").json()["detail"] == "Unknown hat: sombrero"


@pytest.mark.parametrize("sid", ["bad id!", "x" * 65, "semi;colon"])
def test_bad_session_id_is_rejected(client, sid):
    assert client.get(f"/api/sessions/{sid}").status_code == 422
    assert post(client, sid, "hat_placed", "crown").status_code == 422


def test_websocket_receives_the_status_then_each_result(client):
    with client.websocket_connect("/api/sessions/a/ws") as a, client.websocket_connect("/api/sessions/b/ws") as b:
        assert a.receive_json() == {"type": "status", "status": EMPTY}
        assert b.receive_json() == {"type": "status", "status": EMPTY}

        posted = post(client, "a", "hat_placed", "crown").json()
        frame = a.receive_json()
        assert frame == {"type": "result", **posted}

        own = post(client, "b", "hat_placed", "chef").json()
        assert b.receive_json()["event_id"] == own["event_id"]  # b never saw a's event
    assert client.app.state.runtime.connection_count("a") == 0
    assert client.app.state.runtime.connection_count("b") == 0


def test_websocket_hears_events_that_did_not_come_from_http(client):
    hub = client.app.state.runtime.hub
    with client.websocket_connect("/api/sessions/robot/ws") as socket:
        socket.receive_json()
        thread = threading.Thread(target=hub.dispatch, args=("robot", {"kind": "hat_placed", "value": "crown"}))
        thread.start()
        thread.join()
        frame = socket.receive_json()
    assert frame["type"] == "result"
    assert frame["status"]["active_hat"] == "crown"


def test_websocket_status_reflects_existing_state(client):
    post(client, "a", "hat_placed", "crown")
    with client.websocket_connect("/api/sessions/a/ws") as socket:
        assert socket.receive_json()["status"]["active_persona"] == "Executive"


def test_websocket_with_a_bad_session_id_is_closed(client):
    with client.websocket_connect("/api/sessions/bad id!/ws") as socket:
        with pytest.raises(WebSocketDisconnect) as closed:
            socket.receive_json()
    assert closed.value.code == 1008


def test_rehearsal_output_plays_only_the_robot_session(capsys, monkeypatch):
    monkeypatch.setattr(time, "sleep", lambda seconds: None)
    with TestClient(memory_app(output="terminal")) as client:
        post(client, "someone-else", "hat_placed", "crown")
        assert capsys.readouterr().out == ""
        post(client, "robot", "hat_placed", "crown")
        assert capsys.readouterr().out == (
            "[upright]\nI'm the Executive. I handle strategic planning, decision making and delegation.\n"
        )


def test_rehearsal_keyboard_drives_the_robot_session(monkeypatch, capsys):
    typed = iter(["crown", "pirate", "quit"])
    done = threading.Event()

    def fake_input(_prompt):
        word = next(typed)
        if word == "quit":
            done.set()
        return word

    monkeypatch.setattr("builtins.input", fake_input)
    with TestClient(memory_app(input="keyboard", robot_session="stage")) as client:
        assert done.wait(10)
        deadline = time.monotonic() + 10
        while client.get("/api/sessions/stage").json()["fatigue_level"] < 2 and time.monotonic() < deadline:
            time.sleep(0.02)
        assert client.get("/api/sessions/stage").json()["hat_history"] == ["crown", "pirate"]


def test_state_is_shared_by_two_apps_on_one_database_file(tmp_path):
    settings = Settings(db_path=str(tmp_path / "hats.sqlite3"))
    with TestClient(create_app(settings, modes=TEST_MODES)) as first:
        post(first, "a", "hat_placed", "crown")
        post(first, "a", "hat_placed", "pirate")
    with TestClient(create_app(settings, modes=TEST_MODES)) as second:
        assert second.get("/api/sessions/a").json()["fatigue_level"] == 2
        assert post(second, "a", "hat_placed", "chef").json()["actions"][-1]["value"] == FINALE


def test_hub_is_unavailable_outside_the_lifespan():
    app = memory_app()
    with pytest.raises(RuntimeError, match="not open"):
        app.state.runtime.hub


def test_index_and_assets_are_served(client):
    index = client.get("/")
    assert index.status_code == 200
    assert "text/html" in index.headers["content-type"]
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/style.css").status_code == 200


def test_ui_works_offline_and_never_uses_inner_html():
    index = (STATIC_DIR / "index.html").read_text(encoding="utf-8")
    assert 'src="static/app.js"' in index
    assert 'href="static/style.css"' in index
    for name in ("index.html", "app.js", "style.css"):
        text = (STATIC_DIR / name).read_text(encoding="utf-8")
        assert not re.search(r"""(src|href)\s*=\s*["']?(https?:)?//""", text), name
        assert not re.search(r"url\(\s*[\"']?(https?:)?//", text), name
        assert "@import" not in text, name
    script = (STATIC_DIR / "app.js").read_text(encoding="utf-8")
    assert "innerHTML" not in script
    assert "insertAdjacentHTML" not in script


def test_main_runs_uvicorn_with_the_settings(monkeypatch):
    calls = []
    monkeypatch.setattr(uvicorn, "run", lambda app, **kwargs: calls.append((app, kwargs)))
    monkeypatch.setattr(web_app, "configure_logging", lambda level: None)
    for name in ("HATS_MODEL", "HATS_INPUT", "HATS_OUTPUT", "HATS_HOST", "HATS_LOG_LEVEL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HATS_PORT", "9123")
    monkeypatch.setenv("HATS_DB", ":memory:")
    web_app.main()
    app, kwargs = calls[0]
    assert app.title == "Too Many Hats"
    assert kwargs == {"host": "127.0.0.1", "port": 9123, "log_level": "info", "access_log": True}


def test_main_exits_2_on_a_bad_setting(monkeypatch, capsys):
    monkeypatch.setenv("HATS_PORT", "abc")
    with pytest.raises(SystemExit) as exit_info:
        web_app.main()
    assert exit_info.value.code == 2
    assert "HATS_PORT" in capsys.readouterr().err
    assert "uvicorn" in sys.modules


def test_a_closed_websocket_is_forgotten_without_waiting_for_an_event():
    # A real server: the TestClient ends the handler itself, which hides a handler that never notices.
    from websockets.sync.client import connect

    app = memory_app()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 10
        while not server.started and time.monotonic() < deadline:
            time.sleep(0.02)
        assert server.started
        port = server.servers[0].sockets[0].getsockname()[1]
        runtime = app.state.runtime
        for _ in range(3):
            with connect(f"ws://127.0.0.1:{port}/api/sessions/idle/ws") as socket:
                assert '"status"' in socket.recv(timeout=5)
                assert runtime.connection_count("idle") == 1
        deadline = time.monotonic() + 3
        while runtime.connection_count("idle") and time.monotonic() < deadline:
            time.sleep(0.02)
        assert runtime.connection_count("idle") == 0
    finally:
        server.should_exit = True
        thread.join(10)
