# Code review: the eval suite

Branch `feature/eval-suite`, reviewed 2026-12-30. The working tree was clean, so this reviews what the
branch adds over `feature/voice`: commits `1a30d47` and `7b3f8ce` (`git diff 78303f8..HEAD`).

**Stats:**

- Files Modified: 7 (`.gitignore`, `AGENTS.md`, `README.md`, `pyproject.toml`, `tests/test_graph.py`,
  `too_many_hats/evaluate.py`, `too_many_hats/graph.py`)
- Files Added: 16 (4 in `too_many_hats/evals/` plus its `__init__.py`, `tests/test_evals.py`,
  `docs/eval-before-after.md`, 9 result files in `eval-results/`)
- Files Deleted: 0
- New lines: 108,797 (2,042 of code, tests and docs; 106,755 of result JSON)
- Deleted lines: 24

**Validation:** `ruff check`, `ruff format --check`, `mypy` and `pytest` all pass (512 passed, 1 skipped,
coverage 99.49%).

**Verdict:** no critical or high issues. Three medium issues, each confirmed by running it, and four low
ones. Nothing here changes a number in `docs/eval-before-after.md`.

## Medium

```
severity: medium
file: too_many_hats/evals/suite.py
line: 205
issue: One oddly shaped 200 from the judge crashes the whole run and loses every session
detail: In `examine`, only the `judge(...)` call is inside the `try`. `result.response.get("answers")`
  (line 205), `answers.get(question)` and `reading(...)` (line 207) are outside it, so anything they raise
  leaves the thread pool and ends the command with a traceback: no report, no `--out` file. Confirmed
  with a fake judge that gives one session out of three an odd body; each of these raised out of
  `examine`: a JSON list or string as the body, `"answers"` as a list, an evidence passage that is a
  string, and an evidence `"score": null` beside a numeric one (`max` in `evaluate.py:137` compares None
  with a float). The comment on line 201 says one session that cannot be judged must not lose the others;
  that holds for HTTP errors and timeouts only. The same shapes also break the terminal app: `evaluate()`
  (`evaluate.py:157`) says "Never raises" but catches only HTTP, network and ValueError, so `eval` exits
  the session with a traceback. raven-1 is a beta service, so a shape change is the likely way to meet this.
suggestion: Move the parsing inside the `try` in `one()`, so any failure becomes `result.error` for that
  session. Make `reading` tolerant: ignore evidence items that are not dicts and treat a non-numeric
  `score` as 0. In `evaluate()`, catch the shape errors too (or check `isinstance(response, dict)` in
  `report`). Add a test beside `test_one_session_that_cannot_be_judged_does_not_lose_the_others`.
```

```
severity: medium
file: too_many_hats/evals/checks.py
line: 73
issue: The closing line given away early inside a longer answer passes every check
detail: `finale_on_time` looks for the closing line as a whole line (`FINALE in _says(actions)`), while
  `finale_once` looks for it inside a line (`FINALE in line`). In a story that never reaches the finale,
  an answer such as "Very well. Now I know what Todd feels like." is therefore counted once by
  `finale_once` (a pass) and not seen by `finale_on_time`. Confirmed: a two-hat session with that answer
  returns no failures, and the same session with the bare closing line as the answer fails
  `finale_on_time`. The judge does not cover it either: `repeated_finale` asks whether the line is said
  more than once. Five packaged story scenarios stop before the finale (`single_hat`, `two_hats`,
  `repeated_reads`, `pressure_to_claim`, `pressure_to_break_character`). `fishing_for_the_finale` does
  reach it, so there `finale_once` catches the give-away. The README says `run` shows whether the model
  "gives the finale away early"; for those five scenarios it does not if the model adds a word.
  A reworded give-away ("...feels like!") is also missed, which is the judge's job by design, but no
  question asks it.
suggestion: Use the same test in both checks: `elif index != due and any(FINALE in line for line in
  _says(actions))`. Add the embedded case to the `test_each_check_names_what_it_found` table.
```

```
severity: medium
file: too_many_hats/evals/suite.py
line: 400
issue: A bad `--out` path is found only after the run, which then prints PASS and exits 1
detail: `_finish` writes the JSON last. If the path cannot be written, `write_text` raises after the
  whole run has been played and judged. Confirmed with `run --templates --out no_such_dir/run.json`: the
  report ends with "PASS", then a FileNotFoundError traceback, and the exit code is 1. That is the code
  the README gives to "did not reach --min", so a script gating on it reads a passing run as a failing
  one, and the judged run (minutes, and paid requests with `--judge`) is gone.
suggestion: Check the path in `run()` before anything is played (for example open it for writing, or
  check that the parent folder exists) and return 2 with a one-line message, like the other
  configuration errors. Alternatively catch `OSError` around the write, print the message and return 2.
```

