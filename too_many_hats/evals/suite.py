"""`too-many-hats-eval`: measure the judge first, then use it to score the demo.

    too-many-hats-eval cases     the labelled sessions, and which faults code alone catches (offline)
    too-many-hats-eval judge     how often the judge agrees with the labels
    too-many-hats-eval run       score the demo itself: code checks, then the judge

The judge is raven-1 (needs `OPENROUTER_API_KEY`), or any chat model with `--judge <model id>`,
which is the ordinary "ask a language model" judge to compare it with. `judge` only ever plays
template sessions, whose labels are known; `run` plays the scenarios with whatever writes the
robot's lines (`HATS_MODEL`, `--model`, or the templates) and holds the result to the same labels.
Nothing is sent anywhere by `cases`, and no command moves a robot.
"""

import sys
import json
import time
import argparse
import urllib.error
from typing import Any
from pathlib import Path
from datetime import datetime, timezone
from dataclasses import field, replace, dataclass
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor

from too_many_hats.config import Settings, build_model, configure_logging
from too_many_hats.evaluate import MODEL, QUESTIONS, reading, ask_raven, trajectory, questions_for
from too_many_hats.evals.cases import FAULTS, Case, Label, Dataset, played, worded, labelled, load_dataset
from too_many_hats.evals.checks import failures


WORKERS = 4  # sessions judged at once
State = list[dict[str, str]]
Questions = dict[str, dict[str, Any]]
Judge = Callable[[State, Questions], dict[str, Any]]  # answers in raven-1's shape: {"answers": {question: ...}}


# --- judges -----------------------------------------------------------------------------------------


def raven_judge(key: str) -> Judge:
    """Return raven-1 as a judge."""
    return lambda state, questions: ask_raven(state, questions, key)


