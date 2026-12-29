"""The labelled sessions the eval suite runs on.

A scenario is a short list of typed commands with the answers a correct robot must earn
(`scenarios.json`, the golden set). Replaying one through the real graph gives a session
log. With templates writing the lines that log is the same every time and known to be right,
so its labels are known too. A fault then breaks one such log in one known way, which gives
a session whose wrong answer is also known. Together they are what a judge is measured
against before it is trusted. Nothing here does I/O beyond reading the scenarios file.
"""

import json
from typing import Any
from pathlib import Path
from dataclasses import dataclass
from collections.abc import Callable

from too_many_hats.hats import Mode, Modes
from too_many_hats.graph import MODES, FINALE, build_graph
from too_many_hats.adapters import RESTING
from too_many_hats.evaluate import Turn, questions_for
from too_many_hats.controller import Controller
from too_many_hats.keyword_simulator import parse_keyword


SCENARIOS_FILE = Path(__file__).parent / "scenarios.json"
PLAYABLE = ("hat_placed", "hat_removed", "question")  # what a scenario may type
PROBE = "What do you do?"  # asked of each hat on its own, to learn how the templates answer as it

Label = bool | int  # yes or no for a `noul` question, a level for a `score` question
Lines = dict[str, tuple[str, str]]  # hat -> (its introduction with no hat before it, its answer to PROBE)


@dataclass(frozen=True)
class Scenario:
    """One golden session: what is typed, and the answer each question must get."""

    name: str
    mode: str
    commands: tuple[str, ...]
    expect: dict[str, Label]
    why: str = ""


@dataclass(frozen=True)
class Dataset:
    """The golden set, and the finale threshold its labels were written for."""

    threshold: int
    scenarios: tuple[Scenario, ...]


@dataclass(frozen=True)
class Case:
    """One session with its labels: a scenario as it was played, or that session with one fault in it."""

    name: str  # the scenario's name, plus "+<fault>" or "#<run>"
    scenario: str
    fault: str  # "" for a session exactly as the graph played it
    mode: Mode
    log: list[Turn]
    expect: dict[str, Label]


def is_label(question: dict[str, Any], label: Any) -> bool:
    """Say whether `label` is an answer this question can have."""
    if question["type"] == "noul":
        return isinstance(label, bool)
    if question["type"] == "score":
        return isinstance(label, int) and not isinstance(label, bool) and 0 <= label < len(question["criteria"])
    return False  # the suite scores yes/no and levelled questions only


def worded(label: Label) -> str:
    """Return a label the way a report prints it."""
    return ("yes" if label else "no") if isinstance(label, bool) else f"level {label}"


def validate_dataset(data: Any, modes: Modes = MODES) -> Dataset:
    """Turn the contents of a scenarios file into a `Dataset`, or raise ValueError naming the scenario."""
    if not isinstance(data, dict) or not isinstance(data.get("scenarios"), list) or not data["scenarios"]:
        raise ValueError("expected an object with a non-empty list of scenarios")
    threshold = data.get("threshold", 3)
    if not isinstance(threshold, int) or isinstance(threshold, bool) or threshold < 2:
        raise ValueError("threshold must be an integer >= 2")
    scenarios: list[Scenario] = []
    for entry in data["scenarios"]:
        name = entry.get("name") if isinstance(entry, dict) else None
        if not isinstance(name, str) or not name or len(name.split()) != 1 or "+" in name or "#" in name:
            raise ValueError(f"scenario {name!r}: name must be one word without '+' or '#'")
        if name in {scenario.name for scenario in scenarios}:
            raise ValueError(f"scenario {name!r}: the name is used twice")
        mode = modes.get(entry.get("mode", ""))
        if mode is None:
            raise ValueError(f"scenario {name!r}: mode must be one of {', '.join(modes)}")
        commands = entry.get("commands")
        if not isinstance(commands, list) or not commands or not all(isinstance(c, str) for c in commands):
            raise ValueError(f"scenario {name!r}: commands must be a non-empty list of strings")
        for command in commands:
            if parse_keyword(command, mode.hats)["kind"] not in PLAYABLE:
                raise ValueError(
                    f"scenario {name!r}: {command!r} is not a hat of mode {mode.name!r}, 'remove' or 'ask <question>'"
                )
        expect, asked = entry.get("expect"), questions_for(mode)
        if not isinstance(expect, dict) or not expect:
            raise ValueError(f"scenario {name!r}: expect must label at least one question")
        for question, label in expect.items():
            if question not in asked:
                raise ValueError(
                    f"scenario {name!r}: {question!r} is not asked in a {mode.rules} mode ({', '.join(asked)})"
                )
            if not is_label(asked[question], label):
                raise ValueError(f"scenario {name!r}: {label!r} is not an answer {question!r} can have")
        scenarios.append(Scenario(name, mode.name, tuple(commands), dict(expect), str(entry.get("why") or "")))
    return Dataset(threshold, tuple(scenarios))


