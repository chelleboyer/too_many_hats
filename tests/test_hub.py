"""The hub: one path for every event, results fanned out to listeners and the robot output."""

import threading

import pytest
from wardrobe import TEST_HATS, TEST_MODES

from too_many_hats.hub import SessionHub, open_checkpointer
from too_many_hats.graph import FINALE, build_graph
from too_many_hats.adapters import ScriptedInput, RecordingOutput, make_player
from too_many_hats.controller import Controller


def hat(name):
    return {"kind": "hat_placed", "value": name}


RESET = {"kind": "reset", "value": ""}
STATUS = {"kind": "status", "value": ""}
REMOVE = {"kind": "hat_removed", "value": ""}


@pytest.fixture
def hub():
    return SessionHub(build_graph(modes=TEST_MODES), threshold=3)


def test_three_hats_reach_the_finale_and_match_a_plain_controller(hub):
    played = []
    controller = Controller(build_graph(modes=TEST_MODES), play=played.extend)
    actions = []
    for name in TEST_HATS:
        controller.dispatch(hat(name))
        result = hub.dispatch("a", hat(name))
        actions += result.actions
    assert actions == [tuple(action) for action in played]
    assert actions[-1] == ("say", FINALE)
    assert result.status["fatigue_level"] == 3
    assert result.status["finale_delivered"] is True
    assert result.status["threshold"] == 3
    assert (result.session_id, result.kind, result.message) == ("a", "hat_placed", None)


def test_sessions_do_not_leak(hub):
    for name in TEST_HATS:
        hub.dispatch("a", hat(name))
    fresh = hub.dispatch("b", hat("chef"))
    assert fresh.status["fatigue_level"] == 1
    assert ("say", FINALE) not in fresh.actions
    assert hub.status("a")["fatigue_level"] == 3


def test_reset_clears_state_and_keeps_the_session_id(hub):
    for name in TEST_HATS:
        hub.dispatch("a", hat(name))
    result = hub.dispatch("a", RESET)
    assert (result.message, result.actions, result.session_id) == ("Session cleared.", [("move", "upright")], "a")
    assert result.status["fatigue_level"] == 0 and result.status["active_hat"] == ""
    assert hub.dispatch("a", hat("pirate")).status["fatigue_level"] == 1


def test_reset_of_a_session_that_never_existed(hub):
    assert hub.dispatch("nobody", RESET).status["fatigue_level"] == 0


def test_status_event_returns_three_lines_and_no_actions(hub):
    hub.dispatch("a", hat("crown"))
    result = hub.dispatch("a", STATUS)
    assert result.actions == []
    assert result.message == (
        "Persona: Executive\nResponsibilities: Strategic planning, Decision making, Delegation\nFatigue: 1"
    )


def test_remove_and_question(hub):
    hub.dispatch("a", hat("pirate"))
    answer = hub.dispatch("a", {"kind": "question", "value": "Can I expense a parrot?"})
    assert "Finance Manager" in answer.actions[0][1]
    assert answer.status["fatigue_level"] == 1
    removed = hub.dispatch("a", REMOVE)
    assert (removed.message, removed.actions) == ("Hat removed.", [])
    assert removed.status["active_hat"] == ""
    assert removed.status["responsibilities"] == TEST_HATS["pirate"]["capabilities"]


def test_listeners_hear_everything_until_they_unsubscribe(hub):
    heard, other = [], []

    def broken(result):
        raise RuntimeError("listener fell over")

    hub.subscribe(broken)
    unsubscribe = hub.subscribe(heard.append)
    hub.subscribe(other.append)
    first = hub.dispatch("a", hat("crown"))
    unsubscribe()
    unsubscribe()  # harmless twice
    second = hub.dispatch("a", hat("pirate"))
    assert heard == [first]
    assert other == [first, second]


def test_robot_rehearsal_with_fake_devices(hub):
    robot = RecordingOutput()
    heard = []
    hub.attach_output("robot", make_player(robot))
    hub.subscribe(heard.append)
    ScriptedInput([hat(name) for name in TEST_HATS]).run(hub.dispatcher("robot"))
    assert robot.played[-1] == ("say", FINALE)
    assert [kind for kind, _ in robot.played].count("move") == 4
    assert [result.session_id for result in heard] == ["robot"] * 3

    before = list(robot.played)
    hub.dispatch("someone-else", hat("crown"))
    assert robot.played == before


def test_dispatcher_returns_the_message(hub):
    dispatch = hub.dispatcher("robot")
    assert dispatch(hat("crown")) is None
    assert dispatch(REMOVE) == "Hat removed."


def test_a_failing_output_is_logged_and_state_is_kept(hub, caplog):
    def broken(actions):
        raise RuntimeError("robot unplugged")

    hub.attach_output("robot", broken)
    result = hub.dispatch("robot", hat("crown"))
    assert result.status["fatigue_level"] == 1
    assert hub.status("robot")["active_hat"] == "crown"
    assert "robot unplugged" in caplog.text


def test_state_survives_a_restart_on_a_sqlite_file(tmp_path):
    path = str(tmp_path / "t.sqlite3")
    first = open_checkpointer(path)
    hub = SessionHub(build_graph(modes=TEST_MODES, checkpointer=first.saver), threshold=3)
    hub.dispatch("a", hat("crown"))
    hub.dispatch("a", hat("pirate"))
    first.close()
    first.close()  # harmless twice

    second = open_checkpointer(path)
    try:
        hub = SessionHub(build_graph(modes=TEST_MODES, checkpointer=second.saver), threshold=3)
        assert hub.status("a")["fatigue_level"] == 2
        result = hub.dispatch("a", hat("chef"))
        assert result.actions[-1] == ("say", FINALE)
        assert hub.dispatch("a", RESET).status["fatigue_level"] == 0
    finally:
        second.close()


def test_memory_checkpointer_has_no_connection():
    checkpointer = open_checkpointer(":memory:")
    assert checkpointer.connection is None
    checkpointer.close()


def test_concurrent_dispatches_on_one_session_are_serialised(hub):
    results, errors = [], []

    def worker(index):
        try:
            for turn in range(4):
                results.append(hub.dispatch("a", hat("crown" if (index + turn) % 2 else "pirate")))
        except Exception as exc:  # pragma: no cover - only on failure
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(index,)) for index in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert errors == []
    assert len(results) == 32
    accepted = [result for result in results if result.actions]
    assert hub.status("a")["switch_count"] == len(accepted)


def test_reset_stands_the_robot_back_up(hub):
    robot = RecordingOutput()
    hub.attach_output("robot", make_player(robot))
    for name in TEST_HATS:
        hub.dispatch("robot", hat(name))
    assert robot.played[-1] == ("say", FINALE)
    hub.dispatch("robot", RESET)
    assert robot.played[-1] == ("move", "upright")
