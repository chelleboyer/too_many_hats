"""A hat's own gesture, its own way of introducing itself, and the style a model answers in."""

import pytest
from langchain_core.runnables import RunnableLambda
from langchain_core.language_models.fake_chat_models import FakeListChatModel

from too_many_hats.hats import Mode, validate_hats
from too_many_hats.graph import MODES, FINALE, step, build_graph
from too_many_hats.adapters import RESTING, GESTURES, POSTURES


PIRATE = {
    "persona": "Finance Manager",
    "capabilities": ["Budget management", "Cost control"],
    "gesture": "swagger",
    "intro": "Arr! I be the Finance Manager.",
    "style": "a swaggering pirate captain",
}
CLERK = {"persona": "Clerk", "capabilities": ["Filing"]}
MODES_WITH_CHARACTER = {"story": Mode("story", "Story", "story", {"pirate": PIRATE, "clerk": CLERK})}


def spying_model(seen, answer="A model line."):
    def spy(prompt):
        seen.append(prompt.to_string())
        return prompt

    return RunnableLambda(spy) | FakeListChatModel(responses=[answer])


def moves(state):
    return [value for kind, value in state["actions"] if kind == "move"]


def said(state):
    return [value for kind, value in state["actions"] if kind == "say"]


def test_a_story_hat_plays_its_gesture_and_then_the_posture_for_its_fatigue():
    graph = build_graph(modes=MODES_WITH_CHARACTER)
    assert moves(step(graph, "t", tag="pirate")) == ["swagger", "upright"]
    assert moves(step(graph, "t", tag="clerk")) == ["head_tilt"]  # no gesture of its own
    assert moves(step(graph, "t", tag="pirate")) == ["swagger", "droop", "lower_head"]


def test_a_hats_own_intro_is_used_word_for_word_and_still_counts_the_workload():
    graph = build_graph(modes=MODES_WITH_CHARACTER)
    step(graph, "t", tag="clerk")
    assert said(step(graph, "t", tag="pirate")) == [
        "Arr! I be the Finance Manager. Apparently, I'm still responsible for filing."
    ]


def test_a_model_never_rewrites_a_hats_own_intro_but_writes_the_others_in_their_style():
    seen = []
    graph = build_graph(model=spying_model(seen), modes=MODES_WITH_CHARACTER)
    assert said(step(graph, "t", tag="pirate")) == ["Arr! I be the Finance Manager."]
    assert seen == []
    assert said(step(graph, "t", tag="clerk")) == ["A model line."]
    assert "Speak in the manner of a Clerk." in seen[0]


def test_a_model_answers_a_story_question_in_the_hats_style():
    seen = []
    graph = build_graph(model=spying_model(seen, "Arr, aye."), modes=MODES_WITH_CHARACTER)
    step(graph, "t", tag="pirate")
    assert said(step(graph, "t", question="Can I expense a parrot?")) == ["Arr, aye."]
    assert "Speak in the manner of a swaggering pirate captain." in seen[0] and "parrot" in seen[0]


def test_a_story_gesture_must_be_a_known_posture():
    assert validate_hats({"pirate": dict(PIRATE)})
    with pytest.raises(ValueError, match="pirate.*gesture"):
        validate_hats({"pirate": {**PIRATE, "gesture": "moonwalk"}})
    with pytest.raises(ValueError, match="pirate.*intro"):
        validate_hats({"pirate": {**PIRATE, "intro": " "}})


def test_postures_are_resting_ones_and_gestures():
    assert POSTURES == RESTING + GESTURES and not set(RESTING) & set(GESTURES)


def test_every_packaged_hat_has_a_gesture_of_its_own_and_speaks_in_character():
    hats = {name: hat for mode in MODES.values() for name, hat in mode.hats.items()}
    gestures = [hat["gesture"] for hat in hats.values()]
    assert set(gestures) <= set(GESTURES) and len(set(gestures)) == len(gestures)
    for name, hat in MODES["story"].hats.items():
        assert hat["persona"] in hat["intro"], name  # the job is still said out loud
        assert hat.get("style"), name


def test_the_packaged_story_still_ends_with_the_finale_and_the_tired_postures():
    graph = build_graph()
    played = [tuple(action) for name in MODES["story"].hats for action in step(graph, "t", tag=name)["actions"]]
    assert [value for kind, value in played if kind == "move"] == [
        "regal",
        "upright",
        "swagger",
        "head_tilt",
        "flourish",
        "droop",
        "lower_head",
    ]
    assert played[-2:] == [("pause", 3), ("say", FINALE)]
    assert "Arr! I be the Finance Manager." in played[5][1] and "strategic planning" in played[5][1]
