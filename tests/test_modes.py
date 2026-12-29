"""Demo modes: choosing one, the persona rules, and the story rules left exactly as they were."""

import pytest
from wardrobe import TEST_HATS, TEST_MODES, TEST_PERSONAS
from fastapi.testclient import TestClient
from langchain_core.runnables import RunnableLambda
from langchain_core.language_models.fake_chat_models import FakeListChatModel

from too_many_hats import cli
from too_many_hats.hub import SessionHub, open_checkpointer
from too_many_hats.graph import MODES, FINALE, NO_PERSONA, step, build_graph
from too_many_hats.config import Settings
from too_many_hats.web.app import create_app
from too_many_hats.adapters import POSTURES, RecordingOutput, make_player
from too_many_hats.controller import Controller


RESET = {"kind": "reset", "value": ""}
REMOVE = {"kind": "hat_removed", "value": ""}


def hat(name):
    return {"kind": "hat_placed", "value": name}


def mode(name):
    return {"kind": "mode_selected", "value": name}


def ask(text):
    return {"kind": "question", "value": text}


@pytest.fixture
def graph():
    return build_graph(modes=TEST_MODES)


@pytest.fixture
def personas():
    """A hub whose sessions start in the persona mode."""
    return SessionHub(build_graph(modes=TEST_MODES, default_mode="personas"), threshold=3, default_mode="personas")


@pytest.fixture
def hub():
    return SessionHub(build_graph(modes=TEST_MODES), threshold=3)


@pytest.fixture
def client():
    with TestClient(create_app(Settings(db_path=":memory:"), modes=TEST_MODES)) as client:
        yield client


def post(client, sid, kind, value=""):
    return client.post(f"/api/sessions/{sid}/events", json={"kind": kind, "value": value})


# The graph


def test_the_first_mode_is_the_default_and_an_unknown_default_is_refused():
    assert step(build_graph(modes=TEST_MODES), "t", tag="crown")["active_persona"] == "Executive"
    assert step(build_graph(modes=TEST_MODES, default_mode="personas"), "t", tag="santa")["active_persona"] == "Santa"
    with pytest.raises(ValueError, match="disco"):
        build_graph(modes=TEST_MODES, default_mode="disco")


def test_a_supported_hat_activates_its_persona_with_gesture_then_greeting(graph):
    step(graph, "t", mode="personas")
    state = step(graph, "t", tag="santa")
    assert [tuple(action) for action in state["actions"]] == [("move", "nod"), ("say", "Ho, ho, ho!")]
    assert (state["active_hat"], state["active_persona"], state["hat_history"]) == ("santa", "Santa", ["santa"])
    assert not state.get("fatigue_level") and not state.get("responsibilities") and not state.get("finale_delivered")


def test_the_same_hat_twice_is_one_activation(graph):
    step(graph, "t", mode="personas")
    step(graph, "t", tag="santa")
    again = step(graph, "t", tag="santa")
    assert again["actions"] == [] and again["switch_count"] == 1


def test_a_different_hat_switches_persona(graph):
    step(graph, "t", mode="personas")
    step(graph, "t", tag="santa")
    state = step(graph, "t", tag="grad")
    assert [tuple(action) for action in state["actions"]] == [("move", "celebrate"), ("say", "You did it!")]
    assert (state["active_persona"], state["hat_history"]) == ("Graduate", ["santa", "grad"])


def test_removing_the_hat_keeps_the_persona(graph):
    step(graph, "t", mode="personas")
    step(graph, "t", tag="santa")
    state = step(graph, "t")
    assert state["actions"] == [] and state["active_persona"] == "Santa"


def test_personas_never_tire_however_many_hats(graph):
    step(graph, "t", mode="personas")
    for name in [*TEST_PERSONAS, *TEST_PERSONAS]:
        state = step(graph, "t", tag=name)
        assert FINALE not in [value for _, value in state["actions"]]
    assert state["switch_count"] == 6 and not state.get("fatigue_level")


def test_a_hat_from_another_mode_changes_nothing(graph):
    assert step(graph, "t", tag="santa").get("active_hat") is None  # story mode
    step(graph, "u", mode="personas")
    state = step(graph, "u", tag="crown")
    assert state["actions"] == [] and state["active_hat"] == ""


def test_a_question_reflects_the_persona(graph):
    step(graph, "t", mode="personas")
    assert step(graph, "t", question="Who are you?")["actions"] == [("say", NO_PERSONA)]
    step(graph, "t", tag="santa")
    assert step(graph, "t", question="Who are you?")["actions"] == [("say", "As the Santa: Ho, ho, ho!")]


def test_a_model_answers_in_persona_but_never_writes_the_greeting():
    seen = []

    def spy(prompt):
        seen.append(prompt.to_string())
        return prompt

    graph = build_graph(model=RunnableLambda(spy) | FakeListChatModel(responses=["A merry answer."]), modes=TEST_MODES)
    step(graph, "t", mode="personas")
    assert ("say", "Ho, ho, ho!") in [tuple(a) for a in step(graph, "t", tag="santa")["actions"]]
    assert seen == []  # the greeting came from the wardrobe
    assert step(graph, "t", question="Is it cold?")["actions"] == [("say", "A merry answer.")]
    assert "Santa" in seen[0] and "a jolly Santa Claus" in seen[0] and "Is it cold?" in seen[0]
    step(graph, "t", tag="grad")  # no style: the persona's name stands in
    step(graph, "t", question="Well?")
    assert "Graduate: Graduate" in seen[1]


