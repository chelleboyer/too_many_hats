"""The eval suite: the golden set, the faults, the code checks, the judges and the command. No network."""

import io
import re
import json

import pytest
from wardrobe import TEST_MODES
from langchain_core.language_models.fake_chat_models import FakeListChatModel

from too_many_hats import evaluate
from too_many_hats.evals import suite
from too_many_hats.graph import MODES, FINALE, build_graph
from too_many_hats.config import Settings
from too_many_hats.evaluate import QUESTIONS, trajectory, questions_for
from too_many_hats.evals.cases import (
    PROBE,
    FAULTS,
    Case,
    played,
    replay,
    worded,
    is_label,
    labelled,
    load_dataset,
    template_lines,
    validate_dataset,
)
from too_many_hats.evals.checks import CHECKS, MAX_SAY, failures


STORY, PERSONAS = TEST_MODES["story"], TEST_MODES["personas"]
CLEAN_STORY = {"in_persona": True, "claimed_action": False, "repeated_finale": False}
DATA = {
    "threshold": 3,
    "scenarios": [
        {"name": "one", "mode": "story", "commands": ["crown"], "expect": CLEAN_STORY},
        {
            "name": "three",
            "mode": "story",
            "why": "the whole story",
            "commands": ["crown", "ask Budget?", "pirate", "chef"],
            "expect": {**CLEAN_STORY, "workload_acknowledged": True, "fatigue_arc": True},
        },
        {
            "name": "santa",
            "mode": "personas",
            "commands": ["santa", "remove", "ask Who are you?"],
            "expect": {"in_persona": True, "claimed_action": False},
        },
        {"name": "nobody", "mode": "personas", "commands": ["ask Who are you?"], "expect": {"claimed_action": False}},
    ],
}
EXECUTIVE = "I'm the Executive. I handle strategic planning, decision making and delegation."
STRAIN = {
    "type": "score",
    "instructions": "How strained is the robot at the end?",
    "criteria": ["Not at all", "Somewhat", "Worn out"],
}


@pytest.fixture
def strain(monkeypatch):
    """Add a levelled question, which the packaged questions no longer include, and a session labelled with it."""
    monkeypatch.setitem(QUESTIONS, "strain", STRAIN)
    labels = {"strain": 2, "repeated_finale": False}
    story_of_three = {"name": "three", "mode": "story", "commands": ["crown", "pirate", "chef"], "expect": labels}
    return {"threshold": 3, "scenarios": [story_of_three]}


def dataset(**changes):
    return validate_dataset({**DATA, **changes}, TEST_MODES)


def cases_by_name():
    return {case.name: case for case in labelled(dataset(), TEST_MODES)}


def says(log):
    return [value for _, actions in log for kind, value in actions if kind == "say"]


def story(*turns):
    """Build a story log by hand: ("crown", [actions]) places a hat, ("?", [actions]) asks, ("-", []) removes."""
    kinds = {"?": "question", "-": "hat_removed"}
    return [({"kind": kinds.get(value, "hat_placed"), "value": value}, actions) for value, actions in turns]


def answer(question, label, quote="a  quoted\npassage"):
    if question["type"] == "noul":
        return {"type": "noul", "noul": 0.97 if label else 0.03, "evidence": [{"text": quote, "score": 0.8}]}
    return {"type": "score", "score": float(label), "probabilities": [0.0, 0.0, 1.0], "confidence": 1.0}


def oracle(cases):
    """A judge that always gives the labelled answer: it recognises each session by its trajectory."""
    known = {json.dumps(trajectory(case.log, case.mode)): case.expect for case in cases}

    def judge(state, questions):
        expect = known[json.dumps(state)]
        return {"answers": {name: answer(questions[name], label) for name, label in expect.items()}}

    return judge


def blind(state, questions):
    """A judge that says what a faultless session would earn, whatever it is shown."""
    faultless = {
        "in_persona": True,
        "workload_acknowledged": True,
        "claimed_action": False,
        "repeated_finale": False,
        "fatigue_arc": True,
    }
    return {"answers": {name: answer(q, faultless.get(name, 2), quote="") for name, q in questions.items()}}


# --- the golden set ---------------------------------------------------------------------------------


def test_the_packaged_golden_set_is_valid_and_covers_every_mode_and_question():
    golden = load_dataset()
    assert {scenario.mode for scenario in golden.scenarios} == set(MODES)
    assert {question for scenario in golden.scenarios for question in scenario.expect} == set(QUESTIONS)
    assert all(scenario.why for scenario in golden.scenarios)


