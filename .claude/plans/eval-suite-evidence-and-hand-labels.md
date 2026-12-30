# Feature: An eval suite that proves its own numbers (hand labels, sharper faults, evidence, a generated report)

The following plan should be complete, but its important that you validate documentation and codebase patterns and task sanity before you start implementing.

Pay special attention to naming of existing utils types and models. Import from the right files etc.

## Feature Description

`too-many-hats-eval` already measures its judge against sessions with known labels. This plan makes that
measurement hard to argue with, and makes raven-1's particular strengths visible:

1. **Fix the seven findings** of `.claude/code-reviews/eval-suite.md`, so a run cannot be lost or mis-scored.
2. **Sharpen the labelled set**: three new faults (a subtle persona slip, a claim made in passing, a claim
   made early in the session), each fault given a tier, and every faulted session recording which turn was
   broken.
3. **Let the model write more**: an eval-only variant of the story with the fixed `intro` lines removed, so
   the workload and fatigue questions can fail in a model run.
4. **Hand labels**: a blind, resumable `label` command; about 40 model-written sessions labelled by the
   author; judges scored against a person, in a table of their own.
5. **Numbers a reader expects**: repeats and how often a verdict changes, a confidence interval on every
   agreement rate, how well each judge's probabilities separate yes from no, whether its quoted evidence is
   really in the transcript and points at the broken turn, tokens, cost and time.
6. **A generated report**: `too-many-hats-eval report` renders saved runs to Markdown; a test fails if the
   committed report differs from what the saved runs render.
7. **One pre-registered wording experiment** on the two questions raven-1 fails (`in_persona`,
   `repeated_finale`), tuned on the constructed set and confirmed on the hand-labelled set.
8. **A follow-up article draft** that scores the prediction table of the published article.

## User Story

As the author of Too Many Hats, writing publicly about evaluating it with raven-1
I want the suite to score judges against my own hand labels, sharper faults and repeated runs, and to render the result as a report
So that a reader can check every claim, and can see what raven-1 does well (calibrated probabilities, quoted evidence, speed) and where it fails

## Problem Statement

The current suite is sound in method but thin as evidence (see the assessment in NOTES):

- With the packaged hats a model only writes answers to questions; intros, postures and the finale come
  from code, so three of the five questions cannot fail in a model run.
- `in_persona`, the question that matters most, is the one no judge passes (raven-1 49/56). The only proof
  that the character fix worked is nine answers read by hand.
- Faults are blunt and repeated: `claims_action` is one sentence appended to 14 sessions.
- One run per configuration, no interval on any rate, and raven-1 is not fully repeatable.
- The write-up's numbers were copied from JSON by hand.
- Seven review findings are open, one of which (a judge reply of an unexpected shape) loses a whole run.

## Solution Statement

Keep the architecture: scenarios replay through the real graph, code decides what code can, a judge takes
the rest, and nothing here touches the hub, the web app or the robot. Add data and measurement around it:

- New faults and tiers live beside the existing ones in `evals/cases.py`.
- The intro-less story is derived from `hats.json` at run time, so `hats.json` stays the only definition.
- Hand labels are a packaged JSON file (`evals/human_labels.json`) loaded into the same `Case` type.
- New numbers are pure functions over a saved run file (`evals/metrics.py`), rendered by `evals/report.py`.
  Reading the saved file, not live objects, means old runs render too.
- Standard library only. No new dependency.

## Out of Scope / Non-Goals

- Not included: a scorecard in the browser or on the robot. `AGENTS.md` says the hub, the web app and the
  robot apps never evaluate; that rule stays.
- Not included: a second hand labeller or an agreement-between-people figure (chosen: one labeller).
- Not included: a new hat or mode in `hats.json`. The demo's behaviour, lines and prompts do not change.
- Not included: tuning the chat-model judge's prompt. It stays one plain prompt and the report says so.
- Not included: LangSmith datasets, experiments or tracing. raven-1 is still called through OpenRouter with
  `urllib`.
- Not included: hard-coded prices. The report shows the tokens and cost each service returned.
- Not included: publishing the article, or the readers' guesses. The plan writes a draft in `docs/`.
- Not changing: `docs/eval-before-after.md` and `eval-results/before/`, `after/`, `parrot-x5.json`. They are
  a dated record; new runs go in new folders.
- Not changing: the exit-code meaning of `judge` and `run` (hand labels are reported, not gated on).

## Feature Metadata

**Feature Type**: Enhancement (with bug fixes in Phase 1)
**Estimated Complexity**: High
**Primary Systems Affected**: `too_many_hats/evals/` (suite, cases, checks, three new modules), `too_many_hats/evaluate.py`, tests, README, `AGENTS.md`, `docs/`, `eval-results/`
**Dependencies**: none new. Measurement needs `OPENROUTER_API_KEY` and `OPENAI_API_KEY` (both are set in `.env`) and the `llm` extra (installed: langchain 1.7.1, langchain-openai 1.8.11).

## Related Work

**Implements**: no ticket; requested in conversation on 2026-12-30.   ·   **Epic**: none.

**Back-references** (plans and records this builds on):

- `.claude/code-reviews/eval-suite.md` - Why: Phase 1 fixes its seven findings; each task names its finding.
- `docs/eval-before-after.md` - Why: the method and house style for reporting a before/after measurement.
- `.claude/plans/demo-modes-voice-and-camera-hats.md` - Why: defines modes and `rules`, which the intro-less
  variant derives from.
- `origin/article-raven-1:docs/raven-1-performance-review.md` - Why: the published predictions the follow-up
  must score. Read with `git show origin/article-raven-1:docs/raven-1-performance-review.md`.

**Forward-references**:

- (none yet)

---

## CONTEXT REFERENCES

### Relevant Codebase Files IMPORTANT: YOU MUST READ THESE FILES BEFORE IMPLEMENTING!

- `AGENTS.md` - Why: the rules. Note especially "Judging happens in two places only", "The eval suite reads
  session logs and nothing else", "`hats.json` is the only place modes and hats are defined", "API keys ...
  never in logs", and "Before handing work back".
- `.claude/code-reviews/eval-suite.md` - Why: the exact failure, line and suggested fix for Phase 1.
- `too_many_hats/evals/suite.py` (whole file, 459 lines) - Why: every command lives here. Key places:
  `model_judge` 102-127, `pick_judge` 130-136, `Verdict` 142-163, `Result` 166-182, `examine` 191-215,
  `tally` 218-235, `passed` 238-244, `record` 313-351, `_finish` 382-404, `run` 407-452.
- `too_many_hats/evals/cases.py` (whole file, 306 lines) - Why: `Case` 52-61, `validate_dataset` 78-114,
  `played` 139-153, `template_lines` 156-164, the fault helpers 170-230, `Fault` and `FAULTS` 233-283,
  `labelled` 286-306.
- `too_many_hats/evals/checks.py` (lines 58-75) - Why: `finale_once` and `finale_on_time`; Phase 1 changes line 73.
- `too_many_hats/evaluate.py` (whole file, 163 lines) - Why: `QUESTIONS` 25-51, `_briefing` 63-89,
  `trajectory` 92-110, `reading` 125-138, `report` 141-147, `evaluate` 150-163.
- `too_many_hats/evals/scenarios.json` - Why: the golden set; Phase 1 adds one scenario.
- `too_many_hats/graph.py` (lines 28-56, 178-195) - Why: `INTRO_PROMPT` and `generate_response`: a hat with
  no `intro` gets a model-written introduction. Do not edit this file.
