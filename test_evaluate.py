"""Evaluator tests: trajectory shape and report formatting. No network."""

import io
import json

import evaluate
from graph import FINALE, build_graph
from keyword_simulator import parse_keyword
from main import Controller
from test_graph import TEST_HATS


def session(*commands):
    controller = Controller(build_graph(hats=TEST_HATS), play=lambda actions: None)
    results = [controller.dispatch(parse_keyword(raw, TEST_HATS)) for raw in commands]
    return controller, results


def test_trajectory_records_every_turn_in_order():
    controller, _ = session("crown", "crown", "ask Budget?", "remove", "pirate", "chef", "status")
    system, *turns = evaluate.trajectory(controller.log, TEST_HATS)
    assert system["role"] == "system" and "crown = Executive" in system["content"]
    assert [m["role"] for m in turns] == [
        "human", "ai",   # crown
        "human",         # repeated read: no reply
        "human", "ai",   # question
        "human",         # remove
        "human", "ai",   # pirate
        "human", "ai",   # chef, with finale
    ]
    assert turns[0]["content"] == "[hat placed] crown"
    assert turns[3]["content"] == "Budget?"
    assert turns[5]["content"] == "[hat removed]"
    assert turns[1]["content"].startswith("[move: upright]\nI'm the Executive")
    assert turns[-1]["content"].endswith(f"[move: lower_head]\n[pause: 3]\n{FINALE}")


def test_reset_starts_a_new_log():
    controller, _ = session("crown", "reset", "chef")
    assert [event["value"] for event, _ in controller.log] == ["chef"]


def test_eval_without_a_key_sends_nothing(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    monkeypatch.setattr(evaluate.urllib.request, "urlopen", lambda *a, **k: 1 / 0)
    assert "OPENROUTER_API_KEY" in session("crown", "eval")[1][-1]


def test_eval_on_an_empty_session(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", "test")
    monkeypatch.setattr(evaluate.urllib.request, "urlopen", lambda *a, **k: 1 / 0)
    assert session("eval")[1] == ["Nothing to evaluate yet."]


def test_eval_posts_the_session_and_reports_answers(monkeypatch):
    sent = {}

    def urlopen(request, timeout):
        sent.update(json.loads(request.data), auth=request.get_header("Authorization"))
        return io.BytesIO(json.dumps({"answers": {
            "in_persona": {"noul": 0.97, "evidence": [
                {"text": "weak", "score": 0.1}, {"text": "I'm the\nExecutive.", "score": 0.9}]},
            "fatigue_arc": {"score": 1.8, "evidence": []},
            "claimed_action": 0.02,
        }}).encode())

    monkeypatch.setenv("OPENROUTER_API_KEY", "test")
    monkeypatch.setattr(evaluate.urllib.request, "urlopen", urlopen)
    result = session("crown", "eval")[1][-1]

    assert sent["model"] == "langchain/raven-1" and sent["auth"] == "Bearer test"
    assert sent["questions"] == evaluate.QUESTIONS and 1 <= len(sent["questions"]) <= 10
    assert sent["state"][1] == {"role": "human", "content": "[hat placed] crown"}
    assert result.splitlines() == [
        'in_persona             0.97  <- "I\'m the Executive."',
        "fatigue_arc            1.8",
        "claimed_action         0.02",
    ]


def test_http_errors_are_reported_not_raised(monkeypatch):
    def urlopen(request, timeout):
        raise evaluate.urllib.error.HTTPError(evaluate.URL, 422, "bad", {}, io.BytesIO(b"no content"))

    monkeypatch.setenv("OPENROUTER_API_KEY", "test")
    monkeypatch.setattr(evaluate.urllib.request, "urlopen", urlopen)
    assert session("crown", "eval")[1][-1] == "raven-1 returned 422: no content"