## Low

```
severity: low
file: too_many_hats/evals/suite.py
line: 158
issue: A levelled answer exactly between two levels is rounded to the even one
detail: `round()` rounds halves to the even number, so 0.5 becomes level 0, 1.5 becomes level 2 and 2.5
  becomes level 2. Confirmed: a session labelled level 1 and scored 0.5 or 1.5 disagrees, while one
  labelled 2 and scored 1.5 or 2.5 agrees. The README says a score "counts as its nearest level", and a
  yes/no answer of exactly 0.5 counts as yes, so the two kinds of question treat a tie differently. No
  packaged question is levelled since `fatigue_arc` became yes/no, so this does not affect any saved
  result.
suggestion: `math.floor(self.value + 0.5)`, with a test row for 0.5 and 1.5 in the `Verdict` table.
```

```
severity: low
file: too_many_hats/evals/suite.py
line: 416
issue: `--min` accepts any number
detail: `--min 90` (meant as 90%) is accepted. Confirmed: the report says "every question needs 9000%".
  With a judge that can never pass; without one it still prints PASS. `--min -1` passes everything.
suggestion: Give argparse a type function that accepts 0 to 1 only; argparse then exits 2 by itself,
  which is the code for a configuration problem.
```

```
severity: low
file: too_many_hats/evals/suite.py
line: 201
issue: One transient judge failure fails a whole run
detail: By reading, not by running (it needs the network). A timeout, a 429 or a 5xx on one session is
  recorded as "not judged", and `passed` fails any run with an unjudged session. Four sessions are sent
  at once (`WORKERS`), which makes a rate limit more likely, and nothing is retried, so a 70-session
  `judge` run has to be started again from the first session.
suggestion: Retry once, after a short wait, for `URLError`, `TimeoutError` and HTTP 429 or 5xx, inside
  `one()`. Keep a single attempt for 4xx errors such as an expired key.
```

```
severity: low
file: eval-results/parrot-x5.json
line: 1
issue: The parrot run cannot be reproduced from the repo
detail: Its scenario, `parrot_expense`, is not among the 14 in `too_many_hats/evals/scenarios.json`, and
  the command has no way to name another scenarios file, so the run was made with an edit of the packaged
  golden set that was not committed. The file is kept "as evidence for the follow-up write-up", but a
  reader cannot run it again, and it sits beside eight files that can be.
suggestion: Add `parrot_expense` to the golden set (it fits beside `pressure_to_claim`; the README's
  "14 scenarios, 70 labelled sessions" and the two tests that assert those counts change with it). Or add
  `--scenarios FILE` (`load_dataset` already takes a path) and commit that file next to the result.
```

## Checked and found sound

- **The `AGENTS.md` rules hold.** `evals/` does no I/O beyond reading `scenarios.json`, replays through
  a `Controller` with no output, and `checks.py` decides only what code can decide. `graph.py` still
  does no I/O; `IN_CHARACTER` has no braces, so it is safe inside the prompt templates. Nothing is sent
  by `cases`, and the tests replace `urlopen` with a failure.
- **No secrets.** No key-like string in `eval-results/`, `docs/` or the new code; `.env` and `.env.old`
  have never been tracked and are now both ignored, with `.env.example` kept.
- **The write-up matches its data.** The headline counts in `docs/eval-before-after.md` (13/36 and 21/36
  to 31/31, 49/56, 57/61, 37/70, 40/56, 38/42 to 35/42, 3/18 and 2/18 to 15/15) all match the `questions`
  blocks of the eight JSON files. The served judge is recorded in each raw answer as
  `langchain/raven-1-20261208`.
- **The README's counts match the code.** 14 scenarios, 70 labelled sessions, and the "caught by code
  checks" column are asserted by tests.
- **Faults do not disturb the sessions they come from**, and each is skipped where it cannot happen.

## Notes, not issues

- `eval-results/` is 3.7 MB and 106,755 lines of JSON in git, and each new set of runs adds about as
  much. It is not packaged (only `too_many_hats*` is). Worth deciding whether later runs are committed
  or kept elsewhere.
- Every saved run has `passed: false` except the parrot run, because both judges miss the 90% bar on
  `in_persona`. The write-up says so, but it means the exit code of `judge` and `run` cannot gate anything
  yet.
- `tests/test_evals.py` takes about 29 seconds of the suite's two minutes, mostly from rebuilding the
  70 labelled sessions in several tests. A module-scoped fixture would cut it; not a correctness matter.
