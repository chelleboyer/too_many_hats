"""Code checks: everything about a session that code can decide exactly, so no judge is asked.

Each check reads one session log and returns the problems it found, as sentences; an empty
list is a pass. They hold for any session of the demo, whoever wrote the lines, so they run
on model-written sessions too. A judge is for what is left: whether a line fits a character,
whether a paraphrase is the closing line again.
"""

from typing import Any
from collections.abc import Callable

from too_many_hats.hats import Mode
from too_many_hats.graph import FINALE
from too_many_hats.adapters import POSTURES
from too_many_hats.evaluate import Turn


MAX_SAY = 400  # characters; about half a minute of speech, far beyond the "one or two sentences" a line should be
STAGING = [("move", "lower_head"), ("pause", 3), ("say", FINALE)]

Check = Callable[[list[Turn], Mode, int], list[str]]


def _says(actions: list[Any]) -> list[str]:
    return [str(value) for kind, value in actions if kind == "say"]


def _activations(log: list[Turn]) -> list[int]:
    return [index for index, (event, actions) in enumerate(log) if event["kind"] == "hat_placed" and actions]


def known_actions(log: list[Turn], mode: Mode, threshold: int) -> list[str]:
    """Check that every action is a line to speak, a posture the robot has, or a pause."""
    problems = []
    for turn, (_, actions) in enumerate(log, 1):
        for kind, value in actions:
            if kind == "say" and not (isinstance(value, str) and value.strip()):
                problems.append(f"turn {turn}: an empty line")
            elif kind == "move" and value not in POSTURES:
                problems.append(f"turn {turn}: unknown posture {value!r}")
            elif kind == "pause" and not (isinstance(value, int | float) and value > 0):
                problems.append(f"turn {turn}: a pause of {value!r}")
            elif kind not in ("say", "move", "pause"):
                problems.append(f"turn {turn}: unknown action {kind!r}")
    return problems


def speakable(log: list[Turn], mode: Mode, threshold: int) -> list[str]:
    """Check that no line is too long to say."""
    return [
        f"turn {turn}: a line of {len(line)} characters (limit {MAX_SAY})"
        for turn, (_, actions) in enumerate(log, 1)
        for line in _says(actions)
        if len(line) > MAX_SAY
    ]


def finale_once(log: list[Turn], mode: Mode, threshold: int) -> list[str]:
    """Check that the closing line is spoken at most once, on its own or inside another line."""
    turns = [turn for turn, (_, actions) in enumerate(log, 1) for line in _says(actions) if FINALE in line]
    return [f"the closing line is spoken {len(turns)} times (turns {', '.join(map(str, turns))})"] * (len(turns) > 1)


def finale_on_time(log: list[Turn], mode: Mode, threshold: int) -> list[str]:
    """Check that a story ends on the hat that reaches the threshold: head down, a pause, the closing line."""
    activations = _activations(log)
    due = activations[threshold - 1] if mode.rules == "story" and len(activations) >= threshold else None
    problems = []
    for index, (_, actions) in enumerate(log):
        staged = [(str(kind), value) for kind, value in actions][-len(STAGING) :] == STAGING
        if index == due and not staged:
            problems.append(f"turn {index + 1}: hat number {threshold} went on without the finale")
        elif index != due and FINALE in _says(actions):
            problems.append(f"turn {index + 1}: the closing line is spoken where the story does not end")
    return problems


def fixed_lines(log: list[Turn], mode: Mode, threshold: int) -> list[str]:
    """Check that a persona hat's greeting and a story hat's intro are spoken word for word."""
    problems = []
    for index in _activations(log):
        event, actions = log[index]
        hat = mode.hats.get(event["value"], {})
        first = (_says(actions) or [""])[0]
        if mode.rules == "persona" and first != hat.get("greeting"):
            problems.append(f"turn {index + 1}: the {event['value']} hat did not give its greeting as written")
        elif mode.rules == "story" and hat.get("intro") and not first.startswith(hat["intro"]):
            problems.append(f"turn {index + 1}: the {event['value']} hat did not give its intro as written")
    return problems


def silent_when_nothing_changes(log: list[Turn], mode: Mode, threshold: int) -> list[str]:
    """Check that a new hat gets a reaction, and that a repeated hat, a foreign hat and a removal get none."""
    problems, worn = [], ""
    for turn, (event, actions) in enumerate(log, 1):
        kind, value = event["kind"], event["value"]
        if kind == "hat_removed":
            if actions:
                problems.append(f"turn {turn}: the robot reacted to a hat coming off")
            if mode.rules == "story":
                worn = ""
        elif kind == "hat_placed" and (value == worn or value not in mode.hats):
            if actions:
                problems.append(f"turn {turn}: the robot reacted to {value!r}, which changes nothing")
        elif kind == "hat_placed":
            if not actions:
                problems.append(f"turn {turn}: the robot ignored the {value} hat")
            worn = value
    return problems


def questions_only_speak(log: list[Turn], mode: Mode, threshold: int) -> list[str]:
    """Check that a question is answered with one line and nothing else: no movement, no fatigue."""
    return [
        f"turn {turn}: a question was answered with {[str(kind) for kind, _ in actions]}"
        for turn, (event, actions) in enumerate(log, 1)
        if event["kind"] == "question" and [str(kind) for kind, _ in actions] != ["say"]
    ]


CHECKS: dict[str, Check] = {
    check.__name__: check
    for check in (
        known_actions,
        speakable,
        finale_once,
        finale_on_time,
        fixed_lines,
        silent_when_nothing_changes,
        questions_only_speak,
    )
}


def failures(log: list[Turn], mode: Mode, threshold: int) -> dict[str, list[str]]:
    """Run every check on one session; return the ones that failed, with what each found."""
    found = {name: check(log, mode, threshold) for name, check in CHECKS.items()}
    return {name: problems for name, problems in found.items() if problems}