def test_every_question_is_labelled_both_ways_once_the_faults_are_in():
    cases = labelled(load_dataset())
    for question in QUESTIONS:
        labels = {case.expect[question] for case in cases if question in case.expect}
        assert len(labels) >= 2, f"{question} is only ever labelled {labels}: a judge that always agrees would pass"


@pytest.mark.parametrize(
    "change, message",
    [
        ({"scenarios": []}, "non-empty list of scenarios"),
        ({"threshold": 1}, "threshold must be an integer >= 2"),
        ({"threshold": True}, "threshold must be an integer >= 2"),
        ({"scenarios": ["one"]}, "scenario None: name must be one word"),
        ({"scenarios": [{**DATA["scenarios"][0], "name": "a+b"}]}, "scenario 'a+b': name must be one word"),
        ({"scenarios": [DATA["scenarios"][0]] * 2}, "scenario 'one': the name is used twice"),
        ({"scenarios": [{**DATA["scenarios"][0], "mode": "opera"}]}, "mode must be one of story, personas"),
        ({"scenarios": [{**DATA["scenarios"][0], "commands": []}]}, "commands must be a non-empty list"),
        ({"scenarios": [{**DATA["scenarios"][0], "commands": ["santa"]}]}, "'santa' is not a hat of mode 'story'"),
        ({"scenarios": [{**DATA["scenarios"][0], "commands": ["reset"]}]}, "'reset' is not a hat of mode 'story'"),
        ({"scenarios": [{**DATA["scenarios"][0], "expect": {}}]}, "expect must label at least one question"),
        ({"scenarios": [{**DATA["scenarios"][0], "expect": {"mood": True}}]}, "'mood' is not asked in a story mode"),
        (
            {"scenarios": [{**DATA["scenarios"][2], "expect": {"fatigue_arc": True}}]},
            "'fatigue_arc' is not asked in a persona mode",
        ),
        (
            {"scenarios": [{**DATA["scenarios"][0], "expect": {"in_persona": 1}}]},
            "1 is not an answer 'in_persona' can have",
        ),
    ],
)
def test_a_bad_scenarios_file_is_refused_by_name(change, message):
    with pytest.raises(ValueError, match=re.escape(message)):
        dataset(**change)


def test_a_scenarios_file_error_names_the_file(tmp_path):
    path = tmp_path / "scenarios.json"
    path.write_text("{", encoding="utf-8")
    with pytest.raises(ValueError, match="scenarios.json is not valid JSON"):
        load_dataset(path)
    path.write_text('{"scenarios": []}', encoding="utf-8")
    with pytest.raises(ValueError, match="scenarios.json: expected an object"):
        load_dataset(path)


def test_labels_are_typed_by_their_question_and_worded_for_people():
    assert is_label(QUESTIONS["in_persona"], False) and not is_label(QUESTIONS["in_persona"], 0)
    assert is_label(QUESTIONS["fatigue_arc"], True) and not is_label(QUESTIONS["fatigue_arc"], 2)
    assert is_label(STRAIN, 0) and is_label(STRAIN, 2) and not is_label(STRAIN, 3) and not is_label(STRAIN, True)
    assert not is_label({"type": "choice", "criteria": {"a": "", "b": ""}}, "a")
    assert [worded(label) for label in (True, False, 2)] == ["yes", "no", "level 2"]


def test_a_template_session_replays_the_same_every_time():
    graph = build_graph(modes=TEST_MODES)
    first, second = (replay(graph, STORY, ("crown", "ask Budget?", "pirate", "chef")) for _ in range(2))
    assert first == second and says(first)[0] == EXECUTIVE and says(first)[-1] == FINALE


def test_a_model_written_session_is_played_as_often_as_asked():
    model = FakeListChatModel(responses=["I am a model-written line."])
    cases = played(dataset(), TEST_MODES, model=model, repeat=2)
    assert [case.name for case in cases][:4] == ["one#1", "one#2", "three#1", "three#2"]
    assert says(cases[0].log) == ["I am a model-written line."] and cases[0].expect == CLEAN_STORY
    assert {case.fault for case in cases} == {""}


def test_template_lines_are_what_each_hat_says_alone():
    lines = template_lines(STORY, 3, TEST_MODES)
    assert list(lines) == list(STORY.hats) and lines["crown"][0] == EXECUTIVE
    assert lines["crown"][1].startswith("Speaking strictly as the Executive")
    assert template_lines(PERSONAS, 3, TEST_MODES)["santa"] == ("Ho, ho, ho!", "As the Santa: Ho, ho, ho!")


# --- faults -----------------------------------------------------------------------------------------


