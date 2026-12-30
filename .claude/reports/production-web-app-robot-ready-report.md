# Implementation Report — Production-grade Too Many Hats: browser, simulated robot, real robot with NFC hats

**Plan**: `.claude/plans/production-web-app-robot-ready.md`   **Branch**: `feature/production-web-app-robot`   **Status**: COMPLETE (code and automated checks); three hardware-dependent checks remain for the user (see "Not verified")

## Summary

The terminal simulation is now an installable package, `too_many_hats`, that runs three ways from one
codebase: a browser app with a drawn robot (`too-many-hats-web`), a Reachy Mini app against the SDK's
simulator or the real robot (`too-many-hats-robot`), and the original terminal app (`too-many-hats`).
Every event, whatever its source, goes through `SessionHub.dispatch`; results reach browsers over a
WebSocket and are played on the output attached to the session. Session memory persists in SQLite, a
model failure falls back to the templates, and a tag tool (`too-many-hats-tags`) prepares the real hats.

## Tasks completed

- 1 packaging → `pyproject.toml` (CREATE), `too_many_hats/__init__.py` (CREATE), `tests/wardrobe.py` (CREATE), `.gitignore` (UPDATE); `graph.py`, `keyword_simulator.py`, `hats.json`, `test_graph.py`, `test_simulator.py` moved with `git mv`; `requirements.txt` deleted
- 2 wardrobe validation → `too_many_hats/hats.py` (CREATE), `graph.py` (UPDATE)
- 3 settings → `too_many_hats/config.py` (CREATE)
- 4 graph hardening → `too_many_hats/graph.py` (UPDATE: `checkpointer` parameter, template fallback, logging)
- 5 adapters → `too_many_hats/adapters.py` (CREATE)
- 6 controller and CLI → `too_many_hats/controller.py`, `cli.py`, `__main__.py` (CREATE); root `main.py` deleted
- 7 hub → `too_many_hats/hub.py` (CREATE)
- 8 web API → `too_many_hats/web/{__init__,app,schemas}.py` (CREATE)
- 9-10 browser UI → `too_many_hats/static/{index.html,app.js,style.css}` (CREATE)
- 11 rehearsal mode → verified by hand (no code change needed)
- 12 quality gates → ruff, strict mypy, 90% coverage gate in `pyproject.toml`; `.github/workflows/ci.yml` (CREATE)
- 13, 20 docs → `README.md` (REWRITE), `AGENTS.md` (CREATE)
- 14 poses and speech → `too_many_hats/robot/{__init__,poses,speech}.py` (CREATE)
- 15 Reachy output → `too_many_hats/robot/reachy_output.py` (CREATE)
- 16 NFC input → `too_many_hats/robot/nfc_input.py` (CREATE)
- 17 tag tool → `too_many_hats/robot/tags.py` (CREATE)
- 18 Reachy Mini app → `too_many_hats/main.py`, root `index.html`, `style.css` (CREATE)
- 19 simulator → `tests/test_sim.py` (CREATE); run against the mock daemon

## Tests added

224 tests pass, 1 skipped (`test_sim.py`, which needs a running simulator daemon). Coverage 99%.

- `tests/test_hats.py` — every validation rule, malformed JSON, the file named in the error
- `tests/test_config.py` — defaults, every override, every invalid value named, robot defaults, model construction
- `tests/test_adapters.py` — recording/terminal outputs, scripted/keyboard inputs, a failed action does not skip the rest
- `tests/test_graph.py` (extended) — failing and blank model fall back to templates, every move is a known posture
- `tests/test_simulator.py` (extended) — fixed thread id, `snapshot()`
- `tests/test_cli.py` — terminal app, `python -m too_many_hats`, exit code 2 on a bad setting
- `tests/test_hub.py` — parity with a plain controller, session isolation, reset keeps the id, listeners, fake-robot rehearsal, failing output, SQLite persistence across a restart, 8-thread concurrency
- `tests/test_web.py` — every route, 422 cases with state unchanged, WebSocket push (including an event dispatched from a plain thread), bad-session close code 1008, rehearsal wiring, persistence across two app instances, static assets offline and free of `innerHTML`
- `tests/test_robot_output.py` — pose per posture, speech timing, busy retries, the whole story through the hub, clip caching, real `pyttsx3` synthesis from a worker thread (ran here on Windows)
- `tests/test_nfc_input.py` — debounce, swap without a gap, unknown/blank/unreadable tags, outage and recovery, the daemon's captured JSON, finale through the hub
- `tests/test_tags.py` — each subcommand, every write error code, reader off (503), read-back mismatch, daemon unreachable
- `tests/test_robot_app.py` — entry point registered, routes on the SDK's server, UI/API/WebSocket through the SDK's `LocalNetworkGuardMiddleware`, `run()` resets, attaches the robot, starts NFC only when a reader is present, and stops

## Validation results