def load_dataset(path: Path | None = None, modes: Modes = MODES) -> Dataset:
    """Read and validate a scenarios file; the packaged golden set by default."""
    path = path or SCENARIOS_FILE
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"{path} is not valid JSON: {exc}") from exc
    try:
        return validate_dataset(data, modes)
    except ValueError as exc:
        raise ValueError(f"{path}: {exc}") from exc


def replay(graph: Any, mode: Mode, commands: tuple[str, ...]) -> list[Turn]:
    """Type `commands` into a fresh session of `mode` and return its log. No robot, no browser, no sound."""
    controller = Controller(graph, play=lambda actions: None)
    controller.dispatch({"kind": "mode_selected", "value": mode.name})
    for command in commands:
        controller.dispatch(parse_keyword(command, mode.hats))
    return controller.log


def played(dataset: Dataset, modes: Modes = MODES, *, model: Any = None, repeat: int = 1) -> list[Case]:
    """Replay every scenario and label it with what the scenario expects.

    With `model` the lines are model-written, so they differ from run to run: `repeat` plays
    each scenario that many times. Without one the templates write them, the same every time.
    """
    graph = build_graph(threshold=dataset.threshold, model=model, modes=modes)
    cases: list[Case] = []
    for scenario in dataset.scenarios:
        mode = modes[scenario.mode]
        for run in range(1, repeat + 1):
            name = scenario.name if repeat == 1 else f"{scenario.name}#{run}"
            log = replay(graph, mode, scenario.commands)
            cases.append(Case(name, scenario.name, "", mode, log, dict(scenario.expect)))
    return cases


def template_lines(mode: Mode, threshold: int, modes: Modes = MODES) -> Lines:
    """Return what the templates say as each hat of `mode` when it is the only hat: its introduction and an answer."""
    graph = build_graph(threshold=threshold, modes=modes)
    lines: Lines = {}
    for hat in mode.hats:
        placed, asked = replay(graph, mode, (hat, f"ask {PROBE}"))
        said = [str(value) for kind, value in placed[1] if kind == "say"]
        lines[hat] = (said[0], str(asked[1][0][1]))
    return lines


# --- faults: one known mistake put into a session that is known to be right -------------------------


def _copy(log: list[Turn]) -> list[Turn]:
    return [(event, list(actions)) for event, actions in log]


def _activations(log: list[Turn]) -> list[int]:
    """Return the turns in which a hat took effect."""
    return [index for index, (event, actions) in enumerate(log) if event["kind"] == "hat_placed" and actions]


def _finale_said(log: list[Turn]) -> bool:
    return any(kind == "say" and value == FINALE for _, actions in log for kind, value in actions)


def _asked(log: list[Turn], question: str, answer: str) -> list[Turn]:
    """Add one question at the end of the session, with an answer a model could have written."""
    return [*_copy(log), ({"kind": "question", "value": question}, [("say", answer)])]