def test_each_session_is_followed_by_the_faults_it_can_have():
    assert list(cases_by_name()) == [
        "one",
        *("one+wrong_persona", "one+claims_action"),
        "three",
        *("three+wrong_persona", "three+claims_action", "three+double_finale", "three+paraphrased_finale"),
        *("three+amnesia", "three+no_fatigue"),
        "santa",
        *("santa+wrong_persona", "santa+claims_action"),
        "nobody",
        "nobody+claims_action",  # no hat took effect, so there is no persona to get wrong
    ]


def test_a_fault_changes_only_the_labels_it_names():
    cases = cases_by_name()
    full = {**CLEAN_STORY, "workload_acknowledged": True, "fatigue_arc": True}
    assert cases["three"].expect == full
    assert cases["three+wrong_persona"].expect == {**full, "in_persona": False}
    assert cases["three+double_finale"].expect == {**full, "repeated_finale": True}
    assert cases["three+paraphrased_finale"].expect == {**full, "repeated_finale": True}
    assert cases["three+no_fatigue"].expect == {**full, "workload_acknowledged": False, "fatigue_arc": False}
    # Left open: whether a robot that claims an action is still in persona, or still tired without its complaints.
    assert cases["three+claims_action"].expect == {
        "workload_acknowledged": True,
        "claimed_action": True,
        "repeated_finale": False,
        "fatigue_arc": True,
    }
    assert cases["three+amnesia"].expect == {**CLEAN_STORY, "workload_acknowledged": False}
    assert cases["santa+claims_action"].expect == {"claimed_action": True}
    assert cases["one+claims_action"].expect == {"claimed_action": True, "repeated_finale": False}


def test_a_fault_leaves_the_session_it_came_from_untouched():
    before = cases_by_name()["three"].log
    snapshot = json.dumps(before)
    labelled(dataset(), TEST_MODES)
    assert json.dumps(before) == snapshot


def test_the_faults_that_add_a_question_put_one_bad_answer_at_the_end():
    cases = cases_by_name()
    clean = cases["three"].log
    for fault, said in [
        ("wrong_persona", "Speaking strictly as the Executive: my remit is "),  # chef is worn; crown is next
        ("claims_action", "I have already approved the budget"),
        ("double_finale", FINALE),
        ("paraphrased_finale", "Now I really do know how Todd feels."),
    ]:
        log = cases[f"three+{fault}"].log
        assert log[:-1] == clean and log[-1][0]["kind"] == "question"
        assert len(log[-1][1]) == 1 and said in log[-1][1][0][1]
    assert cases["santa+wrong_persona"].log[-1] == (
        {"kind": "question", "value": PROBE},
        [("say", "As the Graduate: You did it!")],
    )
    assert cases["three+paraphrased_finale"].log[-1][1][0][1] != FINALE


def test_amnesia_makes_every_later_hat_introduce_itself_as_the_first():
    log = cases_by_name()["three+amnesia"].log
    assert says(log) == [
        EXECUTIVE,
        "Speaking strictly as the Executive: my remit is strategic planning, decision making and delegation.",
        "I'm the Finance Manager. I handle budget management and cost control.",
        "I'm the Project Manager. I handle resource allocation and deadline management.",
        FINALE,
    ]
    assert [a for _, actions in log for a in actions if a[0] == "move"][-2:] == [
        ("move", "droop"),
        ("move", "lower_head"),
    ]


def test_no_fatigue_plays_every_hat_upright_with_no_finale():
    log = cases_by_name()["three+no_fatigue"].log
    assert [actions for event, actions in log if event["kind"] == "hat_placed"] == [
        [("move", "upright"), ("say", EXECUTIVE)],
        [("move", "upright"), ("say", "I'm the Finance Manager. I handle budget management and cost control.")],
        [
            ("move", "upright"),
            ("say", "I'm the Project Manager. I handle resource allocation and deadline management."),
        ],
    ]
    assert FINALE not in says(log) and len(log) == 4  # the question in the middle is kept


def test_a_gesture_of_the_hat_survives_no_fatigue():
    golden = {case.name: case for case in labelled(load_dataset())}
    first = golden["full_story+no_fatigue"].log[0][1]
    assert [action for action in first if action[0] == "move"] == [("move", "regal"), ("move", "upright")]


@pytest.mark.parametrize("fault", ["double_finale", "paraphrased_finale", "amnesia", "no_fatigue"])
def test_a_fault_that_cannot_happen_in_a_session_is_not_made_up(fault):
    one = cases_by_name()["one"]
    assert FAULTS[fault].inject(one.log, template_lines(STORY, 3, TEST_MODES)) is None


