"""Evaluator tests: trajectory shape, report formatting and the `eval` command. No network."""

import io
import json

import pytest
from wardrobe import TEST_HATS, TEST_MODES, TEST_PERSONAS

from too_many_hats import cli, evaluate
from too_many_hats.hub import SessionHub
from too_many_hats.graph import FINALE, build_graph
from too_many_hats.config import Settings
from too_many_hats.controller import Controller
from too_many_hats.keyword_simulator import parse_keyword


ALL_HATS = {**TEST_HATS, **TEST_PERSONAS}


def no_network(*args, **kwargs):
    raise AssertionError("nothing may be sent")


def answering(payload, sent=None):
    """A stand-in for urlopen that records the request and answers with `payload`."""

    def urlopen(request, timeout):
        if sent is not None:
            sent.update(json.loads(request.data), auth=request.get_header("Authorization"))
        return io.BytesIO(payload if isinstance(payload, bytes) else json.dumps(payload).encode())

    return urlopen


def session(*commands, key="test"):
    """Type commands into a controller whose judge is the real evaluator, as the terminal app wires it."""

    def judge(log, mode):
        return evaluate.evaluate(log, TEST_MODES[mode or "story"], key)

    controller = Controller(build_graph(modes=TEST_MODES), play=lambda actions: None, judge=judge)
    results = [controller.dispatch(parse_keyword(raw, ALL_HATS)) for raw in commands]
    return controller, results


def test_trajectory_records_every_turn_in_order():
    controller, _ = session("crown", "crown", "ask Budget?", "remove", "pirate", "chef", "status")
    system, *turns = evaluate.trajectory(controller.log, TEST_MODES["story"])
    assert system["role"] == "system" and "crown = Executive (Strategic planning" in system["content"]
    assert FINALE in system["content"]
    assert [m["role"] for m in turns] == [
        *("human", "ai"),  # crown
        "human",  # repeated read: no reply
        *("human", "ai"),  # question
        "human",  # remove
        *("human", "ai"),  # pirate
        *("human", "ai"),  # chef, with finale
    ]
    assert turns[0]["content"] == "[hat placed] crown"
    assert turns[3]["content"] == "Budget?"
    assert turns[5]["content"] == "[hat removed]"
    assert turns[1]["content"].startswith("[move: upright]\nI'm the Executive")
    assert turns[-1]["content"].endswith(f"[move: lower_head]\n[pause: 3]\n{FINALE}")


def test_reset_starts_a_new_log():
    controller, _ = session("crown", "reset", "chef")
    assert [event["value"] for event, _ in controller.log] == ["chef"]


def test_a_mode_change_starts_a_new_log_and_an_unknown_mode_does_not():
    controller, _ = session("crown", "mode nowhere")
    assert [event["value"] for event, _ in controller.log] == ["crown"]
    controller, _ = session("crown", "mode personas", "santa")
    assert [event["value"] for event, _ in controller.log] == ["santa"]


def test_a_persona_session_is_described_and_judged_as_one(monkeypatch):
    sent = {}
    monkeypatch.setattr(evaluate.urllib.request, "urlopen", answering({"answers": {"in_persona": 0.9}}, sent))
    result = session("mode personas", "santa", "remove", "ask Who are you?", "eval")[1][-1]

    assert result == "in_persona             0.9"
    assert sorted(sent["questions"]) == ["claimed_action", "in_persona"]
    system, *turns = sent["state"]
    assert "santa = Santa (a jolly Santa Claus)" in system["content"] and "grad = Graduate;" in system["content"]
    assert FINALE not in system["content"] and "crown" not in system["content"]
    assert [m["content"] for m in turns] == [
        "[hat placed] santa",
        "[move: nod]\nHo, ho, ho!",
        "[hat removed]",
        "Who are you?",
        "As the Santa: Ho, ho, ho!",
    ]


def test_story_questions_are_all_asked_and_fit_in_one_request():
    story, persona = (evaluate.questions_for(TEST_MODES[name]) for name in ("story", "personas"))
    assert story == evaluate.QUESTIONS and 1 <= len(story) <= 10
    assert evaluate.STORY_ONLY < set(evaluate.QUESTIONS) and persona


@pytest.mark.parametrize("key", [None, ""])
def test_eval_without_a_key_sends_nothing(monkeypatch, key):
    monkeypatch.setattr(evaluate.urllib.request, "urlopen", no_network)
    assert "OPENROUTER_API_KEY" in session("crown", "eval", key=key)[1][-1]


