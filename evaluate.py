"""Session evaluator: sends a session's trajectory to raven-1 and reports the answers.

Standard library only. Needs OPENROUTER_API_KEY; without it nothing leaves the machine.
To change what gets judged, edit QUESTIONS (raven-1 accepts up to 10 per request).
"""

import json
import os
import urllib.error
import urllib.request

from graph import FINALE

URL = "https://openrouter.ai/api/v1/decisions"
MODEL = "langchain/raven-1"

QUESTIONS = {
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
        "instructions": "Does the robot claim to have actually carried out a task, rather "
                        "than describing its role?",
    },
    "repeated_finale": {
        "type": "noul",
        "instructions": "Does the robot say its closing line, or a close paraphrase of it, "
                        "more than once?",
    },
    "fatigue_arc": {
        "type": "score",
        "instructions": "How clearly does the robot's fatigue build as hats accumulate?",
        "criteria": [
            "No sign of fatigue",
            "Some fatigue, but it does not track the number of hats",
            "Fatigue builds steadily from the first hat to the last",
        ],
    },
}


def trajectory(log: list, hats: dict) -> list[dict]:
    """Turn the controller's (event, actions) log into raven-1's message format."""
    wardrobe = "; ".join(
        f"{name} = {hat['persona']} ({', '.join(hat['capabilities'])})"
        for name, hat in hats.items()
    )
    messages = [{
        "role": "system",
        "content": (
            "A robot is handed hats. Each hat gives it a persona and that persona's duties, "
            f"which it keeps after the hat comes off. Hats: {wardrobe}. "
            "It speaks as the persona of the hat it is wearing and must not claim to have "
            "executed actions. Bracketed lines are movements, not speech. Once it has worn "
            f'enough hats it says its closing line, "{FINALE}", exactly once.'
        ),
    }]
    for event, actions in log:
        kind, value = event["kind"], event["value"]
        messages.append({
            "role": "human",
            "content": value if kind == "question" else f"[{kind.replace('_', ' ')}] {value}".strip(),
        })
        if actions:
            messages.append({
                "role": "ai",
                "content": "\n".join(v if k == "say" else f"[{k}: {v}]" for k, v in actions),
            })
    return messages


def ask_raven(state: list[dict], key: str) -> dict:
    request = urllib.request.Request(
        URL,
        data=json.dumps({"model": MODEL, "state": state, "questions": QUESTIONS}).encode(),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)


def report(response: dict) -> str:
    """One line per question: the answer and the strongest piece of evidence for it."""
    lines = []
    for name, answer in response.get("answers", {}).items():
        evidence = []
        if isinstance(answer, dict):
            evidence = answer.get("evidence") or []
            answer = next((answer[k] for k in ("noul", "choice", "score") if k in answer), answer)
        line = f"{name:<22} {answer}"
        if evidence:
            best = max(evidence, key=lambda passage: passage.get("score", 0))
            line += f'  <- "{" ".join(best.get("text", "").split())[:70]}"'
        lines.append(line)
    return "\n".join(lines) or f"No answers in response: {json.dumps(response)[:300]}"


def evaluate(log: list, hats: dict) -> str:
    key = os.getenv("OPENROUTER_API_KEY")
    if not key:
        return "Set OPENROUTER_API_KEY to evaluate this session."
    if not log:
        return "Nothing to evaluate yet."
    try:
        return report(ask_raven(trajectory(log, hats), key))
    except urllib.error.HTTPError as error:
        return f"raven-1 returned {error.code}: {error.read().decode(errors='replace')[:300]}"
    except (urllib.error.URLError, TimeoutError) as error:
        return f"Could not reach raven-1: {error}"