def test_choosing_a_mode_blanks_memory_and_stands_the_robot_up(graph):
    for name in TEST_HATS:
        step(graph, "t", tag=name)
    state = step(graph, "t", mode="personas")
    assert [tuple(action) for action in state["actions"]] == [("move", "upright")]
    assert (state["mode"], state["active_hat"], state["responsibilities"]) == ("personas", "", [])
    assert (state["fatigue_level"], state["switch_count"], state["finale_delivered"]) == (0, 0, False)


def test_an_unknown_mode_changes_nothing(graph):
    step(graph, "t", tag="crown")
    state = step(graph, "t", mode="disco")
    assert state["actions"] == [] and state["active_hat"] == "crown" and not state.get("mode")


def test_a_stored_mode_that_no_longer_exists_falls_back_to_the_default():
    checkpointer = open_checkpointer(":memory:")
    step(build_graph(modes=TEST_MODES, checkpointer=checkpointer.saver), "t", mode="personas")
    only_story = {"story": TEST_MODES["story"]}
    state = step(build_graph(modes=only_story, checkpointer=checkpointer.saver), "t", tag="crown")
    assert state["active_persona"] == "Executive"


def test_the_story_is_what_it_always_was(graph):
    step(graph, "t", mode="story")
    played = [tuple(action) for name in TEST_HATS for action in step(graph, "t", tag=name)["actions"]]
    assert played == [
        ("move", "upright"),
        ("say", "I'm the Executive. I handle strategic planning, decision making and delegation."),
        ("move", "head_tilt"),
        (
            "say",
            "I'm the Finance Manager. I handle budget management and cost control. Apparently, I'm still "
            "responsible for strategic planning, decision making and delegation.",
        ),
        ("move", "droop"),
        (
            "say",
            "I'm the Project Manager. I handle resource allocation and deadline management. That's on top of "
            "strategic planning, decision making, delegation, budget management and cost control. "
            "Is there headcount for this?",
        ),
        ("move", "lower_head"),
        ("pause", 3),
        ("say", FINALE),
    ]


@pytest.mark.parametrize("name", [n for m in MODES.values() if m.rules == "persona" for n in m.hats])
def test_every_packaged_persona_hat_can_be_shown(name):
    graph = build_graph(default_mode="personas")
    (kind, gesture), (_, greeting) = step(graph, "t", tag=name)["actions"]
    assert kind == "move" and gesture in POSTURES and greeting == MODES["personas"].hats[name]["greeting"]


def test_the_graduation_cap_celebrates_cohort_11():
    actions = step(build_graph(default_mode="personas"), "t", tag="graduation")["actions"]
    assert tuple(actions[0]) == ("move", "celebrate")
    assert "cohort 11" in actions[1][1] and "AI Engineering Bootcamp" in actions[1][1]


# The controller and the terminal


def test_the_controller_changes_mode_and_keeps_it_through_a_reset(graph):
    played = []
    controller = Controller(graph, play=played.extend)
    assert controller.dispatch(mode("disco")) == "Unknown mode. State unchanged."
    assert played == [] and controller.snapshot()["mode"] == ""
    assert controller.dispatch(mode("personas")) == "Mode changed."
    assert played == [("move", "upright")]
    controller.dispatch(hat("santa"))
    assert controller.dispatch(REMOVE) == "The persona stays until another hat is shown."
    assert controller.dispatch(RESET) == "Session cleared."
    assert controller.snapshot()["mode"] == "personas" and controller.snapshot()["active_hat"] == ""
    controller.dispatch(hat("santa"))
    assert played[-1] == ("say", "Ho, ho, ho!")


def test_the_terminal_app_takes_hats_of_every_mode(monkeypatch, capsys):
    typed = iter(["mode personas", "santa", "status", "quit"])
    monkeypatch.setattr("builtins.input", lambda _prompt: next(typed))
    monkeypatch.setattr(cli, "configure_logging", lambda level: None)
    for name in ("HATS_MODE", "HATS_MODEL", "HATS_THRESHOLD", "HATS_LOG_LEVEL", "HATS_INPUT", "HATS_OUTPUT"):
        monkeypatch.delenv(name, raising=False)
    cli.main()
    out = capsys.readouterr().out
    assert "Mode changed." in out and "[belly_laugh]\nHo, ho, ho!" in out and "Persona: Santa" in out


# The hub


def test_status_names_the_mode_even_before_one_is_chosen(hub, personas):
    assert hub.status("a")["mode"] == "story"
    assert personas.status("a")["mode"] == "personas"