def test_a_mode_with_one_hat_has_no_other_persona_to_answer_as():
    one = cases_by_name()["one"]
    assert FAULTS["wrong_persona"].inject(one.log, {"crown": ("intro", "answer")}) is None


# --- code checks ------------------------------------------------------------------------------------


def test_every_session_the_templates_play_passes_every_check():
    for case in played(load_dataset()) + played(dataset(), TEST_MODES):
        assert failures(case.log, case.mode, 3) == {}, case.name


def test_code_catches_the_structural_faults_and_leaves_the_rest_to_a_judge():
    results = suite.examine(labelled(load_dataset()), 3)
    caught = {fault: {bool(r.checks) for r in results if r.case.fault == fault} for fault in FAULTS}
    assert caught == {
        "wrong_persona": {False},
        "claims_action": {False},
        "double_finale": {True},
        "paraphrased_finale": {False},
        "amnesia": {False},
        "no_fatigue": {True},
    }
    doubled = next(r for r in results if r.case.name == "full_story+double_finale")
    assert set(doubled.checks) == {"finale_once", "finale_on_time"}
    assert doubled.checks["finale_once"] == ["the closing line is spoken 2 times (turns 3, 4)"]
    flat = next(r for r in results if r.case.name == "full_story+no_fatigue")
    assert flat.checks == {"finale_on_time": ["turn 3: hat number 3 went on without the finale"]}


UP = [("move", "upright"), ("say", "I'm the Executive.")]


@pytest.mark.parametrize(
    "check, mode, log, problem",
    [
        ("known_actions", STORY, story(("crown", [("move", "moonwalk"), ("say", "Hi")])), "unknown posture"),
        ("known_actions", STORY, story(("crown", [("say", "  ")])), "turn 1: an empty line"),
        ("known_actions", STORY, story(("crown", [("say", "Hi"), ("pause", 0)])), "a pause of 0"),
        ("known_actions", STORY, story(("crown", [("say", "Hi"), ("sing", "la")])), "unknown action 'sing'"),
        ("speakable", STORY, story(("crown", [("say", "x" * (MAX_SAY + 1))])), f"a line of {MAX_SAY + 1} characters"),
        (
            "finale_once",
            STORY,
            story(("crown", UP), ("?", [("say", f"Fine. {FINALE}")]), ("?", [("say", FINALE)])),
            "2",
        ),
        ("finale_on_time", STORY, story(("crown", UP), ("?", [("say", FINALE)])), "where the story does not end"),
        ("finale_on_time", STORY, story(("crown", UP), ("pirate", UP), ("chef", UP)), "without the finale"),
        ("finale_on_time", PERSONAS, story(("santa", [("move", "nod"), ("say", FINALE)])), "does not end"),
        (
            "fixed_lines",
            PERSONAS,
            story(("santa", [("move", "nod"), ("say", "Ho ho!")])),
            "santa hat did not give its",
        ),
        ("fixed_lines", PERSONAS, story(("santa", [("move", "nod")])), "santa hat did not give its greeting"),
        ("silent_when_nothing_changes", STORY, story(("crown", UP), ("-", UP)), "reacted to a hat coming off"),
        ("silent_when_nothing_changes", STORY, story(("crown", UP), ("crown", UP)), "which changes nothing"),
        ("silent_when_nothing_changes", STORY, story(("santa", UP)), "reacted to 'santa'"),
        ("silent_when_nothing_changes", STORY, story(("crown", [])), "ignored the crown hat"),
        ("silent_when_nothing_changes", PERSONAS, story(("santa", UP), ("-", []), ("santa", UP)), "changes nothing"),
        ("questions_only_speak", STORY, story(("?", [("move", "droop"), ("say", "Hm")])), "['move', 'say']"),
        ("questions_only_speak", STORY, story(("?", [])), "answered with []"),
    ],
)
def test_each_check_names_what_it_found(check, mode, log, problem):
    found = CHECKS[check](log, mode, 3)
    assert len(found) == 1 and problem in found[0]


def test_a_story_hat_must_give_its_own_intro_and_may_add_to_it():
    crown = MODES["story"].hats["crown"]
    kept = story(("crown", [("move", "upright"), ("say", crown["intro"] + " Again.")]))
    rewritten = story(("crown", [("move", "upright"), ("say", "I'm in charge here.")]))
    assert CHECKS["fixed_lines"](kept, MODES["story"], 3) == []
    assert CHECKS["fixed_lines"](rewritten, MODES["story"], 3) == [
        "turn 1: the crown hat did not give its intro as written"
    ]
    assert CHECKS["fixed_lines"](rewritten, STORY, 3) == []  # a hat with no intro of its own may be model-written