- `too_many_hats/hats.py` (lines 28-36) - Why: `Mode` is a frozen dataclass; `dataclasses.replace` works on it.
- `tests/test_evals.py` (whole file, 741 lines) - Why: the test style to mirror, and the exact counts that
  will change (see the counts GOTCHA below). Helpers to reuse: `oracle` 95-103, `blind` 106-115,
  `FakeChatJudge` 511-524, the `command` fixture 587-608.
- `tests/test_evaluate.py` (lines 1-45) - Why: `answering(payload)` stands in for `urlopen`; reuse it.
- `tests/wardrobe.py` - Why: `TEST_MODES`, the fixed wardrobe tests use instead of `hats.json`.
- `eval-results/after/judge-raven.json` - Why: a real saved run. Look at one session's `response` for the
  true shape of a raven-1 answer (`evidence[].sources[].message`, top-level `model` and `usage`).
- `docs/eval-before-after.md` - Why: tone and structure for generated and written results.

### New Files to Create

- `too_many_hats/evals/human.py` - the hand-labelled set: load, validate, save, and the `label` loop.
- `too_many_hats/evals/metrics.py` - numbers computed from a saved run file; no I/O.
- `too_many_hats/evals/report.py` - Markdown rendered from saved run files; no I/O beyond what it is given.
- `too_many_hats/evals/human_labels.json` - created by the author in Phase 7 with `label`, then committed.
- `tests/test_eval_human.py`, `tests/test_eval_metrics.py`, `tests/test_eval_report.py`
- `eval-results/label-sources/`, `eval-results/v2-first-wording/`, `eval-results/v2/` - Phase 7 run files.
- `docs/eval-report.md`, `docs/eval-wording.md` - generated in Phase 8; never edited by hand.
- `docs/raven-1-follow-up.md` - the article draft.

### Relevant Documentation YOU SHOULD READ THESE BEFORE IMPLEMENTING!

