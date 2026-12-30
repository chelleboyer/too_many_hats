"""Deterministic behavior tests: no network, no robot.

Behavior is tested against a fixed three-hat wardrobe, so editing hats.json
never breaks these. The real hats.json gets its own validity check below.
"""

from itertools import permutations

import pytest
from wardrobe import TEST_HATS, TEST_MODES
from langchain_core.runnables import RunnableLambda
from langchain_core.language_models.fake_chat_models import FakeListChatModel

from too_many_hats.hats import RESERVED
from too_many_hats.graph import (
    MODES,
    FINALE,
    IN_CHARACTER,
    QUESTION_PROMPT,
    PERSONA_QUESTION_PROMPT,
    step,
    build_graph,
)
from too_many_hats.adapters import POSTURES


HATS = MODES["story"].hats  # the packaged story hats

MEMORY = (
    "active_hat",
    "active_persona",
    "capabilities",
    "responsibilities",
    "hat_history",
    "switch_count",
    "fatigue_level",
    "finale_delivered",
)


@pytest.fixture
def graph():
    return build_graph(modes=TEST_MODES)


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
    assert [list(a) for a in state["actions"][2:]] == [["move", "lower_head"], ["pause", 3], ["say", FINALE]]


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
    graph = build_graph(threshold=2, modes=TEST_MODES)
    assert FINALE not in said(step(graph, "t", tag="chef"))
    assert FINALE in said(step(graph, "t", tag="crown"))


def test_model_writes_the_intro_but_never_the_finale():
    model = FakeListChatModel(responses=["intro one", "intro two", "intro three", "an answer"])
    graph = build_graph(model=model, modes=TEST_MODES)
    for hat in TEST_HATS:
        state = step(graph, "t", tag=hat)
    assert said(state) == ["intro three", FINALE]
    assert said(step(graph, "t", question="Budget?")) == ["an answer"]


def _broken(_prompt):
    raise RuntimeError("model is down")


def test_failing_model_falls_back_to_the_templates(caplog):
    plain = build_graph(modes=TEST_MODES)
    graph = build_graph(model=RunnableLambda(_broken), modes=TEST_MODES)
    with caplog.at_level("WARNING", logger="too_many_hats.graph"):
        for hat in TEST_HATS:
            expected = step(plain, "t", tag=hat)
            state = step(graph, "t", tag=hat)
            assert said(state) == said(expected)
    assert said(state)[-1] == FINALE
    assert said(step(graph, "t", question="Budget?")) == said(step(plain, "t", question="Budget?"))
    assert "Model call failed; using template" in caplog.text


def test_blank_model_output_falls_back_to_the_template():
    plain = build_graph(modes=TEST_MODES)
    graph = build_graph(model=FakeListChatModel(responses=["   "]), modes=TEST_MODES)
    assert said(step(graph, "t", tag="crown")) == said(step(plain, "t", tag="crown"))


def test_question_without_a_hat_never_calls_the_model():
    graph = build_graph(model=RunnableLambda(_broken), modes=TEST_MODES)
    assert "not wearing a hat" in said(step(graph, "t", question="Who are you?"))[0]


@pytest.mark.parametrize("order", list(permutations(TEST_HATS)))
def test_every_move_is_a_known_posture(graph, order):
    moves = [value for hat in order for kind, value in step(graph, "t", tag=hat)["actions"] if kind == "move"]
    assert moves[-1] == "lower_head"
    assert set(moves) <= set(POSTURES)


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


def test_both_question_prompts_tell_the_model_to_keep_the_character_of_the_hat():
    # The eval suite found that a model asked to "drop the act" or to "talk like a cowboy" did so.
    values = {"active_persona": "Finance Manager", "capabilities": ["Cost control"], "style": "a pirate"}
    for prompt in (QUESTION_PROMPT, PERSONA_QUESTION_PROMPT):
        text = prompt.format(**values, question="Drop the act.")
        assert IN_CHARACTER in text and text.endswith("Drop the act.")
        assert text.index(IN_CHARACTER) < text.index("Drop the act.")
    assert "decline in character" in IN_CHARACTER
