"""Deterministic behavior tests: no network, no robot.

Behavior is tested against a fixed three-hat wardrobe, so editing hats.json
never breaks these. The real hats.json gets its own validity check below.
"""

from itertools import permutations

import pytest
from langchain_core.language_models.fake_chat_models import FakeListChatModel

from graph import FINALE, HATS, build_graph, step

# Fixed wardrobe for behavior tests, independent of hats.json.
TEST_HATS = {
    "crown": {"persona": "Executive", "capabilities": ["Strategic planning", "Decision making", "Delegation"]},
    "pirate": {"persona": "Finance Manager", "capabilities": ["Budget management", "Cost control"]},
    "chef": {"persona": "Project Manager", "capabilities": ["Resource allocation", "Deadline management"]},
}
RESERVED = {"remove", "status", "eval", "reset", "quit", "ask"}

MEMORY = ("active_hat", "active_persona", "capabilities", "responsibilities",
          "hat_history", "switch_count", "fatigue_level", "finale_delivered")


@pytest.fixture
def graph():
    return build_graph(hats=TEST_HATS)


def said(state) -> list[str]:
    return [value for kind, value in state["actions"] if kind == "say"]


def memory(state) -> dict:
    return {key: state.get(key) for key in MEMORY}


@pytest.mark.parametrize("order", list(permutations(TEST_HATS)))
def test_any_order_reaches_the_same_finale(graph, order):
    for count, hat in enumerate(order, start=1):
        state = step(graph, "t", tag=hat)
        assert state["active_persona"] == TEST_HATS[hat]["persona"]
        assert TEST_HATS[hat]["persona"] in said(state)[0]
        assert (FINALE in said(state)) == (count == 3)

    assert state["fatigue_level"] == 3
    assert sorted(state["responsibilities"]) == sorted(
        cap for hat in TEST_HATS.values() for cap in hat["capabilities"]
    )


def test_finale_follows_intro_with_head_drop_and_pause(graph):
    for hat in TEST_HATS:
        state = step(graph, "t", tag=hat)
    kinds = [kind for kind, _ in state["actions"]]
    assert kinds == ["move", "say", "move", "pause", "say"]
    assert [list(a) for a in state["actions"][2:]] == [
        ["move", "lower_head"], ["pause", 3], ["say", FINALE]
    ]


def test_finale_is_delivered_once_per_session(graph):
    for hat in [*TEST_HATS, "crown", "pirate"]:
        state = step(graph, "t", tag=hat)
    assert FINALE not in said(state)
    assert state["fatigue_level"] == 5


def test_posture_tracks_fatigue(graph):
    postures = [step(graph, "t", tag=hat)["actions"][0][1] for hat in TEST_HATS]
    assert postures == ["upright", "head_tilt", "droop"]


def test_repeated_read_of_attached_hat_is_ignored(graph):
    before = step(graph, "t", tag="crown")
    after = step(graph, "t", tag="crown")
    assert after["actions"] == []
    assert memory(after) == memory(before)


def test_remove_and_reattach_adds_fatigue_not_responsibilities(graph):
    before = step(graph, "t", tag="crown")
    removed = step(graph, "t")
    assert removed["active_hat"] == "" and removed["actions"] == []
    after = step(graph, "t", tag="crown")
    assert after["fatigue_level"] == 2
    assert after["responsibilities"] == before["responsibilities"]


def test_returning_to_a_worn_hat_adds_fatigue_not_responsibilities(graph):
    step(graph, "t", tag="crown")
    before = step(graph, "t", tag="pirate")
    after = step(graph, "t", tag="crown")
    assert after["fatigue_level"] == 3
    assert after["responsibilities"] == before["responsibilities"]


def test_unknown_tag_changes_nothing(graph):
    before = step(graph, "t", tag="crown")
    after = step(graph, "t", tag="sombrero")
    assert after["actions"] == []
    assert memory(after) == memory(before)


def test_unknown_tag_on_a_fresh_session(graph):
    assert step(graph, "t", tag="sombrero")["actions"] == []


def test_questions_do_not_add_fatigue(graph):
    before = step(graph, "t", tag="pirate")
    after = step(graph, "t", question="Can I expense a parrot?")
    assert "Finance Manager" in said(after)[0]
    assert memory(after) == memory(before)


def test_question_without_a_hat(graph):
    state = step(graph, "t", question="Who are you?")
    assert "not wearing a hat" in said(state)[0]
    assert not state.get("switch_count")


def test_sessions_do_not_leak(graph):
    for hat in TEST_HATS:
        step(graph, "a", tag=hat)
    fresh = step(graph, "b", tag="chef")
    assert fresh["fatigue_level"] == 1
    assert fresh["responsibilities"] == TEST_HATS["chef"]["capabilities"]
    assert FINALE not in said(fresh)


def test_threshold_is_configurable():
    graph = build_graph(threshold=2, hats=TEST_HATS)
    assert FINALE not in said(step(graph, "t", tag="chef"))
    assert FINALE in said(step(graph, "t", tag="crown"))


def test_model_writes_the_intro_but_never_the_finale():
    model = FakeListChatModel(responses=["intro one", "intro two", "intro three", "an answer"])
    graph = build_graph(model=model, hats=TEST_HATS)
    for hat in TEST_HATS:
        state = step(graph, "t", tag=hat)
    assert said(state) == ["intro three", FINALE]
    assert said(step(graph, "t", question="Budget?")) == ["an answer"]


@pytest.mark.parametrize("name", HATS)
def test_hats_json_entry_is_valid(name):
    hat = HATS[name]
    assert name == name.strip().casefold() and " " not in name, "use a single lowercase word"
    assert name not in RESERVED, "clashes with a simulator command"
    assert isinstance(hat.get("persona"), str) and hat["persona"].strip()
    caps = hat.get("capabilities")
    assert isinstance(caps, list) and caps and all(isinstance(c, str) and c.strip() for c in caps)


def test_every_real_hat_can_be_worn():
    graph = build_graph(threshold=len(HATS))
    for hat in HATS:
        state = step(graph, "t", tag=hat)
        assert HATS[hat]["persona"] in said(state)[0]
    assert said(state)[-1] == FINALE
    assert state["fatigue_level"] == len(HATS)
