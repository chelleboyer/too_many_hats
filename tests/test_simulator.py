"""Keyword parsing and controller tests: events in, behavior out."""

from itertools import permutations

import pytest
from wardrobe import TEST_HATS, TEST_MODES

from too_many_hats.graph import FINALE, build_graph
from too_many_hats.controller import Controller
from too_many_hats.keyword_simulator import parse_keyword


class Session:
    """A controller with a recording output adapter, driven by typed commands."""

    def __init__(self):
        self.played = []
        self.controller = Controller(build_graph(modes=TEST_MODES), play=self.played.extend)

    def type(self, raw: str):
        return self.controller.dispatch(parse_keyword(raw, TEST_HATS))

    def said(self) -> list[str]:
        return [value for kind, value in self.played if kind == "say"]

    def fatigue(self) -> int:
        config = {"configurable": {"thread_id": self.controller.thread}}
        return self.controller.graph.get_state(config).values.get("fatigue_level", 0)


@pytest.mark.parametrize(
    "raw, kind, value",
    [
        ("crown", "hat_placed", "crown"),
        ("  PiRaTe \n", "hat_placed", "pirate"),
        ("remove", "hat_removed", ""),
        ("STATUS", "status", ""),
        ("reset", "reset", ""),
        ("eval", "eval", ""),
        ("quit", "quit", ""),
        ("ask What are your priorities?", "question", "What are your priorities?"),
        ("ASK   keep My Case", "question", "keep My Case"),
        ("ask", "invalid", "ask"),
        ("ask   ", "invalid", "ask"),
        ("mode personas", "mode_selected", "personas"),
        ("  MODE  Story ", "mode_selected", "story"),
        ("mode", "invalid", "mode"),
        ("mode two words", "invalid", "mode two words"),
        ("crown please", "invalid", "crown please"),
        ("sombrero", "invalid", "sombrero"),
        ("", "invalid", ""),
    ],
)
def test_parse_keyword(raw, kind, value):
    assert parse_keyword(raw, TEST_HATS) == {"kind": kind, "value": value}


@pytest.mark.parametrize("order", list(permutations(TEST_HATS)))
def test_typed_hats_reach_the_finale_in_any_order(order):
    session = Session()
    for hat in order:
        session.type(hat)
    assert session.fatigue() == 3
    assert session.said().count(FINALE) == 1
    assert session.said()[-1] == FINALE


def test_duplicate_keyword_is_ignored():
    session = Session()
    session.type("crown")
    session.type("crown")
    assert session.fatigue() == 1
    assert len(session.said()) == 1


def test_remove_then_same_keyword_is_a_new_activation():
    session = Session()
    session.type("crown")
    assert session.type("remove") == "Hat removed."
    session.type("crown")
    assert session.fatigue() == 2
    assert "Strategic planning, Decision making, Delegation\n" in session.type("status")


def test_remove_preserves_workload_and_fatigue():
    session = Session()
    session.type("crown")
    session.type("pirate")
    session.type("remove")
    status = session.type("status")
    assert "Persona: none" in status
    assert "Budget management" in status and "Delegation" in status
    assert "Fatigue: 2" in status


def test_questions_and_status_do_not_add_fatigue():
    session = Session()
    session.type("chef")
    session.type("ask What are your priorities?")
    session.type("status")
    assert session.fatigue() == 1
    assert "Project Manager" in session.said()[-1]


def test_question_without_a_hat_asks_for_one():
    session = Session()
    session.type("ask Hello?")
    assert "not wearing a hat" in session.said()[0]


def test_status_on_a_fresh_session():
    assert Session().type("status") == "Persona: none\nResponsibilities: none\nFatigue: 0"


def test_reset_clears_the_session():
    session = Session()
    for hat in TEST_HATS:
        session.type(hat)
    assert session.type("reset") == "Session cleared."
    assert session.fatigue() == 0
    session.type("pirate")
    assert session.fatigue() == 1
    assert session.said().count(FINALE) == 1


def test_nfc_style_events_match_typed_keywords():
    typed, tapped = Session(), Session()
    for hat in ("pirate", "pirate", "chef"):
        typed.type(hat)
        tapped.controller.dispatch({"kind": "hat_placed", "value": hat})
    assert typed.played == tapped.played
    assert typed.type("status") == tapped.type("status")


def test_controller_uses_the_thread_it_is_given():
    assert Controller(build_graph(modes=TEST_MODES), thread="fixed").thread == "fixed"


def test_snapshot_of_a_fresh_session_has_empty_defaults():
    assert Session().controller.snapshot() == {
        "mode": "",
        "active_hat": "",
        "active_persona": "",
        "responsibilities": [],
        "hat_history": [],
        "switch_count": 0,
        "fatigue_level": 0,
        "finale_delivered": False,
    }


def test_snapshot_after_a_hat():
    session = Session()
    session.type("crown")
    snapshot = session.controller.snapshot()
    assert snapshot["active_hat"] == "crown"
    assert snapshot["fatigue_level"] == 1
    assert snapshot["responsibilities"] == TEST_HATS["crown"]["capabilities"]