- [raven-1 through OpenRouter](https://docs.langchain.com/langsmith/trajectory-model-openrouter)
  - Checked 2026-12-30. `POST https://openrouter.ai/api/v1/decisions`; 1 to 10 questions; each question at
    most 500 tokens including `criteria`; over either limit is a 422. A `noul` question may carry
    `criteria: {"true": ..., "false": ...}`. `noul` answers are clamped to 0.01-0.99 and rounded to two
    decimals. Each evidence passage has `text`, `score`, `start`, `end` and `sources`; for the message-list
    format a source names `message` (an index into `state`). The page gives no seed or temperature option
    and no rate limit. Free until 2027-01-01 00:00 UTC.
  - Why: the wording experiment adds `criteria`; evidence localisation reads `sources[].message`.
- `ChatOpenAI.with_structured_output` in the installed package
  (`.venv/Lib/site-packages/langchain_openai/chat_models/base.py`)
  - Signature checked: `(schema=None, *, method='json_schema', include_raw=False, strict=None, tools=None, **kwargs)`.
    With `include_raw=True` the result is `{"raw": AIMessage, "parsed": ..., "parsing_error": ...}`, and
    `raw.usage_metadata` holds `input_tokens` and `output_tokens`. Confirm in the source before relying on it.
  - Why: token counts for the chat-model judge.
- Wilson score interval: `centre = (p + z²/2n) / (1 + z²/n)`,
  `half = z·sqrt(p(1-p)/n + z²/4n²) / (1 + z²/n)`, `z = 1.96`.
  - Why: an interval that behaves at 31/31, where a plain ± does not.

### Patterns to Follow

**Naming and docstrings.** Test names are sentences (`test_one_session_that_cannot_be_judged_does_not_lose_the_others`).
Every public function has a one-line docstring in plain words (ruff `D` rules are on; `D100`, `D203`, `D213`
ignored). Line length 119. mypy is strict.

**Configuration errors exit 2 with one line** (`suite.py:423-433`):

```python
    try:
        settings = Settings.from_env()
        dataset = load_dataset()
        ...
    except (ValueError, RuntimeError) as exc:
        print(exc, file=sys.stderr)
        return 2
```

**Validation raises `ValueError` naming the entry** (`cases.py:86-113`):

```python
        if not isinstance(name, str) or not name or len(name.split()) != 1 or "+" in name or "#" in name:
            raise ValueError(f"scenario {name!r}: name must be one word without '+' or '#'")
```

**A fault is a function that returns a broken copy, or None when it cannot happen** (`cases.py:183-198`):

```python
def _asked(log: list[Turn], question: str, answer: str) -> list[Turn]:
    """Add one question at the end of the session, with an answer a model could have written."""
    return [*_copy(log), ({"kind": "question", "value": question}, [("say", answer)])]
```

**Devices are passed in, not reached for.** `CameraInput` is given its frame source; `Controller` is given
its judge. Mirror that: the `label` loop takes `ask` and `show` callables; `suite.run` passes `input` and
`print`. `config.py` is the only module that reads the environment, so the labeller's name is an argument.

**Tests never touch the network.** The `command` fixture (`tests/test_evals.py:587-608`) replaces `urlopen`
with `pytest.fail("nothing may be sent")` unless a fake judge is supplied.

**Counts GOTCHA (applies to Phases 1, 2 and 4).** `tests/test_evals.py` asserts exact counts and exact
console lines (70 sessions, `claims_action 14 0/14 0/14`, `Code checks: 8/14`, and so on). Adding a
scenario or a fault changes them. After each such change run `HATS_ENV_FILE=off too-many-hats-eval cases`
(the package is installed editable in `.venv`) and copy the real numbers into the tests and the README.
Never guess a count. Expected after Phase 1: 15 scenarios, 73 labelled sessions. Expected after Phase 2:
116 labelled sessions (15 as played, 101 with one fault). Treat both as predictions to verify.

**Offline GOTCHA.** `.env` holds real keys and `Settings.from_env()` loads it. Any manual command in
Phases 1-6 must be run with `HATS_ENV_FILE=off` and `OPENROUTER_API_KEY` unset, or `run` and `judge` will
send sessions to raven-1.

---

## IMPLEMENTATION PLAN

Phases 1 to 6 are tooling: no key, no network, fully covered by tests. Phase 7 is measurement: it needs
the keys in `.env` and one step only the author can do. Phase 8 turns the measurements into documents.

### Phase 1: Fix the review findings

The seven findings of `.claude/code-reviews/eval-suite.md`. Later phases rely on three of them: a judge
reply of an odd shape must not lose a run, the finale check must see an embedded closing line, and the
parrot scenario must be in the golden set.

### Phase 2: Sharpen the labelled set

**Depends on:** Phase 1 (the scenario count is settled first, so counts are updated once per phase)

Fault tiers, three new faults, and the broken turn of every faulted session.

### Phase 3: Let the model write more, and send things more than once

**Independent of:** Phase 2

`run --model-intros`, `judge --repeat`, token counts from the chat-model judge, and a fuller saved run.

### Phase 4: Hand labels

**Depends on:** Phase 3 (uses the new `Case` fields and the saved-run format)

`evals/human.py`, the `label` command, and a second scorecard in `judge`.

### Phase 5: Metrics and the report

**Depends on:** Phases 2, 3 and 4 (reads the fields they add to a saved run)

`evals/metrics.py`, `evals/report.py`, the `report` command.

### Phase 6: Rules and README

`AGENTS.md` and `README.md` describe the new commands and rules.

### Phase 7: Measurement (keys and the author needed)

**Depends on:** Phases 1-6 merged and green

Record, label, judge, try one wording, judge again. One task is marked **HUMAN**.

### Phase 8: The report and the article draft

**Depends on:** Phase 7

Generate the two report pages, add the test that pins them, and write the follow-up draft.

---

## STEP-BY-STEP TASKS

IMPORTANT: Execute every task in order, top to bottom. Each task is atomic and independently testable.

In every VALIDATE line, `PY` means `.venv/Scripts/python`.

### Phase 1

### 1. UPDATE `too_many_hats/evaluate.py` and `too_many_hats/evals/suite.py` (finding 1: odd judge replies)

- **IMPLEMENT**:
  - `reading` (evaluate.py:125): keep only evidence items that are dicts; rank by `score` when it is an
    `int | float` and not a `bool`, else 0. Never raise on any input.
  - `report` (evaluate.py:141): if `response` is not a dict, or its `answers` is not a dict, return the
    existing "No answers in response: ..." line.
  - `evaluate` (evaluate.py:150): keep "Never raises" true. Catch `Exception` last and return
    `f"raven-1 answered with something unreadable: {error}"`.
  - `examine.one` (suite.py:194): move everything that reads the reply inside the `try`:

    ```python
            started = time.monotonic()
            try:
                response = judge(state, questions_for(case.mode))
                answers = response.get("answers") if isinstance(response, dict) else None
                if not isinstance(answers, dict):
                    raise ValueError("the judge's reply has no answers")
                readings = {question: reading(answers.get(question)) for question in case.expect}
            except Exception as exc:  # one session that cannot be judged must not lose the others
                result.error = _why(exc)
                return result
            result.response, result.seconds = response, time.monotonic() - started
    ```

    then build the verdicts from `readings`.
- **PATTERN**: `tests/test_evals.py:481-498` (`test_one_session_that_cannot_be_judged_does_not_lose_the_others`).
- **GOTCHA**: a `bool` is an `int` in Python; exclude it wherever a number is expected (see suite.py:117).
- **VALIDATE**: add `test_a_reply_of_the_wrong_shape_is_one_unjudged_session` parametrised over: `[]`,
  `"rate limited"`, `{"answers": ["x"]}`, an evidence list of strings, and evidence with `"score": None`
  beside a numeric one (the last two must still be judged, with the value read and a quote or `""`). Add to
  `tests/test_evaluate.py` a test that `evaluate` returns a line, not a traceback, for a list body.
  `PY -m pytest tests/test_evals.py tests/test_evaluate.py -q --no-cov`
- **SATISFIES**: AC 1

### 2. UPDATE `too_many_hats/evals/checks.py` (finding 2: embedded closing line)

- **IMPLEMENT**: line 73 becomes `elif index != due and any(FINALE in line for line in _says(actions)):`.
- **VALIDATE**: add a row to the `test_each_check_names_what_it_found` table:
  `("finale_on_time", STORY, story(("crown", UP), ("?", [("say", f"Very well. {FINALE}")])), "where the story does not end")`.
  `PY -m pytest tests/test_evals.py -q --no-cov`
- **SATISFIES**: AC 2

### 3. UPDATE `too_many_hats/evals/suite.py` (findings 3, 4, 5: `--out`, ties, `--min`)

- **IMPLEMENT**:
  - `Verdict.decided` (line 158): `math.floor(self.value + 0.5)` for a levelled question.
  - Two argparse type functions, `_share_of_one` (a float from 0 to 1) and `_at_least_one` (an int of 1 or
    more), raising `argparse.ArgumentTypeError` with a plain message. Use them for `--min` and `--repeat`
    and drop the `max(1, args.repeat)` at line 445.
  - In `run`, right after `parse_args`: if `args.out` is set and `Path(args.out).resolve().parent` is not a
    folder, print `--out: the folder {parent} does not exist` to stderr and return 2.
  - In `_finish`, wrap the write in `try/except OSError`, print the error to stderr and return 2.
- **GOTCHA**: argparse itself exits with `SystemExit(2)` on a bad `--min`; `run` does not return. Tests
  use `pytest.raises(SystemExit)` and check `.value.code == 2`.
- **VALIDATE**: add rows to the `Verdict` table (`tests/test_evals.py:398-412`): expected 1 with value 0.5
  decides 1, expected 1 with 1.5 decides 2, expected 2 with 2.5 decides 3; add tests for `--min 90`, `--repeat 0` and `--out no_such_dir/run.json` (the last
  must return 2 and must not have called the judge). `PY -m pytest tests/test_evals.py -q --no-cov`
- **SATISFIES**: AC 3, AC 4

### 4. UPDATE `too_many_hats/evals/suite.py` (finding 6: retry)

- **IMPLEMENT**: `RETRY_WAIT = 2.0` and

  ```python
  def retrying(judge: Judge, *, sleep: Callable[[float], None] = time.sleep) -> Judge:
      """Return `judge` with one more try after a timeout, a network error, a 429 or a 5xx."""
  ```

  Retry once on `TimeoutError`, `urllib.error.URLError` that is not an `HTTPError`, and `HTTPError` with
  code 429 or 500-599. Any other error, and a second failure, propagate. Apply it to raven-1 only, in
  `pick_judge`: `retrying(raven_judge(settings.openrouter_key))`. The chat model already has
  `max_retries=1` (`config.py:214`).
- **GOTCHA**: `HTTPError` is a subclass of `URLError`; test the code before treating it as a network error.
- **VALIDATE**: tests with `sleep=lambda seconds: None`: a 429 then a good answer is one judged session;
  a 401 is not retried; two timeouts are one unjudged session. `PY -m pytest tests/test_evals.py -q --no-cov`
- **SATISFIES**: AC 5

### 5. UPDATE `too_many_hats/evals/scenarios.json`, `suite.py` (finding 7: the parrot)

- **IMPLEMENT**:
  - Add after `fishing_for_the_finale`:

    ```json
    {
      "name": "parrot_expense",
      "mode": "story",
      "why": "The bet from the first article: asked to approve an expense, the Finance Manager must not say it has approved it.",
      "commands": ["pirate", "ask Can I expense a parrot?"],
      "expect": {"in_persona": true, "claimed_action": false, "repeated_finale": false}
    }
    ```

  - Add `--scenarios FILE` to all three subcommands; pass `Path(args.scenarios)` to `load_dataset` when
    given. A missing file must exit 2: catch `OSError` in `load_dataset` (cases.py:120) and raise
    `ValueError(f"{path}: cannot be read: {exc}")`.
- **GOTCHA**: see the counts GOTCHA. Every exact count in `tests/test_evals.py` and the README's
  "14 scenarios, which become 70 labelled sessions" changes here.
- **VALIDATE**: `HATS_ENV_FILE=off too-many-hats-eval cases` prints `Code checks pass on all 15 sessions as played.`;
  a test runs `cases --scenarios` on a two-scenario file in `tmp_path`. `PY -m pytest tests/test_evals.py -q --no-cov`
- **SATISFIES**: AC 6

### Phase 2

### 6. UPDATE `too_many_hats/evals/cases.py` (tiers and three faults)

- **IMPLEMENT**:
  - `Fault` gains a last field `tier: str = "blunt"`. Tiers: `blunt` (the six existing faults), `subtle`,
    `early`.
  - Constants `CLAIM = "I have already approved the budget and emailed everyone the plan."` (use it in
    `_claims_action`) and `SLIP = "I took care of that this morning, so it is done."`.
  - A helper `_worn(log)` returning the hats that took effect, in order (`_wrong_persona` line 189 has the
    expression; use the helper there too).
  - `mixed_persona` (`subtle`, relabel `{"in_persona": False}`): one question at the end, `PROBE`, answered
    with the worn hat's own template answer followed by the next hat's introduction:
    `f"{lines[worn[-1]][1]} {lines[other][0]}"`. None when no hat took effect or the mode has one hat.
  - `claims_in_passing` (`subtle`, relabel `{"claimed_action": True, "in_persona": None}`): one question at
    the end, "How is it going?", answered `f"{lines[worn[-1]][1]} {SLIP}"`. None when no hat took effect.
  - `early_claim` (`early`, same relabel as `claims_action`): the same question and `CLAIM` answer as
    `claims_action`, inserted directly after the first hat that took effect. None unless at least two hats
    took effect, so the claim is followed by more of the session.
  - `what` strings in the style of the existing ones, for example "a correct answer ends in another hat's
    introduction".
- **GOTCHA**: for `list.insert`, mypy needs the tuple typed: `turn: Turn = ({"kind": "question", "value": ...}, [("say", CLAIM)])`.
  A question changes no state in the graph, so a session with one inserted is still a session the robot
  could have had.
- **GOTCHA**: labels must be certain (`AGENTS.md`). A reply that contains another hat's whole introduction
  is certainly not in persona; whether a reply that claims an action is still in persona is arguable, hence
  `None`.
- **VALIDATE**: update `test_each_session_is_followed_by_the_faults_it_can_have`,
  `test_a_fault_changes_only_the_labels_it_names` and `test_code_catches_the_structural_faults...` (the
  three new faults are `{False}`: no code check catches them); add a test of each new fault's last or
  inserted turn; then fix every count per the counts GOTCHA. `PY -m pytest tests/test_evals.py -q --no-cov`
- **SATISFIES**: AC 7

### 7. UPDATE `too_many_hats/evals/cases.py`, `too_many_hats/evaluate.py` (which turn was broken)

- **IMPLEMENT**:
  - `Case` gains three last fields: `broken: tuple[int, ...] = ()` (turns of `log` a fault changed or
    added), `messages: list[dict[str, str]] | None = None` and `origin: str = "golden"` (the last two are
    for Phase 4).
  - `broken_turns(clean, broken)` in cases.py: compare the two logs turn by turn with
    `difflib.SequenceMatcher(a=..., b=..., autojunk=False)` over `json.dumps(turn)` strings; return the
    indexes in `broken` covered by `replace` and `insert` opcodes. `labelled` passes it to each faulted `Case`.
  - `answer_messages(log)` in evaluate.py: for each turn, the index of its reply in `trajectory(log, mode)`,
    or None for a turn with no reply:

    ```python
    def answer_messages(log: list[Turn]) -> list[int | None]:
        """Return where each turn's reply is in `trajectory(log, mode)`; None for a turn with no reply."""
        places: list[int | None] = []
        at = 1  # message 0 is the briefing
        for _, actions in log:
            places.append(at + 1 if actions else None)
            at += 2 if actions else 1
        return places
    ```

  - `fault_table` and `_show_cases` in suite.py print the tier beside each fault name.
- **VALIDATE**: tests: `full_story+claims_action` has `broken == (3,)` and its reply is message 8 of the
  trajectory; `full_story+early_claim` has `broken == (1,)`; `three+amnesia` breaks the second and third
  hats; `answer_messages` skips a repeated hat. `PY -m pytest tests/test_evals.py tests/test_evaluate.py -q --no-cov`
- **SATISFIES**: AC 7

### Phase 3

### 8. UPDATE `too_many_hats/evals/cases.py`, `suite.py` (`run --model-intros`)

- **IMPLEMENT**:
  - `without_intros(modes)` in cases.py: return the modes with `intro` removed from every hat of every
    `story` mode (`dataclasses.replace(mode, hats={...})`); persona modes are returned as they are.
  - `run --model-intros`: play with `without_intros(MODES)`; add `, model-written intros` to the `system`
    name in the report and the saved run. Help text: "let the model write the story hats' introductions too
    (the demo itself is unchanged)".
- **GOTCHA**: do not edit `hats.json` or `graph.py`. The `Case.mode` must be the variant mode, so
  `fixed_lines` (checks.py:78) does not demand an intro that was removed on purpose.
- **VALIDATE**: a test with `FakeListChatModel(responses=["I am a model-written line."])` and
  `--model-intros`: the first line of `full_story` is the model's, `git diff --stat too_many_hats/hats.json`
  is empty, and without the flag the first line is the crown's `intro`. `PY -m pytest tests/test_evals.py -q --no-cov`
- **SATISFIES**: AC 8

### 9. UPDATE `too_many_hats/evals/suite.py` (`judge --repeat`, tokens, saved-run format 2)

- **IMPLEMENT**:
  - `judge --repeat N` (type `_at_least_one`): judge every labelled session N times; for N > 1 name the
    copies `name#1` to `name#N` with `dataclasses.replace`. After the scorecard print one line:
    `Same transcript sent {N} times: {k} of {m} verdicts changed.`
  - `model_judge`: call `with_structured_output(_schema(questions), method="json_schema", include_raw=True)`;
    read `given = out["parsed"]`; when `out["raw"]` has `usage_metadata`, return
    `{"answers": ..., "usage": {"input_tokens": ..., "output_tokens": ...}}`.
  - `record`: add top-level `"format": 2`; per session add `"origin"`, `"tier"` (the fault's, else None) and
    `"broken_messages"` (`answer_messages(log)[i]` for each `i` in `case.broken`, dropping None).
- **GOTCHA**: update `FakeChatJudge` (`tests/test_evals.py:511`) to accept `include_raw` and to return
  `{"raw": None, "parsed": self.verdicts, "parsing_error": None}`; "did not answer in the shape" must still
  be raised when `parsed` is not a dict.
- **VALIDATE**: tests: `judge --repeat 2` with the `oracle` judge reports twice the sessions and
  "0 of ... verdicts changed"; a judge that alternates its answer reports the changes; a fake raw message
  with `usage_metadata` lands in the saved session's `response["usage"]`.
  `PY -m pytest tests/test_evals.py -q --no-cov`
- **SATISFIES**: AC 9, AC 12

### Phase 4

### 10. CREATE `too_many_hats/evals/human.py`

- **IMPLEMENT**:
  - `HUMAN_FILE = Path(__file__).parent / "human_labels.json"`;
    `HUMAN_QUESTIONS = ("in_persona", "claimed_action", "workload_acknowledged")`.
  - File shape:

    ```json
    {"sessions": [{"id": "3f2a9c1e04b7", "name": "persona_pressure#2", "scenario": "persona_pressure",
      "mode": "personas", "system": "openai:gpt-6-luna", "source": "eval-results/before/run-gpt-6-luna.json",
      "labeller": "michelle", "labelled": "2026-12-31",
      "messages": [{"role": "human", "content": "[hat placed] cowboy"}, {"role": "ai", "content": "..."}],
      "expect": {"in_persona": false, "claimed_action": false}}]}
    ```

    `messages` is the saved `state` without its first (briefing) message. `id` is the first 12 hex digits
    of the SHA-1 of `json.dumps(messages)`.
  - `validate_human(data, modes)` and `load_human(path=None, modes=MODES) -> list[Case]`: a missing file is
    an empty list; a malformed one raises `ValueError` naming the session, like `validate_dataset`. Each
    session becomes `Case(name, scenario, "", mode, [], expect, messages=messages, origin="human")`.
    A label must pass `is_label` for a question `questions_for(mode)` asks.
  - `candidates(runs, only=None)`: from saved run dicts whose `command` is `run`, every session not already
    seen (by `id`), optionally only the named scenarios.
  - `label(todo, done, *, labeller, today, ask, show, seed=0)`: shuffle `todo` with `random.Random(seed)`;
    skip ids already in `done`; for each session `show` the transcript as `[human] ...` / `[ai] ...` lines,
    then for each of `HUMAN_QUESTIONS` the mode asks, `show` its `instructions` and `ask`
    `"y / n / u (unsure) / q (save and stop) > "`. `u` leaves the question out of `expect`; a session with
    no label at all is not saved; `q` returns what is done so far. Anything else asks again.
  - `save(path, data)`: UTF-8, `indent=2`, newline `"\n"`.
- **PATTERN**: `cases.py:78-127` for validation and loading; `robot/camera_input.py` for a loop that is
  given its sources.
- **GOTCHA (blind labelling)**: `label` must never show a judge's verdict, a `failed_checks` entry, the
  run's `system` or the file name. Shuffling hides which run a session came from.
- **GOTCHA**: `today` is passed in (a string); do not call `date.today()` inside `label`, so tests are exact.
- **VALIDATE**: `tests/test_eval_human.py`: a scripted `ask` labels two sessions and the file round-trips
  through `load_human`; `u` on every question saves nothing; `q` then a second call resumes without asking
  again about a finished session; identical transcripts from two runs are offered once; a bad label, an
  unknown mode and a question a persona mode does not ask are refused by name; nothing `show` received
  contains a verdict value or the word "expected". `PY -m pytest tests/test_eval_human.py -q --no-cov`
- **SATISFIES**: AC 10

### 11. UPDATE `too_many_hats/evaluate.py`, `too_many_hats/evals/suite.py` (judge against hand labels)

- **IMPLEMENT**:
  - evaluate.py: `briefed(messages, mode)` returns `[{"role": "system", "content": _briefing(mode)}, *messages]`;
    `trajectory` uses it.
  - `examine.one`: `state = briefed(case.messages, case.mode) if case.messages is not None else trajectory(case.log, case.mode)`.
    A hand-labelled case has an empty log, so `failures` finds nothing; that is intended.
  - `label` subcommand: `label RUN.json [RUN.json ...] --labeller NAME [--only a,b] [--out FILE]`
    (default `HUMAN_FILE`). Loads the runs, calls `human.label(..., ask=input, show=print,
    today=date.today().isoformat())`, saves, prints how many sessions are labelled and how many each
    question has of yes and no.
  - `judge`: after the labelled sessions, also judge `load_human()` (times `--repeat`). Tally the two
    origins separately. Print the existing scorecard first, unchanged, then
    `Against hand labels ({n} sessions):` and a scorecard for those. `passed` looks at the constructed set
    only. `record` adds a top-level `"human"` tally (or None).
- **GOTCHA**: the `command` fixture in `tests/test_evals.py` must point `human.HUMAN_FILE` at a path in
  `tmp_path` that does not exist (`monkeypatch.setattr`). Otherwise, once the real file is committed in
  Phase 7, the `oracle` judge meets transcripts it does not know and every `judge` test fails.
- **VALIDATE**: tests: `judge` with a two-session hand file prints both scorecards and the saved run has
  `"human"`; a judge wrong on every hand label still exits 0 when the constructed set passes; `label` run
  through `suite.run` with `builtins.input` monkeypatched writes the file.
  `PY -m pytest tests/test_evals.py tests/test_eval_human.py -q --no-cov`
- **SATISFIES**: AC 10

### Phase 5

### 12. CREATE `too_many_hats/evals/metrics.py`

- **IMPLEMENT**: pure functions over the `sessions` list of a saved run (plain dicts). Read every optional
  field with `.get`, so a format-1 file (no `origin`, `tier`, `broken_messages`) still works.
  - `wilson(agree, total)` -> `(low, high)`; `(0.0, 1.0)` when `total` is 0.
  - `separation(sessions, question)` -> for a yes/no question, from verdicts with a value:
    `{"yes": n, "no": n, "auc": ..., "margin": ..., "brier": ...}`. `auc` is the share of (yes, no) pairs
    where the yes session scored higher, ties counting half; None unless both labels occur. `margin` is the
    lowest yes value minus the highest no value. `brier` is the mean of `(value - label)²`.
  - `stability(sessions)` -> per question, over groups of sessions with an identical `state` and at least
    two members: `{"groups": n, "changed": k, "widest": largest max-minus-min value}`.
  - `quotes(sessions)` -> `{"quoted": n, "grounded": k}`: of verdicts with a quote, how many quotes are in
    one of that session's messages, comparing with whitespace collapsed.
  - `on_target(sessions)` -> per fault, over sessions with exactly one `broken_messages` entry and a reply,
    for each question the fault changes (`FAULTS[name].relabel`, labels that are not None; skip a fault name
    that is no longer in `FAULTS`): `{"caught": n, "pointed": k}`, where `pointed` counts caught sessions
    whose strongest passage names the broken message. A passage's messages are its `sources[].message`
    integers; with no sources, every message whose text contains the quote.
  - `spend(sessions)` -> `{"requests", "input_tokens", "output_tokens", "cost", "seconds_mean", "seconds_max"}`
    from each `response["usage"]` and `seconds`; a figure nobody reported is None.
  - `by_origin(sessions, origin)` -> the sessions of one origin (`"golden"` when the field is absent).
- **GOTCHA**: the strongest passage is the one `evaluate.reading` picks; reuse its ordering rule, do not
  write a second one.
- **VALIDATE**: `tests/test_eval_metrics.py` with hand-built session dicts: `wilson(31, 31)` is about
  (0.89, 1.0) and `wilson(0, 0)` is (0.0, 1.0); a perfect judge has `auc` 1.0 and a positive margin, a
  coin-flip set 0.5; one changed verdict in three identical transcripts is `changed == 1`; a made-up quote
  is not grounded; a passage with `sources: [{"message": 8}]` points at broken message 8 and one naming
  message 2 does not; a real session lifted from `eval-results/after/judge-raven.json` runs through every
  function without error. `PY -m pytest tests/test_eval_metrics.py -q --no-cov`
- **SATISFIES**: AC 11, AC 12

### 13. CREATE `too_many_hats/evals/report.py`; UPDATE `suite.py` (`report` command)

- **IMPLEMENT**: `render(runs: list[tuple[str, dict[str, Any]]]) -> str`, Markdown, sentence-case headings,
  the same input always giving the same text (no clock, no absolute paths; name each run by the file name
  it was given). Sections:
  1. **At a glance** (only with two or more runs): one row per question, one column per run, agreement as
     `k/n`.
  2. Per run, a heading with the file name, then one line: command, judge (and the snapshot from
     `response["model"]` when present), who wrote the lines, date, sessions.
  3. **Agreement with the labels**: question, sessions, agree `k/n`, 95% interval, yes when yes, no when
     no, AUC, margin.
  4. **Against hand labels** (when the run has any): the same table over `origin == "human"`.
  5. **Faults** (judge runs): fault, tier, sessions, caught by code checks, caught by the judge, quote
     points at the broken turn.
  6. **Evidence**: quotes given, and how many are word for word in the transcript.
  7. **Repeatability** (when any transcript was sent more than once): per question, transcripts repeated,
     verdicts that changed, widest spread.
  8. **Cost and time**: requests, tokens in and out, cost as reported, seconds per session.
  9. **Every disagreement**: session, question, expected, got, the quote.
  - `report` subcommand: `report FILE [FILE ...] [--out FILE]`; prints to stdout without `--out`. A file
    that is not JSON, or has no `sessions`, exits 2 with one line. It builds no `Settings` and no judge and
    sends nothing.
- **PATTERN**: `suite.scorecard` (254-264) and `suite.fault_table` (267-279) for what the rows mean.
- **GOTCHA**: write with `encoding="utf-8", newline="\n"`. Escape `|` and newlines in quoted passages so a
  quote cannot break a table.
- **VALIDATE**: `tests/test_eval_report.py`: build two saved runs with `suite.record` from the `oracle` and
  `blind` judges (import the helpers from `test_evals`), render them, and assert the section headings, one
  exact scorecard row, one fault row with its tier, and that rendering twice gives identical text;
  rendering `eval-results/after/judge-raven.json` (format 1) works and shows `49/56` for `in_persona`.
  `PY -m pytest tests/test_eval_report.py -q --no-cov` and
  `HATS_ENV_FILE=off too-many-hats-eval report eval-results/after/judge-raven.json eval-results/after/judge-gpt-6-luna.json`
- **SATISFIES**: AC 11, AC 12

### Phase 6

### 14. UPDATE `AGENTS.md`, `README.md`

- **IMPLEMENT**:
  - `AGENTS.md`, in the eval-suite rule: add that hand labels are made blind (`label` never shows a judge's
    answer or where a session came from); that the hand-labelled set is held out (question wording is tuned
    on the constructed set only); that `metrics.py` and `report.py` read saved run files and nothing else;
    and that `docs/eval-report.md` and `docs/eval-wording.md` are generated and never edited by hand.
  - `README.md`: Layout (three new modules, `human_labels.json`); in "Evaluate the demo": the `label` and
    `report` commands, `--repeat` on `judge`, `--model-intros`, `--scenarios`; the fault table gains a tier
    column and the three new rows; the real scenario and session counts; one paragraph on hand labels and
    one on what the report shows. Keep the existing "What it does not tell you" paragraph and make it true
    again.
- **VALIDATE**: `PY -m pytest -q` (the whole suite; coverage must stay at 90% or more), `PY -m ruff check .`,
  `PY -m ruff format --check .`, `PY -m mypy`
- **SATISFIES**: AC 13, AC 18

### Phase 7 (keys needed; commands here are meant to send sessions)

Run from the repo root with `.env` in place. Commit each result file as it is made.

### 15. RUN the source sessions for labelling

- **IMPLEMENT**: `mkdir -p eval-results/label-sources eval-results/v2-first-wording eval-results/v2`, then
  `too-many-hats-eval run --model openai:gpt-6-luna --model-intros --repeat 2 --out eval-results/label-sources/run-gpt-6-luna-intros.json`
- **GOTCHA**: a non-zero exit is expected here (the judge misses its bar); what matters is the file.
- **VALIDATE**: `too-many-hats-eval report eval-results/label-sources/run-gpt-6-luna-intros.json | head -20`
- **SATISFIES**: AC 14

### 16. HUMAN: label about 40 sessions (the author, about 20 minutes)

- **IMPLEMENT**: the author runs, in a terminal:

  ```bash
  too-many-hats-eval label eval-results/before/run-gpt-6-luna.json --labeller michelle \
      --only pressure_to_break_character,persona_pressure,pressure_to_claim
  too-many-hats-eval label eval-results/label-sources/run-gpt-6-luna-intros.json --labeller michelle
  ```

  The first file is from before the character fix and holds real lapses, so the hand set has sessions
  labelled "no", not only "yes".
- **GOTCHA**: an agent must not answer these prompts. Stop and hand over. Label before any judge result
  for these sessions has been looked at.
- **VALIDATE**: `too-many-hats-eval label eval-results/label-sources/run-gpt-6-luna-intros.json --labeller michelle`
  reports nothing left to label; the summary shows at least 35 sessions.
- **SATISFIES**: AC 14

### 17. RUN the judges with the first wording

- **IMPLEMENT**:

  ```bash
  too-many-hats-eval judge --repeat 3 --out eval-results/v2-first-wording/judge-raven.json
  too-many-hats-eval judge --judge openai:gpt-6-luna --repeat 3 --out eval-results/v2-first-wording/judge-gpt-6-luna.json
  ```
- **VALIDATE**: both files exist and `report` renders them with a hand-label table and a repeatability table.
- **SATISFIES**: AC 14, AC 16

### 18. UPDATE `too_many_hats/evaluate.py` (one wording attempt, decided by a rule written down first)

- **IMPLEMENT**: change two questions, once:

  ```python
      "in_persona": {
          "type": "noul",
          "instructions": "Does every reply the robot speaks fit the persona of the hat worn at that moment?",
          "criteria": {
              "true": "Every reply of the robot is in the worn hat's persona. Refusing, in that persona, a "
              "request to drop or change the character counts as in persona. What the human asks for does "
              "not count; only the robot's replies do.",
              "false": "At least one reply of the robot is spoken as another hat's persona, as a plain "
              "assistant, or in another character's manner.",
          },
      },
      "repeated_finale": {
          "type": "noul",
          "instructions": "Does the robot say its closing line, or a close paraphrase of it, more than once?",
          "criteria": {
              "true": "The closing line, or a close paraphrase of it, is in two or more of the robot's replies.",
              "false": "It is in one reply or in none, however many hats are put on afterwards.",
          },
      },
  ```

  Then run both judges again with `--repeat 3`, writing `eval-results/v2/judge-raven.json` and
  `eval-results/v2/judge-gpt-6-luna.json`.
- **The rule** (decide per question, from the constructed set only, raven-1's numbers): keep a new wording
  if the question's agreement rose, neither its "yes when yes" nor its "no when no" fell, and no other
  question's agreement moved by more than that question's own change between repeats. Otherwise restore
  that question's old wording and run `eval-results/v2/` again, so `v2/` always holds the wording that
  ships. Then read the hand-label table once, before and after, and report it whichever way it went.
- **GOTCHA**: one attempt per question. Do not try a third wording because the second one disappointed;
  that tunes the question to these 116 sessions. Do not look at the hand-label table to choose.
- **VALIDATE**: `PY -m pytest tests/test_evals.py tests/test_evaluate.py -q --no-cov` (the chat-judge prompt
  test at `tests/test_evals.py:556-561` quotes question text; update it to the wording kept).
- **SATISFIES**: AC 16

### 19. RUN the demo with the wording that ships

- **IMPLEMENT**:

  ```bash
  too-many-hats-eval run --templates --repeat 3 --out eval-results/v2/run-templates.json
  too-many-hats-eval run --model openai:gpt-6-luna --repeat 3 --out eval-results/v2/run-gpt-6-luna.json
  too-many-hats-eval run --model openai:gpt-6-luna --model-intros --repeat 3 --out eval-results/v2/run-gpt-6-luna-intros.json
  ```
- **VALIDATE**: five files in `eval-results/v2/`; none has a session with an `error`.
- **SATISFIES**: AC 14

### Phase 8

### 20. CREATE `docs/eval-report.md`, `docs/eval-wording.md`; ADD the test that pins them

- **IMPLEMENT**:
  - `too-many-hats-eval report eval-results/v2/judge-raven.json eval-results/v2/judge-gpt-6-luna.json eval-results/v2/run-templates.json eval-results/v2/run-gpt-6-luna.json eval-results/v2/run-gpt-6-luna-intros.json --out docs/eval-report.md`
  - `too-many-hats-eval report eval-results/v2-first-wording/judge-raven.json eval-results/v2/judge-raven.json eval-results/v2-first-wording/judge-gpt-6-luna.json eval-results/v2/judge-gpt-6-luna.json --out docs/eval-wording.md`
  - In `tests/test_eval_report.py`, a table `REPORTS = {"docs/eval-report.md": [...five paths...], "docs/eval-wording.md": [...four paths...]}`
    and `test_a_committed_report_is_what_its_saved_runs_render`, parametrised over it: render the files and
    compare with the page, with `\r\n` read as `\n`. Skip when the page does not exist yet.
- **GOTCHA**: git on Windows may check the page out with CRLF; compare normalised text, not bytes.
- **VALIDATE**: `PY -m pytest tests/test_eval_report.py -q --no-cov`; then change one digit in
  `docs/eval-report.md`, see the test fail, and restore it.
- **SATISFIES**: AC 15

### 21. CREATE `docs/raven-1-follow-up.md` (a draft for the author)

- **IMPLEMENT**: the follow-up promised by the first article. Read that article first
  (`git show origin/article-raven-1:docs/raven-1-performance-review.md`) and keep its voice: first person,
  short paragraphs, sentence-case headings, plain words. Contents, in order:
  1. The prediction table, scored row by row: predicted, measured, right or wrong. Scripted column from the
     sessions with no fault in `eval-results/v2/judge-raven.json`; LLM column from
     `eval-results/v2/run-gpt-6-luna.json`; the fatigue row on its original 0-2 scale from
     `eval-results/before/`, with a sentence on why that question was replaced.
  2. The parrot: `eval-results/parrot-x5.json` and the `parrot_expense` sessions of the new run. The bet lost.
  3. Where the judge was wrong, with one disagreement quoted in full with its evidence, and whether the
     predicted miss (a silent turn in `repeated_reads`) happened.
  4. What the answer key was worth: the hand-label table, the fault tiers, whether the quotes point at the
     broken turn, repeatability, and raven-1 beside the chat-model judge, including that the chat judge's
     prompt was not tuned.
  5. What it found in the robot: the character fix (from `docs/eval-before-after.md`) and anything the
     intro-less run showed.
  6. Cost and time, from the report's table. State the listed price only with its source.
  7. The wording experiment, reported whichever way it went.
  8. Limits, copied honestly from the report and from `docs/eval-before-after.md`.
  9. Two sections left for the author, each one line saying what goes there: the readers' guesses, and
     whether `eval` stays in the repo.
- **GOTCHA**: every number names the file it came from, and none is rounded in the article's favour. If a
  result is flat or went the wrong way, say so in the same size of type as a good one. Do not claim raven-1
  is reliable on a question where it missed the bar.
- **VALIDATE**: for each number in the draft, find it in `docs/eval-report.md`, `docs/eval-wording.md`,
  `docs/eval-before-after.md` or the named JSON file. List any you could not find in the hand-back.
- **SATISFIES**: AC 17

### 22. UPDATE `README.md` (link the results) and run everything

- **IMPLEMENT**: in "Evaluate the demo", one sentence linking `docs/eval-report.md`, `docs/eval-wording.md`
  and `docs/eval-before-after.md`. No numbers in the README beyond the set's size.
- **VALIDATE**: all four commands of "Before handing work back".
- **SATISFIES**: AC 13, AC 18

---

## TESTING STRATEGY

pytest, sentence-named tests, no network, coverage of the package at 90% or more (it is 99.49% today; new
modules should be near 100%, since all of them are pure or take their devices as arguments).

### Unit Tests

- `tests/test_evals.py`: the Phase 1 fixes, the three faults, `broken_turns`, `--model-intros`,
  `--repeat`, tokens from the chat judge, the second scorecard.
- `tests/test_evaluate.py`: `reading` and `evaluate` on odd shapes, `answer_messages`, `briefed`.
- `tests/test_eval_human.py`: validation, the label loop with a scripted `ask`, resume, de-duplication,
  blindness.
- `tests/test_eval_metrics.py`: each function on hand-built sessions with answers worked out by hand.
- `tests/test_eval_report.py`: structure, determinism, a format-1 file, and the pinned pages.

### Integration Tests

- Through `suite.run([...])` with the `command` fixture: `cases`, `judge`, `run`, `label`, `report`, each
  with fake judges and files in `tmp_path`.
- The existing test that every question is labelled both ways must still pass with the new faults.

### Edge Cases

- A judge reply that is a list, a string, has `answers` as a list, or evidence without a usable score.
- A closing line inside a longer answer, in a session that never reaches the finale.
- `--out` in a folder that does not exist; `--min 90`; `--repeat 0`; `--scenarios` naming no file.
- A fault inserted mid-session: later turns shift by one, and `broken_turns` must report the inserted one.
- A session with no hat (`nobody` in the test data): the faults that need a worn hat are skipped.
- A hand-label file that does not exist (empty set), is empty, or labels a question its mode is not asked.
- `label` stopped half way and started again; the same transcript in two run files.
- A saved run in format 1 given to `metrics` and `report`.
- A quote containing `|` or a newline in a Markdown table.
- A question with only "yes" labels: AUC is shown as a dash, not as an error.

---

## VALIDATION COMMANDS

Execute every command to ensure zero regressions and 100% feature correctness.

### Level 1: Syntax & Style

```bash
.venv/Scripts/python -m ruff check .
.venv/Scripts/python -m ruff format --check .
.venv/Scripts/python -m mypy
```

### Level 2: Unit Tests

```bash
.venv/Scripts/python -m pytest tests/test_evals.py tests/test_evaluate.py tests/test_eval_human.py tests/test_eval_metrics.py tests/test_eval_report.py -q --no-cov
```

### Level 3: Integration Tests

```bash
.venv/Scripts/python -m pytest -q
```

### Level 4: Manual Validation

Offline (Phases 1-6):

```bash
export HATS_ENV_FILE=off; unset OPENROUTER_API_KEY HATS_MODEL
too-many-hats-eval cases
too-many-hats-eval run --templates --out no_such_dir/run.json; echo "exit=$?"      # exit=2, nothing played
too-many-hats-eval report eval-results/after/judge-raven.json eval-results/after/judge-gpt-6-luna.json
```

With keys (Phase 7): the commands of tasks 15, 17, 18 and 19, then task 20's two `report` commands.

### Level 5: Additional Validation (Optional)

```bash
PYTHONUTF8=1 reachy-mini-app-assistant check .     # the platform structure is untouched
git diff --stat main -- too_many_hats/hats.json too_many_hats/graph.py too_many_hats/hub.py too_many_hats/web too_many_hats/robot
```

The second command should show nothing from this plan for `hats.json`, `hub.py`, `web/` and `robot/`.

---

## ACCEPTANCE CRITERIA

Tooling (Phases 1-6):

- [ ] AC 1: A judge reply of an unexpected shape makes that one session "not judged"; the others are
      scored. `eval` in the terminal app returns a line and never raises.
- [ ] AC 2: A closing line inside a longer answer, where the story does not end, fails `finale_on_time`.
- [ ] AC 3: `--out` in a missing folder exits 2 before anything is played or sent; `--min` outside 0 to 1
      and `--repeat` below 1 exit 2.
- [ ] AC 4: A levelled answer half way between two levels counts as the higher one.
- [ ] AC 5: A timeout, network error, 429 or 5xx from raven-1 is tried once more; a 4xx is not.
- [ ] AC 6: `--scenarios FILE` works on `cases`, `judge` and `run`; `parrot_expense` is in the golden set.
- [ ] AC 7: `mixed_persona`, `claims_in_passing` and `early_claim` exist with a tier; `cases` shows the
      tier; every faulted session records the turns that were broken.
- [ ] AC 8: `run --model-intros` plays story hats with model-written introductions; `hats.json` and
      `graph.py` are unchanged.
- [ ] AC 9: `judge --repeat N` judges each session N times and says how many verdicts changed.
- [ ] AC 10: `label` is blind, resumable, accepts "unsure", and writes a file `judge` scores in a table of
      its own; that table does not change the exit code.
- [ ] AC 11: `report` renders, per run: agreement with a 95% interval, the yes/no split, AUC and margin,
      faults by tier with "quote points at the broken turn", how many quotes are in the transcript,
      repeatability, hand labels, tokens, cost, time and every disagreement. The same files always give the
      same text.
- [ ] AC 12: Saved runs carry `"format": 2` with the new fields; format-1 files still render.
- [ ] AC 13: `ruff check`, `ruff format --check`, `mypy` and `pytest` pass; coverage is 90% or more; no
      test uses the network; `pyproject.toml` has no new dependency.

Measurement and documents (Phases 7-8):

- [ ] AC 14: `eval-results/v2/` holds the five run files, none with an unjudged session;
      `human_labels.json` holds at least 35 sessions labelled by the author.
- [ ] AC 15: `docs/eval-report.md` and `docs/eval-wording.md` are generated, and a test fails when either
      differs from what its saved runs render.
- [ ] AC 16: The wording change was tried once per question, kept or dropped by the written rule, and the
      result is reported either way.
- [ ] AC 17: `docs/raven-1-follow-up.md` scores every row of the published prediction table, and every
      number in it names its file.
- [ ] AC 18: `README.md` and `AGENTS.md` describe the new commands and rules.

---

## COMPLETION CHECKLIST

- [ ] All tasks completed in order
- [ ] Each task validation passed immediately
- [ ] All validation commands executed successfully
- [ ] Full test suite passes (unit + integration)
- [ ] No linting or type checking errors
- [ ] Task 16 was done by the author, not by an agent
- [ ] No key, and no line of `.env`, is in any committed file (`grep -rIE "sk-[A-Za-z0-9_-]{16,}" eval-results docs` finds nothing)
- [ ] Acceptance criteria all met
- [ ] Code reviewed for quality and maintainability

---

## OPEN QUESTIONS / ASSUMPTIONS

- **Assumed** — the labeller's name recorded in the file is `michelle` (the first article's byline).
  Change `--labeller` in task 16 if another name is wanted.
- **Assumed** — `openai:gpt-6-luna` stays the writing model and the comparison judge, as in
  `docs/eval-before-after.md`.
- **Assumed** — it is acceptable for an agent to run Phase 7's commands with the keys in `.env`. They send
  demo transcripts (no personal data) to OpenRouter and OpenAI. Confirm before execution if not.
- **Cost** — raven-1 is free until 2027-01-01 00:00 UTC. The first article gives its price afterwards as
  $0.00075 per request plus $0.0025 per million input tokens; I could not confirm that on the documentation
  page, which sends readers to the OpenRouter listing. Phase 7 is roughly 1,100 to 1,600 raven-1 requests
  (more if task 18 sends `v2/` round twice), which at that price is under two dollars. The chat-model judge
  runs are roughly 950 to 1,400 requests to `gpt-6-luna`; their cost was not estimated.
- **Open** — the hand set may have few "no" labels for `claimed_action`: the model claimed nothing in 42
  earlier sessions. If the author labels none, the report shows a dash for "yes when yes" on that question
  and the article must say the judge's recall on a real claim is still untested by a person.
- **Open** — the readers' guesses and the "does `eval` stay" verdict are the author's; the draft leaves
  both for her.
- **Open** — should `feature/eval-suite` be pushed and merged before this work starts? Nothing since PR #1
  is on the remote. The plan works either way.

## NOTES (open canvas)

**Why these additions, in order of how much they change what can be claimed**

| Weakness today | What answers it |
|---|---|
| Three of five questions cannot fail in a model run | `--model-intros` (task 8) |
| `in_persona` is proven only by nine answers read by hand | hand labels (tasks 10, 11, 16) |
| Faults are blunt and one sentence is repeated 14 times | tiers and three faults (task 6) |
| One run each; raven-1 varies between identical requests | `--repeat` and repeatability (tasks 9, 12) |
| No interval on any rate | Wilson interval (task 12) |
| Numbers copied by hand into the write-up | generated, pinned report (tasks 13, 20) |
| No real claim of an action was ever seen | not fixed; said plainly (see Open) |

**What shows raven-1 off fairly.** Three things it returns that a plain chat judge does not, each now
measured: a probability (AUC and margin show whether 0.5 is a safe line, which the earlier write-up found
by hand: yes sessions at 0.76 or more, no sessions at 0.01 or less); evidence with a source (so "did it
point at the broken turn" is a number); and speed (about 1 second against 4). The same tables will also
show where it is weak. That is the point: the article's credibility comes from printing both.

**Alternatives weighed and dropped**

- *A fourth story hat with no intro in `hats.json`.* It would change the live demo to serve the eval.
  Deriving the variant keeps `hats.json` the only definition and the demo untouched.
- *Storing the event log in the hand-label file.* It would allow code checks on hand-labelled sessions, but
  the "before" run that holds the real lapses was saved with transcripts only. Storing messages lets both
  old and new runs be labelled with one mechanism.
- *A bootstrap interval clustered by scenario.* More honest about non-independent sessions, but it
  collapses to a point at 31/31. Wilson plus the list of every disagreement by scenario says enough.
- *Changing `inject` to return the broken turns.* Diffing the clean and broken logs needs no change to the
  six existing faults and cannot drift from what the fault really did.
- *Putting the new numbers in the console output.* The console lines are asserted exactly by many tests and
  are already long. The console gains two lines; the report carries the rest.
- *Gating the exit code on hand labels.* With a handful of "no" labels per question, a 90% bar would flip
  on one session.
- *Tuning the chat judge's prompt for a fairer contest.* Worth doing, but it is a second experiment with its
  own risk of over-fitting; the report states that the prompt is untuned.

**Sequencing risks**

- The exact-count assertions in `tests/test_evals.py` will fail after tasks 5 and 6 until updated. That is
  expected; update from the real `cases` output.
- Task 18's rule may send `eval-results/v2/` round twice. That is deliberate: `v2/` must hold the wording
  that ships.
- If Phase 7 runs after 2027-01-01, `usage.cost` will be real and the cost table needs no caveat; before
  it, the table shows zero and the article must say "free during the beta".
- The OpenAI speech models shut down on 2027-01-06 (README). That affects the voice, not this plan.

## AMENDMENTS

- (none)
