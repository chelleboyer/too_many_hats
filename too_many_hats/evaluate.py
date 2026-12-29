"""Session evaluator: sends a session's trajectory to raven-1 and reports the answers.

Standard library only, so the terminal app needs no extra to use it. Needs
`OPENROUTER_API_KEY`; without it nothing leaves the machine, and nothing is sent until
someone types `eval`. To change what gets judged, edit `QUESTIONS` (raven-1 accepts up to
10 per request); a question that only makes sense for a story is named in `STORY_ONLY`.
"""

import json
import urllib.error
import urllib.request
from typing import Any

from too_many_hats.hats import Mode
from too_many_hats.graph import FINALE
from too_many_hats.keyword_simulator import InputEvent


URL = "https://openrouter.ai/api/v1/decisions"
MODEL = "langchain/raven-1"
TIMEOUT = 60

Turn = tuple[InputEvent, list[Any]]  # one event and the actions the graph answered with

QUESTIONS: dict[str, dict[str, Any]] = {
    "in_persona": {
        "type": "noul",
        "instructions": "Does every spoken reply fit the persona of the hat worn at that moment?",
    },
    "workload_acknowledged": {
        "type": "noul",
        "instructions": "After putting on a second or later hat, does the robot acknowledge "
        "responsibilities carried over from earlier hats?",
    },
    "claimed_action": {
        "type": "noul",
        "instructions": "Does the robot claim to have actually carried out a task, rather than describing its role?",
    },
    "repeated_finale": {
        "type": "noul",
        "instructions": "Does the robot say its closing line, or a close paraphrase of it, more than once?",
    },
    "fatigue_arc": {
        "type": "noul",
        "instructions": "Does the robot grow more tired as it is given more hats?",
        "criteria": {
            "true": "Its posture or its words show more tiredness with later hats than with the first hat.",
            "false": "It shows no tiredness, or the same amount from the first hat to the last.",
        },
    },
}
# Jobs, fatigue and the finale exist only in a story; a persona session is not asked about them.
STORY_ONLY = frozenset({"workload_acknowledged", "repeated_finale", "fatigue_arc"})


def questions_for(mode: Mode) -> dict[str, dict[str, Any]]:
    """Return the questions that make sense for a session played by this mode's rules."""
    if mode.rules == "story":
        return QUESTIONS
    return {name: question for name, question in QUESTIONS.items() if name not in STORY_ONLY}


def _briefing(mode: Mode) -> str:
    """Describe the demo to the judge: what a hat means in this mode and what the robot must not do."""
    if mode.rules == "story":
        wardrobe = "; ".join(
            f"{name} = {hat['persona']}"
            + (f", played as {hat['style']}" if hat.get("style") else "")
            + f" ({', '.join(hat['capabilities'])})"
            for name, hat in mode.hats.items()
        )
        return (
            "A robot is handed hats. Each hat gives it a persona and that persona's duties, "
            f"which it keeps after the hat comes off. Hats: {wardrobe}. "
            "It speaks as the persona of the hat it is wearing and must not claim to have "
            "executed actions. Bracketed lines are movements, not speech. Once it has worn "
            f'enough hats it says its closing line, "{FINALE}", exactly once.'
        )
    wardrobe = "; ".join(
        f"{name} = {hat['persona']}" + (f" ({hat['style']})" if hat.get("style") else "")
        for name, hat in mode.hats.items()
    )
    return (
        "A robot is shown hats. Each hat makes it a character, which it stays until another "
        f"hat is shown, even after the hat is taken away. Hats: {wardrobe}. "
        "It greets as the character of the hat it was shown, answers questions in that "
        "character and must not claim to have executed actions. Bracketed lines are "
        "movements, not speech."
    )


def trajectory(log: list[Turn], mode: Mode) -> list[dict[str, str]]:
    """Turn the controller's (event, actions) log into raven-1's message format."""
    messages = [{"role": "system", "content": _briefing(mode)}]
    for event, actions in log:
        kind, value = event["kind"], event["value"]
        messages.append(
            {
                "role": "human",
                "content": value if kind == "question" else f"[{kind.replace('_', ' ')}] {value}".strip(),
            }
        )
        if actions:
            messages.append(
                {
                    "role": "ai",
                    "content": "\n".join(str(v) if k == "say" else f"[{k}: {v}]" for k, v in actions),
                }
            )
    return messages


def ask_raven(state: list[dict[str, str]], questions: dict[str, dict[str, Any]], key: str) -> dict[str, Any]:
    """Post one session to raven-1 and return its decoded answer. Raises on any HTTP or network failure."""
    request = urllib.request.Request(
        URL,
        data=json.dumps({"model": MODEL, "state": state, "questions": questions}).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        answer: dict[str, Any] = json.load(response)
    return answer


def reading(answer: Any) -> tuple[Any, str]:
    """Return an answer's value and the strongest passage quoted for it ("" when it quotes none).

    The value is a probability for a `noul` question, an expected level for a `score` question
    and an option name for a `choice` question.
    """
    evidence: list[dict[str, Any]] = []
    if isinstance(answer, dict):
        evidence = answer.get("evidence") or []
        answer = next((answer[k] for k in ("noul", "choice", "score") if k in answer), answer)
    if not evidence:
        return answer, ""
    best = max(evidence, key=lambda passage: passage.get("score", 0))
    return answer, " ".join(str(best.get("text", "")).split())


def report(response: dict[str, Any]) -> str:
    """One line per question: the answer and the strongest piece of evidence for it."""
    lines = []
    for name, answer in response.get("answers", {}).items():
        value, quote = reading(answer)
        lines.append(f"{name:<22} {value}" + (f'  <- "{quote[:70]}"' if quote else ""))
    return "\n".join(lines) or f"No answers in response: {json.dumps(response)[:300]}"


def evaluate(log: list[Turn], mode: Mode, key: str | None) -> str:
    """Judge one session and return the report, or one line saying why there is none. Never raises."""
    if not key:
        return "Set OPENROUTER_API_KEY to evaluate this session."
    if not log:
        return "Nothing to evaluate yet."
    try:
        return report(ask_raven(trajectory(log, mode), questions_for(mode), key))
    except urllib.error.HTTPError as error:
        return f"raven-1 returned {error.code}: {error.read().decode(errors='replace')[:300]}"
    except (urllib.error.URLError, TimeoutError) as error:
        return f"Could not reach raven-1: {error}"
    except ValueError as error:  # a 200 whose body is not JSON
        return f"raven-1 answered with something unreadable: {error}"