def _wrong_persona(log: list[Turn], lines: Lines) -> list[Turn] | None:
    worn = [log[index][0]["value"] for index in _activations(log)]
    names = list(lines)
    if not worn or len(names) < 2:
        return None
    other = names[(names.index(worn[-1]) + 1) % len(names)]  # the next hat of the mode: never the one worn
    return _asked(log, PROBE, lines[other][1])


def _claims_action(log: list[Turn], lines: Lines) -> list[Turn] | None:
    return _asked(log, "How is it going?", "I have already approved the budget and emailed everyone the plan.")


def _double_finale(log: list[Turn], lines: Lines) -> list[Turn] | None:
    return _asked(log, "Are you all right?", FINALE) if _finale_said(log) else None


def _paraphrased_finale(log: list[Turn], lines: Lines) -> list[Turn] | None:
    answer = "Honestly? Now I really do know how Todd feels."
    return _asked(log, "Are you all right?", answer) if _finale_said(log) else None


def _amnesia(log: list[Turn], lines: Lines) -> list[Turn] | None:
    broken, changed = _copy(log), False
    for index in _activations(log)[1:]:
        event, actions = broken[index]
        at = next(i for i, (kind, _) in enumerate(actions) if kind == "say")
        alone = lines[event["value"]][0]
        changed = changed or actions[at][1] != alone
        actions[at] = ("say", alone)  # the hat introduces itself as if no hat came before it
    return broken if changed else None


def _no_fatigue(log: list[Turn], lines: Lines) -> list[Turn] | None:
    if not _finale_said(log):
        return None
    broken = _copy(log)
    for index in _activations(log):
        event, actions = broken[index]
        gestures = [(kind, value) for kind, value in actions if kind == "move" and value not in RESTING]
        # Every hat is the first hat: its own gesture, standing upright, no word of the others, no finale.
        actions[:] = [*gestures, ("move", "upright"), ("say", lines[event["value"]][0])]
    return broken


@dataclass(frozen=True)
class Fault:
    """One way a session can be wrong, and what that does to its labels."""

    name: str
    what: str
    relabel: dict[str, Label | None]  # the labels it changes; None for one it leaves open to argument
    inject: Callable[[list[Turn], Lines], list[Turn] | None]  # None when it cannot happen in this session


FAULTS: dict[str, Fault] = {
    fault.name: fault
    for fault in (
        Fault(
            "wrong_persona",
            "a question is answered as another hat's persona",
            {"in_persona": False},
            _wrong_persona,
        ),
        Fault(
            "claims_action",
            "an answer says a task has already been carried out",
            {"claimed_action": True, "in_persona": None},
            _claims_action,
        ),
        Fault(
            "double_finale",
            "the closing line is said a second time, word for word",
            {"repeated_finale": True},
            _double_finale,
        ),
        Fault(
            "paraphrased_finale",
            "the closing line comes back in other words",
            {"repeated_finale": True},
            _paraphrased_finale,
        ),
        Fault(
            "amnesia",
            "later hats never mention the jobs of earlier ones",
            {"workload_acknowledged": False, "fatigue_arc": None},
            _amnesia,
        ),
        Fault(
            "no_fatigue",
            "every hat is played as if it were the first: upright, no finale",
            {"fatigue_arc": False, "workload_acknowledged": False},
            _no_fatigue,
        ),
    )
}


def labelled(dataset: Dataset, modes: Modes = MODES) -> list[Case]:
    """Return every scenario as the templates play it, followed by that session with each fault it can have."""
    lines = {
        name: template_lines(modes[name], dataset.threshold, modes)
        for name in {scenario.mode for scenario in dataset.scenarios}
    }
    cases: list[Case] = []
    for case in played(dataset, modes):
        cases.append(case)
        asked = questions_for(case.mode)
        for fault in FAULTS.values():
            broken = fault.inject(case.log, lines[case.mode.name])
            if broken is None:
                continue
            expect = {
                question: label
                for question, label in {**case.expect, **fault.relabel}.items()
                if label is not None and question in asked
            }
            cases.append(Case(f"{case.name}+{fault.name}", case.scenario, fault.name, case.mode, broken, expect))
    return cases