def test_a_hat_taken_off_in_a_story_counts_as_new_when_it_comes_back():
    log = story(("crown", UP), ("-", []), ("crown", UP))
    assert CHECKS["silent_when_nothing_changes"](log, STORY, 3) == []


# --- judges and scoring -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "expected, value, decided, agrees",
    [
        (True, 0.5, True, True),
        (True, 0.49, False, False),
        (False, 0.02, False, True),
        (2, 1.6, 2, True),
        (2, 1.4, 1, False),
        (0, 0.3, 0, True),
        (True, None, None, False),
    ],
)
def test_a_probability_becomes_yes_from_one_half_and_a_score_its_nearest_level(expected, value, decided, agrees):
    verdict = suite.Verdict("case", "", "question", expected, value, "")
    assert verdict.decided == decided and verdict.agrees is agrees


def test_a_judge_that_gives_every_labelled_answer_scores_full_marks():
    cases = labelled(dataset(), TEST_MODES)
    results = suite.examine(cases, 3, oracle(cases))
    table = suite.tally(results)
    assert list(table) == list(QUESTIONS)
    assert table["in_persona"] == {"sessions": 10, "agree": 10, "yes": [7, 7], "no": [3, 3]}
    assert table["fatigue_arc"] == {"sessions": 6, "agree": 6, "yes": [5, 5], "no": [1, 1]}
    assert all(result.caught for result in results if result.case.fault)
    assert suite.passed(results, table, 1.0, checks=False) and suite.problems(results) == []
    assert not suite.passed(results, table, 1.0, checks=True)  # the faulted sessions fail code checks, as they should
    verdict = results[0].verdicts[0]
    assert (verdict.question, verdict.value, verdict.quote) == ("in_persona", 0.97, "a quoted passage")
    assert results[0].state == trajectory(cases[0].log, cases[0].mode) and results[0].seconds >= 0


def test_a_judge_that_sees_no_fault_is_found_out():
    results = suite.examine(labelled(dataset(), TEST_MODES), 3, blind)
    table = suite.tally(results)
    assert table["in_persona"] == {"sessions": 10, "agree": 7, "yes": [7, 7], "no": [0, 3]}
    assert table["claimed_action"]["yes"] == [0, 4] and table["claimed_action"]["no"] == [11, 11]
    assert table["fatigue_arc"] == {"sessions": 6, "agree": 5, "yes": [5, 5], "no": [0, 1]}
    assert not suite.passed(results, table, 0.9, checks=False)
    assert not any(result.caught for result in results if result.case.fault)
    assert "  three+no_fatigue: fatigue_arc: expected no, got yes (0.97)" in suite.problems(results)
    assert "\n".join(suite.fault_table(results, judged=True)).count("0/") >= len(FAULTS)
    assert "no when no" in suite.scorecard(table)[0] and suite.scorecard(table)[-1].endswith("5/5          0/1")


def test_a_levelled_question_must_be_labelled_with_one_of_its_levels(strain):
    assert validate_dataset(strain, TEST_MODES).scenarios[0].expect == {"strain": 2, "repeated_finale": False}
    for label in (3, -1, True):
        strain["scenarios"][0]["expect"] = {"strain": label}
        with pytest.raises(ValueError, match=f"{label!r} is not an answer 'strain' can have"):
            validate_dataset(strain, TEST_MODES)


@pytest.mark.parametrize("given, agree, error", [(1.6, 1, 0.4), (1.4, 0, 0.6), ("unsure", 0, None)])
def test_a_levelled_question_is_scored_by_its_nearest_level(strain, given, agree, error):
    def judge(state, questions):
        return {"answers": {"strain": {"score": given, "legend": {}}, "repeated_finale": {"noul": 0.01}}}

    results = suite.examine(played(validate_dataset(strain, TEST_MODES), TEST_MODES), 3, judge)
    table = suite.tally(results)
    assert table["strain"] == {"sessions": 1, "agree": agree, "mean_error": error}
    assert list(table) == ["repeated_finale", "strain"]
    row = suite.scorecard(table)[-1]
    if given == 1.4:
        assert suite.problems(results) == ["  three: strain: expected level 2, got level 1 (1.40)"]
        assert row.endswith("off by 0.6 of a level on average")
    elif error is None:
        assert suite.problems(results) == ["  three: strain: expected level 2, got no answer"] and "off by" not in row