def test_choosing_a_mode_is_heard_by_listeners_and_the_robot(hub):
    heard, robot = [], RecordingOutput()
    hub.subscribe(heard.append)
    hub.attach_output("robot", make_player(robot))
    for name in TEST_HATS:
        hub.dispatch("robot", hat(name))
    result = hub.dispatch("robot", mode("personas"))
    assert (result.kind, result.message, result.actions) == ("mode_selected", "Mode changed.", [("move", "upright")])
    assert (result.status["mode"], result.status["fatigue_level"], result.status["hat_history"]) == ("personas", 0, [])
    assert heard[-1] is result and robot.played[-1] == ("move", "upright")
    assert hub.dispatch("robot", hat("grad")).actions == [("move", "celebrate"), ("say", "You did it!")]
    assert robot.played[-2:] == [("move", "celebrate"), ("say", "You did it!")]


def test_a_reset_keeps_the_mode(hub):
    hub.dispatch("a", mode("personas"))
    hub.dispatch("a", hat("santa"))
    result = hub.dispatch("a", RESET)
    assert (result.message, result.actions) == ("Session cleared.", [("move", "upright")])
    assert (result.status["mode"], result.status["active_hat"]) == ("personas", "")
    assert hub.dispatch("a", hat("santa")).status["active_persona"] == "Santa"


def test_modes_are_per_session(hub):
    hub.dispatch("a", mode("personas"))
    assert hub.status("b")["mode"] == "story"
    assert hub.dispatch("b", hat("crown")).status["fatigue_level"] == 1


def test_removal_in_persona_mode_says_why_nothing_happened(personas):
    personas.dispatch("a", hat("santa"))
    result = personas.dispatch("a", REMOVE)
    assert result.message == "The persona stays until another hat is shown."
    assert result.actions == [] and result.status["active_persona"] == "Santa"


def test_a_restart_without_a_database_starts_in_the_default_mode(hub):
    hub.dispatch("robot", mode("personas"))
    restarted = SessionHub(build_graph(modes=TEST_MODES), threshold=3)
    assert restarted.status("robot")["mode"] == "story" and restarted.status("robot")["active_persona"] == ""


def test_the_mode_survives_a_restart_on_a_sqlite_file(tmp_path):
    path = str(tmp_path / "hats.sqlite3")
    first = open_checkpointer(path)
    try:
        SessionHub(build_graph(modes=TEST_MODES, checkpointer=first.saver), threshold=3).dispatch(
            "a", mode("personas")
        )
    finally:
        first.close()
    second = open_checkpointer(path)
    try:
        hub = SessionHub(build_graph(modes=TEST_MODES, checkpointer=second.saver), threshold=3)
        assert hub.status("a")["mode"] == "personas"
    finally:
        second.close()


# The HTTP API


def test_the_page_can_choose_a_mode_and_show_its_hats(client):
    chosen = post(client, "a", "mode_selected", "personas").json()
    assert (chosen["kind"], chosen["message"], chosen["status"]["mode"]) == (
        "mode_selected",
        "Mode changed.",
        "personas",
    )
    assert chosen["actions"] == [{"kind": "move", "value": "upright"}]
    shown = post(client, "a", "hat_placed", "santa").json()
    assert shown["actions"] == [{"kind": "move", "value": "nod"}, {"kind": "say", "value": "Ho, ho, ho!"}]
    assert client.get("/api/sessions/a").json()["active_persona"] == "Santa"
    assert post(client, "a", "reset").json()["status"]["mode"] == "personas"


def test_a_mode_change_reaches_every_open_page(client):
    with client.websocket_connect("/api/sessions/a/ws") as socket:
        assert socket.receive_json()["status"]["mode"] == "story"
        post(client, "a", "mode_selected", "personas")
        frame = socket.receive_json()
        assert (frame["type"], frame["kind"], frame["status"]["mode"]) == ("result", "mode_selected", "personas")


def test_an_unknown_mode_and_another_modes_hat_are_refused(client):
    post(client, "a", "hat_placed", "crown")
    before = client.get("/api/sessions/a").json()
    unknown = post(client, "a", "mode_selected", "disco")
    assert (unknown.status_code, unknown.json()["detail"]) == (422, "Unknown mode: disco")
    assert post(client, "a", "mode_selected").status_code == 422
    wrong = post(client, "a", "hat_placed", "santa")
    assert (wrong.status_code, wrong.json()["detail"]) == (422, "Unknown hat: santa")
    assert client.get("/api/sessions/a").json() == before


def test_the_configured_mode_is_where_new_sessions_start():
    app = create_app(Settings(db_path=":memory:", mode="personas"), modes=TEST_MODES)
    with TestClient(app) as client:
        assert client.get("/api/hats").json()["default_mode"] == "personas"
        assert client.get("/api/sessions/new").json()["mode"] == "personas"
        assert post(client, "new", "hat_placed", "santa").status_code == 200


# Settings


def test_hats_mode_is_checked_against_the_packaged_modes():
    assert Settings.from_env({}).mode is None
    assert Settings.from_env({"HATS_MODE": " Personas "}).mode == "personas"
    with pytest.raises(ValueError, match="HATS_MODE must be one of story, personas"):
        Settings.from_env({"HATS_MODE": "disco"})