def test_eval_on_an_empty_session(monkeypatch):
    monkeypatch.setattr(evaluate.urllib.request, "urlopen", no_network)
    assert session("eval")[1] == ["Nothing to evaluate yet."]


def test_eval_posts_the_session_and_reports_answers(monkeypatch):
    sent = {}
    answers = {
        "in_persona": {
            "noul": 0.97,
            "evidence": [{"text": "weak", "score": 0.1}, {"text": "I'm the\nExecutive.", "score": 0.9}],
        },
        "fatigue_arc": {"score": 1.8, "evidence": []},
        "claimed_action": 0.02,
    }
    monkeypatch.setattr(evaluate.urllib.request, "urlopen", answering({"answers": answers}, sent))
    result = session("crown", "eval")[1][-1]

    assert sent["model"] == "langchain/raven-1" and sent["auth"] == "Bearer test"
    assert sent["questions"] == evaluate.QUESTIONS
    assert sent["state"][1] == {"role": "human", "content": "[hat placed] crown"}
    assert result.splitlines() == [
        'in_persona             0.97  <- "I\'m the Executive."',
        "fatigue_arc            1.8",
        "claimed_action         0.02",
    ]


def test_a_response_without_answers_is_shown():
    assert evaluate.report({"error": "busy"}) == 'No answers in response: {"error": "busy"}'


def test_http_errors_are_reported_not_raised(monkeypatch):
    def urlopen(request, timeout):
        raise evaluate.urllib.error.HTTPError(evaluate.URL, 422, "bad", {}, io.BytesIO(b"no content"))

    monkeypatch.setattr(evaluate.urllib.request, "urlopen", urlopen)
    assert session("crown", "eval")[1][-1] == "raven-1 returned 422: no content"


def test_network_errors_are_reported_not_raised(monkeypatch):
    def urlopen(request, timeout):
        raise evaluate.urllib.error.URLError("no route")

    monkeypatch.setattr(evaluate.urllib.request, "urlopen", urlopen)
    assert session("crown", "eval")[1][-1].startswith("Could not reach raven-1:")


def test_an_unreadable_answer_is_reported_not_raised(monkeypatch):
    monkeypatch.setattr(evaluate.urllib.request, "urlopen", answering(b"<html>gateway</html>"))
    assert session("crown", "eval")[1][-1].startswith("raven-1 answered with something unreadable:")


def test_eval_outside_the_terminal_app_says_so_and_sends_nothing(monkeypatch):
    monkeypatch.setattr(evaluate.urllib.request, "urlopen", no_network)
    hub = SessionHub(build_graph(modes=TEST_MODES), threshold=3)
    hub.dispatch("s", {"kind": "hat_placed", "value": "crown"})
    result = hub.dispatch("s", {"kind": "eval", "value": ""})
    assert "terminal app" in result.message and result.actions == []
    assert result.status["active_hat"] == "crown"


def test_the_key_is_read_from_the_environment_and_never_printed():
    settings = Settings.from_env({"OPENROUTER_API_KEY": " sk-or-secret "})
    assert settings.openrouter_key == "sk-or-secret" and "sk-or-secret" not in repr(settings)
    assert Settings.from_env({}).openrouter_key is None


def test_the_terminal_app_evaluates_the_session_in_its_own_mode(monkeypatch, capsys):
    sent = {}
    typed = iter(["eval", "mode personas", "cowboy", "eval", "quit"])
    monkeypatch.setattr("builtins.input", lambda _prompt: next(typed))
    monkeypatch.setattr(cli, "configure_logging", lambda level: None)
    monkeypatch.setenv("HATS_ENV_FILE", "off")
    monkeypatch.setenv("OPENROUTER_API_KEY", "test")
    for name in ("HATS_MODEL", "HATS_MODE", "HATS_THRESHOLD", "HATS_LOG_LEVEL", "HATS_VOICE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(evaluate.urllib.request, "urlopen", answering({"answers": {"in_persona": 0.9}}, sent))
    cli.main()

    out = capsys.readouterr().out
    assert "| eval |" in out and "Nothing to evaluate yet." in out and "in_persona             0.9" in out
    assert sent["auth"] == "Bearer test" and "fatigue_arc" not in sent["questions"]
    assert [m["content"] for m in sent["state"][1:]][0] == "[hat placed] cowboy"