| Check | Result |
|---|---|
| `ruff check .` | pass |
| `ruff format --check .` | pass (36 files) |
| `mypy` (strict) | pass (20 source files) |
| `pytest` | 224 passed, 1 skipped, coverage 99.32% (gate 90%) |
| Fresh venv with `pip install -e ".[dev]"` only (the CI job, no robot extra) | all four commands pass; 217 passed, 3 skipped |
| `HATS_SIM_PORT=8011 pytest -m sim` against `reachy-mini-daemon --mockup-sim` | 1 passed |
| `PYTHONUTF8=1 reachy-mini-app-assistant check .` | "passed all checks" |
| Robot app on the mock daemon (port 8000), speech off | three hats over HTTP reach the finale; WebSocket frames match the POST responses; NFC-unavailable warning logged and the app carries on; a cross-origin POST is rejected with 403 |
| Browser (Chrome via agent-browser) on the robot app | page opens on the `robot` session with no `?session=`; reset, three queued hat clicks, finale, question and removal all play; no page errors |
| Rehearsal mode | typed `crown`, `pirate`, `chef` printed in the terminal and arrived as three WebSocket results on `robot` |
| Restart persistence | two hats, server killed and restarted on the same file: fatigue 2 intact |
| `HATS_PORT=abc too-many-hats-web` | one-line message, exit code 2 |

CI itself has not run: nothing is pushed.

## Not verified (needs hardware or a person)

- The MuJoCo 3D simulator (`--sim`) was not installed or run. Whether positive pitch tilts the head down is therefore unconfirmed; the README says how to check and where to negate it.
- Sound from the robot. The live run used `HATS_SPEECH=off` and a `--no-media` daemon. Synthesis to a WAV is tested; `media.play_sound` on a real speaker is not.
- The real NFC reader and tag writing. The adapter and the tag tool are tested against the daemon's captured and constructed JSON only. README "Real robot checklist" is the check.
- README install steps were not replayed in a separate clone; a fresh venv install from this working tree was.

## Deviations from the plan

- **`SESSION_ID_PATTERN` lives in `config.py`** and is re-exported from `hub.py`. `Settings` validates the robot session id, and `hub` importing `config` (not the reverse) avoids an import cycle.
- **`Runtime` is a class with `open()`/`close()`**; `build_runtime()` returns an opened one. `create_app` builds the runtime unopened so the router can be included at construction, and opens and closes it in the lifespan as the plan requires. Building it only inside the lifespan would have meant adding routes after startup.
- **`open_checkpointer` returns a small `Checkpointer` (saver + connection)** rather than a bare saver, the option the plan's gotcha offered, so the connection can be closed.
- **Robot settings and `make_player`'s per-action error handling were written in tasks 3 and 5** rather than added later in tasks 14 and 15. Same end state, fewer rewrites.
- **`parse_keyword` has three explicit branches for `status`/`reset`/`quit`** instead of one set-membership branch, so strict mypy accepts the `Literal` kind. Behaviour and its 13 parametrised tests are unchanged.
- **The WebSocket handler accepts before closing a bad session id with 1008**, so a browser receives the code rather than a failed handshake.
- **`ReachyOutput.move` re-raises errors other than `MoveBusyError`**; `make_player` logs them and carries on with the next action.
- **`NfcInput`'s default sleep is `stop_event.wait`**, so stopping the app does not wait out a poll interval.
- **`too-many-hats-tags write` retries the read-back** up to 8 times, 0.4 s apart, before reporting a mismatch, in case the daemon's tag snapshot lags the write. `status` and `read` exit 1 when the reader is not ready or the tag is not a known hat.
- **The daemon's captured JSON was copied to `tests/fixtures/daemon_responses.json`**, because the spikes folder is marked for deletion and a test should not depend on it.
- **The browser shows the hat as soon as its result starts playing** and restores a resting posture from the status on load; the status panel still updates when the actions finish, as planned.
- **`uvicorn.run(..., access_log=False)` when `HATS_INPUT=keyboard`** was applied up front (the plan made it conditional on the prompt being unusable).
- **Added `tests/test_cli.py`** (the plan asked for one covering test; it is its own file) and a `[tool.coverage.run] omit` for `too_many_hats/main.py` as planned.
- **`.claude/plans/spikes/` was left in place.** Its README says to delete it once the plan is built; that is left to the user.

## Issues encountered

- SVG elements have no `hidden` property, so the hats were first drawn all at once; visibility is now a CSS class.
- Installing the `robot` extra while `too-many-hats-web.exe` was running failed on a locked file and left two `~`-prefixed leftovers in `.venv`; both were removed and `pip check` is clean.
- Starlette's `TestClient` opens WebSockets as `ws://testserver`, which the SDK's network guard rejects as an untrusted host; the robot-app test uses a full `ws://127.0.0.1:8765` URL. Real browsers on `localhost` or an IP are the guard's intended case and pass.
- In this FastAPI version included routers are nested, so the robot-app test reads paths from the OpenAPI schema instead of `app.routes`.
- A multi-step `agent-browser` command chain stalled; single commands with timeouts worked.