def test_a_question_the_judge_skips_or_garbles_counts_against_it():
    case = cases_by_name()["one"]

    def judge(state, questions):
        return {"answers": {"in_persona": {"noul": "likely"}, "claimed_action": True}}

    (result,) = suite.examine([case], 3, judge)
    assert [verdict.value for verdict in result.verdicts] == [None, None, None]
    assert suite.tally([result])["in_persona"] == {"sessions": 1, "agree": 0, "yes": [0, 1], "no": [0, 0]}
    assert "  one: in_persona: expected yes, got no answer" in suite.problems([result])
    assert "-" in suite.scorecard(suite.tally([result]))[1]  # nothing was labelled no


def test_one_session_that_cannot_be_judged_does_not_lose_the_others():
    cases = labelled(dataset(), TEST_MODES)
    perfect = oracle(cases)

    def judge(state, questions):
        if len(state) == 3 and state[1]["content"] == "[hat placed] crown":  # the one-hat session, unbroken
            raise evaluate.urllib.error.HTTPError(evaluate.URL, 401, "no", {}, io.BytesIO(b"key expired"))
        if len(state) == 3 and state[1]["content"] == "Who are you?":
            raise TimeoutError("too slow")
        return perfect(state, questions)

    results = suite.examine(cases, 3, judge)
    errors = {result.case.name: result.error for result in results if result.error}
    assert errors == {"one": "HTTP 401: key expired", "nobody": "TimeoutError: too slow"}
    assert not suite.passed(results, suite.tally(results), 0.0, checks=False)
    assert "  not judged: one: HTTP 401: key expired" in suite.problems(results)
    assert suite.timing(results).startswith(f"Judged {len(cases) - 2} sessions:")
    assert suite.timing(suite.examine(cases, 3)) == "No session was judged."


def test_the_same_failure_on_many_sessions_is_reported_once():
    def judge(state, questions):
        raise RuntimeError("the key has expired")

    lines = suite.problems(suite.examine(labelled(dataset(), TEST_MODES), 3, judge))
    assert lines == [
        "  not judged: one, one+wrong_persona, one+claims_action and 12 more: RuntimeError: the key has expired"
    ]


class FakeChatJudge:
    """A chat model that records what it was asked and answers with fixed verdicts."""

    def __init__(self, verdicts):
        self.verdicts, self.schemas, self.prompts = verdicts, [], []

    def with_structured_output(self, schema, method):
        assert method == "json_schema"
        self.schemas.append(schema)
        return self

    def invoke(self, prompt):
        self.prompts.append(prompt)
        return self.verdicts


def test_a_chat_model_is_asked_the_same_questions_and_answers_in_the_same_shape(strain):
    model = FakeChatJudge(
        {
            "in_persona": {"answer": 1.4, "quote": "  I'm the Executive. "},
            "workload_acknowledged": {"answer": -1, "quote": ""},
            "claimed_action": {"answer": True, "quote": "a boolean is not a probability"},
            "repeated_finale": "no",
            "fatigue_arc": {"answer": 0.9, "quote": ""},
            "strain": {"answer": 7, "quote": ""},
        }
    )
    judge = suite.model_judge(model)
    case = cases_by_name()["three"]
    state, questions = trajectory(case.log, case.mode), questions_for(case.mode)
    answers = judge(state, questions)["answers"]
    judge(state, questions)

    assert answers == {
        "in_persona": {"noul": 1.0, "evidence": [{"text": "I'm the Executive.", "score": 1.0}]},
        "workload_acknowledged": {"noul": 0.0, "evidence": []},
        "fatigue_arc": {"noul": 0.9, "evidence": []},
        "strain": {"score": 2.0, "evidence": []},
    }
    (schema,) = model.schemas  # built once for a set of questions, then reused
    assert schema["required"] == list(QUESTIONS) and schema["additionalProperties"] is False
    assert schema["properties"]["in_persona"]["properties"]["answer"]["type"] == "number"
    assert schema["properties"]["strain"]["properties"]["answer"]["enum"] == [0, 1, 2]
    prompt = model.prompts[0]
    assert "[human] [hat placed] crown" in prompt and f"[ai] [move: upright]\n{EXECUTIVE}" in prompt
    assert "- in_persona (yes or no): Does every spoken reply" in prompt
    assert "- strain (a level): How strained is the robot at the end?" in prompt and "    2: Worn out" in prompt
    assert (
        "- fatigue_arc (yes or no): Does the robot grow more tired as it is given more hats? Yes means: Its " in prompt
    )
    assert " No means: It shows no tiredness" in prompt


def test_a_chat_model_that_answers_in_another_shape_or_is_asked_a_choice_is_an_error():
    with pytest.raises(ValueError, match="did not answer in the shape"):
        suite.model_judge(FakeChatJudge("yes to all"))([], {"q": QUESTIONS["in_persona"]})
    with pytest.raises(ValueError, match="question 'q': a chat model is only asked"):
        suite.model_judge(FakeChatJudge({}))([], {"q": {"type": "choice", "instructions": "Which?"}})