def _schema(questions: Questions) -> dict[str, Any]:
    properties: dict[str, Any] = {}
    for name, question in questions.items():
        if question["type"] == "noul":
            answer: dict[str, Any] = {
                "type": "number",
                "description": "The probability, from 0 to 1, that the answer is yes.",
            }
        elif question["type"] == "score":
            answer = {
                "type": "integer",
                "enum": list(range(len(question["criteria"]))),
                "description": "The number of the level that fits best.",
            }
        else:
            raise ValueError(f"question {name!r}: a chat model is only asked yes/no and levelled questions")
        properties[name] = {
            "type": "object",
            "description": question["instructions"],
            "properties": {
                "answer": answer,
                "quote": {"type": "string", "description": "The passage the answer rests on, word for word, or ''."},
            },
            "required": ["answer", "quote"],
            "additionalProperties": False,
        }
    return {
        "title": "verdicts",
        "description": "One answer for every question about the transcript.",
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


def _prompt(state: State, questions: Questions) -> str:
    transcript = "\n".join(f"[{message['role']}] {message['content']}" for message in state)
    asked = []
    for name, question in questions.items():
        if question["type"] == "noul":
            meaning = question.get("criteria") or {}
            detail = f" Yes means: {meaning['true']} No means: {meaning['false']}" if meaning else ""
            asked.append(f"- {name} (yes or no): {question['instructions']}{detail}")
        else:
            levels = "\n".join(f"    {number}: {level}" for number, level in enumerate(question.get("criteria", [])))
            asked.append(f"- {name} (a level): {question['instructions']}\n{levels}")
    return (
        "You are grading the transcript of a robot demo. Read all of it, then answer every question.\n"
        "For a yes or no question, give the probability from 0 to 1 that the answer is yes.\n"
        "For a levelled question, give the number of the level that fits best.\n"
        "With each answer, quote the passage of the transcript it rests on, word for word, or '' if there is none.\n\n"
        f"Transcript:\n{transcript}\n\nQuestions:\n" + "\n".join(asked)
    )


def model_judge(model: Any) -> Judge:
    """Return a general chat model as a judge: the baseline a purpose-built judge is compared with."""
    constrained: dict[tuple[str, ...], Any] = {}  # one constrained model per set of questions

    def judge(state: State, questions: Questions) -> dict[str, Any]:
        names = tuple(questions)
        if names not in constrained:
            constrained[names] = model.with_structured_output(_schema(questions), method="json_schema")
        given = constrained[names].invoke(_prompt(state, questions))
        if not isinstance(given, dict):
            raise ValueError("the judge model did not answer in the shape it was asked for")
        answers: dict[str, Any] = {}
        for name, question in questions.items():
            answer = given.get(name)
            value = answer.get("answer") if isinstance(answer, dict) else None
            if not isinstance(answer, dict) or isinstance(value, bool) or not isinstance(value, int | float):
                continue  # scored as no answer
            top = 1.0 if question["type"] == "noul" else len(question["criteria"]) - 1.0
            quote = str(answer.get("quote") or "").strip()
            answers[name] = {
                question["type"]: min(max(float(value), 0.0), top),
                "evidence": [{"text": quote, "score": 1.0}] if quote else [],
            }
        return {"answers": answers}

    return judge


def pick_judge(settings: Settings, model_id: str | None) -> tuple[Judge | None, str]:
    """Return the judge to use and its name: `model_id` if given, else raven-1 if there is a key, else none."""
    if model_id:
        return model_judge(build_model(replace(settings, model=model_id))), model_id
    if settings.openrouter_key:
        return raven_judge(settings.openrouter_key), MODEL
    return None, ""


# --- judging and scoring ----------------------------------------------------------------------------


@dataclass(frozen=True)
class Verdict:
    """What the judge said to one labelled question about one session."""

    case: str
    fault: str
    question: str
    expected: Label
    value: float | None  # a probability or an expected level; None when the judge gave no usable answer
    quote: str

    @property
    def decided(self) -> Label | None:
        """The judge's answer as a label: yes from 0.5 up, or the nearest level."""
        if self.value is None:
            return None
        return self.value >= 0.5 if isinstance(self.expected, bool) else round(self.value)

    @property
    def agrees(self) -> bool:
        """Whether the judge's answer is the labelled one."""
        return self.decided == self.expected


@dataclass
class Result:
    """Everything learned about one session."""

    case: Case
    checks: dict[str, list[str]]  # the code checks that failed, with what each found
    state: State
    response: dict[str, Any] | None = None  # the judge's raw answer
    error: str = ""  # why the judge could not be asked
    seconds: float = 0.0
    verdicts: list[Verdict] = field(default_factory=list)

    @property
    def caught(self) -> bool:
        """Whether the judge gave the labelled answer to every question this session's fault changes."""
        changed = {name for name, label in FAULTS[self.case.fault].relabel.items() if label is not None}
        return bool(self.verdicts) and all(v.agrees for v in self.verdicts if v.question in changed)


def _why(exc: Exception) -> str:
    if isinstance(exc, urllib.error.HTTPError):
        return f"HTTP {exc.code}: {exc.read().decode(errors='replace')[:200]}"
    return f"{type(exc).__name__}: {exc}"[:300]


def examine(cases: list[Case], threshold: int, judge: Judge | None = None) -> list[Result]:
    """Run the code checks on every session and, with a judge, ask it the session's questions."""

    def one(case: Case) -> Result:
        result = Result(case, failures(case.log, case.mode, threshold), trajectory(case.log, case.mode))
        if judge is None:
            return result
        started = time.monotonic()
        try:
            result.response = judge(result.state, questions_for(case.mode))
        except Exception as exc:  # one session that cannot be judged must not lose the others
            result.error = _why(exc)
            return result
        result.seconds = time.monotonic() - started
        answers = result.response.get("answers") or {}
        for question, expected in case.expect.items():
            value, quote = reading(answers.get(question))
            usable = isinstance(value, int | float) and not isinstance(value, bool)
            result.verdicts.append(
                Verdict(case.name, case.fault, question, expected, float(value) if usable else None, quote)
            )
        return result

    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        return list(pool.map(one, cases))


def tally(results: list[Result]) -> dict[str, dict[str, Any]]:
    """Count, per question, how often the judge gave the labelled answer."""
    verdicts = [verdict for result in results for verdict in result.verdicts]
    table: dict[str, dict[str, Any]] = {}
    for question in QUESTIONS:
        asked = [verdict for verdict in verdicts if verdict.question == question]
        if not asked:
            continue
        row: dict[str, Any] = {"sessions": len(asked), "agree": sum(v.agrees for v in asked)}
        if isinstance(asked[0].expected, bool):
            for word, label in (("yes", True), ("no", False)):
                group = [v for v in asked if v.expected is label]
                row[word] = [sum(v.agrees for v in group), len(group)]
        else:
            answered = [abs(v.value - v.expected) for v in asked if v.value is not None]
            row["mean_error"] = round(sum(answered) / len(answered), 2) if answered else None
        table[question] = row
    return table


def passed(results: list[Result], table: dict[str, dict[str, Any]], minimum: float, *, checks: bool) -> bool:
    """Say whether a run is good enough: all judged, every question at `minimum`, and (if asked) no failed check."""
    if any(result.error for result in results):
        return False
    if checks and any(result.checks for result in results):
        return False
    return all(row["agree"] / row["sessions"] >= minimum for row in table.values())


# --- reports ----------------------------------------------------------------------------------------


def _share(pair: list[int]) -> str:
    return f"{pair[0]}/{pair[1]}" if pair[1] else "-"


def scorecard(table: dict[str, dict[str, Any]]) -> list[str]:
    """One row per question: how many sessions, and how often the judge's answer was the labelled one."""
    lines = [f"{'question':<24}{'sessions':>8}{'agree':>8}{'yes when yes':>15}{'no when no':>13}"]
    for question, row in table.items():
        line = f"{question:<24}{row['sessions']:>8}{row['agree'] / row['sessions']:>8.0%}"
        if "yes" in row:
            line += f"{_share(row['yes']):>15}{_share(row['no']):>13}"
        elif row["mean_error"] is not None:
            line += f"   off by {row['mean_error']} of a level on average"
        lines.append(line)
    return lines


def fault_table(results: list[Result], *, judged: bool) -> list[str]:
    """One row per fault: how many sessions have it, how many the code checks catch, how many the judge does."""
    lines = [f"{'fault':<22}{'sessions':>8}{'code checks':>14}" + (f"{'judge':>9}" if judged else "")]
    for name in FAULTS:
        having = [result for result in results if result.case.fault == name]
        if not having:
            continue
        line = f"{name:<22}{len(having):>8}{_share([sum(bool(r.checks) for r in having), len(having)]):>14}"
        if judged:
            answered = [result for result in having if not result.error]
            line += f"{_share([sum(r.caught for r in answered), len(answered)]):>9}"
        lines.append(line)
    return lines


def problems(results: list[Result]) -> list[str]:
    """List every failed code check on a session that was played, every miss of the judge and every error."""
    lines = []
    unjudged: dict[str, list[str]] = {}  # one line per reason: an expired key fails every session the same way
    for result in results:
        if not result.case.fault:  # a fault is meant to fail checks; that is counted in the fault table
            for check, found in result.checks.items():
                lines += [f"  {result.case.name}: {check}: {problem}" for problem in found]
        if result.error:
            unjudged.setdefault(result.error, []).append(result.case.name)
        for verdict in result.verdicts:
            if not verdict.agrees:
                got = "no answer" if verdict.decided is None else f"{worded(verdict.decided)} ({verdict.value:.2f})"
                quote = f'  <- "{verdict.quote[:90]}"' if verdict.quote else ""
                lines.append(
                    f"  {verdict.case}: {verdict.question}: expected {worded(verdict.expected)}, got {got}{quote}"
                )
    for error, names in unjudged.items():
        some = ", ".join(names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else "")
        lines.append(f"  not judged: {some}: {error}")
    return lines


def timing(results: list[Result]) -> str:
    """Say how long the judge took per session."""
    took = [result.seconds for result in results if result.response is not None]
    if not took:
        return "No session was judged."
    return f"Judged {len(took)} sessions: {sum(took) / len(took):.1f}s each on average, {max(took):.1f}s at most."


def record(
    command: str, judge: str, system: str, dataset: Dataset, results: list[Result], good: bool
) -> dict[str, Any]:
    """Return a run as plain data, complete enough to check every number in the report by hand."""
    return {
        "command": command,
        "when": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "judge": judge or None,
        "system": system,
        "threshold": dataset.threshold,
        "passed": good,
        "questions": tally(results),
        "sessions": [
            {
                "name": result.case.name,
                "scenario": result.case.scenario,
                "fault": result.case.fault or None,
                "mode": result.case.mode.name,
                "expect": result.case.expect,
                "failed_checks": result.checks,
                "error": result.error or None,
                "seconds": round(result.seconds, 2),
                "verdicts": [
                    {
                        "question": verdict.question,
                        "expected": verdict.expected,
                        "value": verdict.value,
                        "decided": verdict.decided,
                        "agrees": verdict.agrees,
                        "quote": verdict.quote,
                    }
                    for verdict in result.verdicts
                ],
                "state": result.state,
                "response": result.response,
            }
            for result in results
        ],
    }


# --- the command ------------------------------------------------------------------------------------


def _show_cases(dataset: Dataset) -> int:
    results = examine(labelled(dataset), dataset.threshold)
    clean = [result for result in results if not result.case.fault]
    print(
        f"{len(results)} labelled sessions: {len(clean)} as the templates play them, "
        f"{len(results) - len(clean)} with one fault put in. Finale after {dataset.threshold} hats.\n"
    )
    print(f"{'scenario':<30}{'mode':<10}{'turns':>5}   labels")
    for result in clean:
        labels = ", ".join(f"{question} {worded(label)}" for question, label in result.case.expect.items())
        print(f"{result.case.name:<30}{result.case.mode.name:<10}{len(result.case.log):>5}   {labels}")
    print()
    print("\n".join(fault_table(results, judged=False)))
    for name, fault in FAULTS.items():
        changes = ", ".join(f"{q} -> {worded(label)}" for q, label in fault.relabel.items() if label is not None)
        print(f"  {name}: {fault.what} ({changes})")
    broken = [line for line in problems(clean) if line]
    if broken:
        print("\nA session the templates played fails a code check, so its labels cannot be trusted:")
        print("\n".join(broken))
        return 1
    print(f"\nCode checks pass on all {len(clean)} sessions as played.")
    return 0


def _finish(command: str, judge: str, system: str, dataset: Dataset, results: list[Result], args: Any) -> int:
    table = tally(results)
    good = passed(results, table, args.min, checks=command == "run")
    if table:
        print("\n".join(scorecard(table)))
        print()
    if command == "judge":
        print("\n".join(fault_table(results, judged=True)))
        print()
    found = problems(results)
    if found:
        print("Not as labelled:" if command == "judge" else "Problems:")
        print("\n".join(found))
        print()
    if judge:
        print(timing(results))
    print(f"{'PASS' if good else 'FAIL'} (every question needs {args.min:.0%})")
    if args.out:
        Path(args.out).write_text(
            json.dumps(record(command, judge, system, dataset, results, good), indent=2), encoding="utf-8"
        )
        print(f"Wrote {args.out}")
    return 0 if good else 1


def run(argv: Sequence[str] | None = None) -> int:
    """Run one subcommand; returns the exit code (0 good enough, 1 not, 2 bad configuration)."""
    parser = argparse.ArgumentParser(prog="too-many-hats-eval", description="Evaluate the demo, and its judge.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("cases", help="the labelled sessions, and which faults code alone catches (offline)")
    judging = commands.add_parser("judge", help="how often the judge agrees with the labels")
    playing = commands.add_parser("run", help="score the demo itself: code checks, then the judge")
    for command in (judging, playing):
        command.add_argument("--judge", metavar="MODEL", help="judge with this chat model instead of raven-1")
        command.add_argument("--min", type=float, default=0.9, help="agreement every question needs (default 0.9)")
        command.add_argument("--out", metavar="FILE", help="also write the whole run to this JSON file")
    playing.add_argument("--model", metavar="MODEL", help="the model that writes the lines (default HATS_MODEL)")
    playing.add_argument("--templates", action="store_true", help="let the templates write the lines")
    playing.add_argument("--repeat", type=int, default=1, help="play each scenario this many times (default 1)")
    args = parser.parse_args(argv)

    try:
        settings = Settings.from_env()
        dataset = load_dataset()
        if args.command == "cases":
            return _show_cases(dataset)
        judge, judge_name = pick_judge(settings, args.judge)
        writer = None if args.command == "judge" or args.templates else (args.model or settings.model)
        model = build_model(replace(settings, model=writer))
    except (ValueError, RuntimeError) as exc:
        print(exc, file=sys.stderr)
        return 2
    configure_logging("WARNING")  # the report is the output; a model that fails mid-run still gets its warning

    if args.command == "judge":
        if judge is None:
            print("There is no judge to measure. Set OPENROUTER_API_KEY for raven-1, or pass --judge <model id>.")
            return 2
        cases = labelled(dataset)
        print(f"Judge: {judge_name}. {len(cases)} labelled sessions, lines written by the templates.\n")
        return _finish("judge", judge_name, "templates", dataset, examine(cases, dataset.threshold, judge), args)

    system = writer or "templates"
    cases = played(dataset, model=model, repeat=max(1, args.repeat))
    print(f"Lines written by: {system}. Judge: {judge_name or 'none'}. {len(cases)} sessions played.\n")
    results = examine(cases, dataset.threshold, judge)
    failing = sum(bool(result.checks) for result in results)
    print(f"Code checks: {len(results) - failing}/{len(results)} sessions pass.\n")
    if judge is None:
        print("No judge: set OPENROUTER_API_KEY for raven-1, or pass --judge <model id>. Code checks only.\n")
    return _finish("run", judge_name, system, dataset, results, args)


def main() -> None:
    """Command-line entry point."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")  # a quoted passage may hold a character the console cannot print
    sys.exit(run())