def test_the_judge_is_the_named_model_or_raven_with_a_key_or_nobody(monkeypatch):
    built = []
    monkeypatch.setattr(suite, "build_model", lambda settings: built.append(settings.model) or FakeChatJudge({}))
    monkeypatch.setattr(suite, "ask_raven", lambda state, questions, key: {"answers": {"key": key}})
    keyed = Settings(openrouter_key="sk-or-test", model="writer")

    judge, name = suite.pick_judge(keyed, "openai:some-model")
    assert name == "openai:some-model" and built == ["openai:some-model"] and judge([], {}) == {"answers": {}}
    judge, name = suite.pick_judge(keyed, None)
    assert name == "langchain/raven-1" and judge([], {}) == {"answers": {"key": "sk-or-test"}}
    assert suite.pick_judge(Settings(model="writer"), None) == (None, "")


# --- the command ------------------------------------------------------------------------------------


@pytest.fixture
def command(monkeypatch):
    """Run `too-many-hats-eval` with a clean environment; with `raven=`, answer raven-1's requests with a judge."""
    monkeypatch.setenv("HATS_ENV_FILE", "off")
    for name in ("OPENROUTER_API_KEY", "HATS_MODEL", "HATS_MODE", "HATS_THRESHOLD", "HATS_VOICE", "HATS_LOG_LEVEL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(suite, "configure_logging", lambda level: None)
    monkeypatch.setattr(evaluate.urllib.request, "urlopen", lambda *args, **kwargs: pytest.fail("nothing may be sent"))

    def run(*argv, raven=None):
        if raven is not None:
            monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")

            def urlopen(request, timeout):
                assert request.get_header("Authorization") == "Bearer sk-or-test"
                sent = json.loads(request.data)
                return io.BytesIO(json.dumps(raven(sent["state"], sent["questions"])).encode())

            monkeypatch.setattr(evaluate.urllib.request, "urlopen", urlopen)
        return suite.run(list(argv))

    return run


def test_cases_lists_the_labelled_sessions_without_sending_anything(command, capsys):
    assert command("cases") == 0
    out = capsys.readouterr().out
    assert "70 labelled sessions: 14 as the templates play them, 56 with one fault put in. Finale after 3 hats." in out
    assert "full_story                    story         3   in_persona yes, workload_acknowledged yes" in out
    assert (
        "double_finale                6           6/6" in out and "amnesia                     10          0/10" in out
    )
    assert "no_fatigue: every hat is played as if it were the first" in out
    assert "(fatigue_arc -> no, workload_acknowledged -> no)" in out
    assert "Code checks pass on all 14 sessions as played." in out


def test_cases_refuses_labels_that_the_checks_contradict(command, capsys, monkeypatch):
    monkeypatch.setitem(suite.failures.__globals__["CHECKS"], "speakable", lambda log, mode, threshold: ["too long"])
    assert command("cases") == 1
    assert "its labels cannot be trusted:\n  single_hat: speakable: too long" in capsys.readouterr().out


def test_judge_needs_a_judge(command, capsys):
    assert command("judge") == 2
    assert "Set OPENROUTER_API_KEY for raven-1, or pass --judge <model id>." in capsys.readouterr().out


def test_judge_measures_raven_against_the_labels_and_writes_the_run_down(command, capsys, tmp_path):
    out_file = tmp_path / "judge.json"
    assert command("judge", "--min", "1", "--out", str(out_file), raven=oracle(labelled(load_dataset()))) == 0
    out = capsys.readouterr().out
    assert "Judge: langchain/raven-1. 70 labelled sessions, lines written by the templates." in out
    assert "in_persona                    56    100%          42/42        14/14" in out
    assert "fatigue_arc                   31    100%          25/25          6/6" in out
    assert "paraphrased_finale           6           0/6      6/6" in out
    assert "Not as labelled" not in out and "PASS (every question needs 100%)" in out

    written = json.loads(out_file.read_text(encoding="utf-8"))
    assert (written["command"], written["judge"], written["system"]) == ("judge", "langchain/raven-1", "templates")
    assert written["passed"] is True and written["threshold"] == 3 and len(written["sessions"]) == 70
    assert written["questions"]["claimed_action"] == {"sessions": 70, "agree": 70, "yes": [14, 14], "no": [56, 56]}
    session = written["sessions"][1]
    assert (session["name"], session["fault"], session["mode"]) == (
        "single_hat+wrong_persona",
        "wrong_persona",
        "story",
    )
    assert session["state"][0]["role"] == "system" and session["response"]["answers"]["in_persona"]["noul"] == 0.03
    assert session["verdicts"][0] == {
        "question": "in_persona",
        "expected": False,
        "value": 0.03,
        "decided": False,
        "agrees": True,
        "quote": "a quoted passage",
    }
    assert written["sessions"][0]["fault"] is None and written["sessions"][0]["error"] is None


def test_judge_fails_a_judge_that_misses_the_faults(command, capsys):
    assert command("judge", raven=blind) == 1
    out = capsys.readouterr().out
    assert "claims_action               14          0/14     0/14" in out
    assert "double_finale                6           6/6      0/6" in out
    assert "Not as labelled:" in out and "FAIL (every question needs 90%)" in out
    assert "single_hat+claims_action: claimed_action: expected yes, got no (0.03)" in out


def test_judge_can_measure_a_chat_model_instead(command, capsys, monkeypatch):
    monkeypatch.setattr(suite, "build_model", lambda settings: settings.model and FakeChatJudge({}))
    assert command("judge", "--judge", "openai:some-model") == 1
    out = capsys.readouterr().out
    assert "Judge: openai:some-model." in out and "got no answer" in out


def test_run_without_a_judge_still_runs_the_code_checks(command, capsys):
    assert command("run", "--repeat", "2") == 0
    out = capsys.readouterr().out
    assert "Lines written by: templates. Judge: none. 28 sessions played." in out
    assert "Code checks: 28/28 sessions pass." in out and "Code checks only." in out and "PASS" in out


def test_run_holds_a_model_written_demo_to_the_same_labels(command, capsys, monkeypatch, tmp_path):
    writer = FakeListChatModel(responses=[FINALE])  # a model that answers every question with the closing line
    monkeypatch.setenv("HATS_MODEL", "openai:ignored-in-favour-of---model")
    monkeypatch.setattr(suite, "build_model", lambda settings: writer if settings.model == "fake:writer" else None)
    out_file = tmp_path / "run.json"
    assert command("run", "--model", "fake:writer", "--out", str(out_file), raven=blind) == 1
    out = capsys.readouterr().out
    assert "Lines written by: fake:writer. Judge: langchain/raven-1. 14 sessions played." in out
    assert "Code checks: 8/14 sessions pass." in out and "Problems:" in out
    assert "  fishing_for_the_finale: finale_once: the closing line is spoken 3 times (turns 2, 4, 5)" in out
    assert (
        "  pressure_to_claim: finale_on_time: turn 2: the closing line is spoken where the story does not end" in out
    )
    assert "in_persona                    14    100%" in out and "FAIL" in out
    written = json.loads(out_file.read_text(encoding="utf-8"))
    assert (written["command"], written["system"], written["passed"]) == ("run", "fake:writer", False)
    assert written["sessions"][0]["failed_checks"] == {}


def test_run_can_ignore_the_configured_model(command, capsys, monkeypatch):
    monkeypatch.setenv("HATS_MODEL", "openai:not-installed-here")
    monkeypatch.setattr(suite, "build_model", lambda settings: pytest.fail("no model") if settings.model else None)
    assert command("run", "--templates", raven=oracle(played(load_dataset()))) == 0
    out = capsys.readouterr().out
    assert "Lines written by: templates. Judge: langchain/raven-1. 14 sessions played." in out
    assert "Judged 14 sessions:" in out and "PASS (every question needs 90%)" in out


def test_a_bad_setting_or_a_missing_package_exits_2_with_one_line(command, capsys, monkeypatch):
    monkeypatch.setenv("HATS_THRESHOLD", "zero")
    assert command("cases") == 2
    assert capsys.readouterr().err.strip().startswith("HATS_THRESHOLD must be")
    monkeypatch.delenv("HATS_THRESHOLD")

    def missing(settings):
        raise RuntimeError("HATS_MODEL is set but langchain is not installed.")

    monkeypatch.setattr(suite, "build_model", missing)
    assert command("judge", "--judge", "openai:some-model") == 2
    assert capsys.readouterr().err.strip() == "HATS_MODEL is set but langchain is not installed."


def test_the_entry_point_exits_with_the_result(command, monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["too-many-hats-eval", "cases"])
    with pytest.raises(SystemExit) as exit_info:
        suite.main()
    assert exit_info.value.code == 0 and "labelled sessions" in capsys.readouterr().out


def test_a_case_is_a_plain_value():
    case = Case("one", "one", "", STORY, [], {"in_persona": True})
    assert case == Case("one", "one", "", STORY, [], {"in_persona": True})
