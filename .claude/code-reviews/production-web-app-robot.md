# Code review: production web app and robot support

Branch `feature/production-web-app-robot`, uncommitted changes against `HEAD` (7449c81), reviewed 2026-12-20.

**Stats:**

- Files Modified: 6 (`.gitignore`, `README.md`, and four of the five moved files)
- Files Added: 40
- Files Deleted: 2 (`main.py`, `requirements.txt`)
- New lines: 4221 (3816 in new files, 405 in tracked files)
- Deleted lines: 183

**Validation:** `ruff check`, `ruff format --check`, `mypy` and `pytest` all pass (224 passed, 1 skipped, coverage 99.32%).

**Verdict:** no critical or high issues. Four medium issues, each confirmed by running it, and four low ones.
The `AGENTS.md` rules hold: the graph does no I/O, every event goes through `SessionHub.dispatch`, only
`main.py` imports `reachy_mini`, the finale is a constant, and the UI uses `textContent` only.

## Medium

```
severity: medium
file: too_many_hats/main.py
line: 39
issue: HATS_MODEL is silently ignored by the robot app
detail: `TooManyHats.__init__` calls `build_runtime(self.settings)` without a model, and `main.py` never
  calls `build_model`. `too-many-hats-web` and `too-many-hats` both honour HATS_MODEL; the robot app reads
  it into Settings and then always uses the templates, with no warning. The README settings table marks
  HATS_HOST and HATS_PORT as ignored by the robot app but not HATS_MODEL.
suggestion: pass `model=build_model(self.settings)` to `build_runtime` and catch `RuntimeError` in `main()`
  alongside `ValueError`. If templates-only on the robot is intended, say so in the README table and log a
  warning when HATS_MODEL is set.
```

```
severity: medium
file: too_many_hats/hub.py
line: 117
issue: Reset leaves the real robot in its last posture while the browser returns to upright
detail: A reset produces no actions, so the attached output is never called. After the finale the robot
  stays in `lower_head` until the next hat; the browser's drawn robot goes upright because `app.js:127`
  special-cases `reset`. Confirmed with a RecordingOutput: reset plays nothing and the last posture is
  `lower_head`. This is the one place where listeners and the attached output disagree. It also applies
  at startup: `main.py:48` resets before the output is attached, so a robot left drooped stays drooped.
suggestion: have the hub's reset result carry `[("move", "upright")]` so the browser and the robot play
  the same list, drop the special case in `app.js`, and in `main.py` attach the output before the reset.
```

```
severity: medium
file: too_many_hats/robot/nfc_input.py
line: 101
issue: An exception from dispatch ends the NFC thread for the rest of the run
detail: `fetch_tag` is inside the try block but `dispatch(event)` is not. Anything raised by the hub
  (a SQLite error when HATS_DB names a file, a graph error) propagates out of `run`, the daemon thread
  exits, and real hats stop working with only a thread traceback as a hint. Confirmed: a dispatch that
  raises makes `NfcInput.run` exit with that exception. The tracker has already recorded the hat as
  current, so even a retry would not re-send it.
suggestion: wrap the dispatch in `try/except Exception: log.exception(...)` and reset
  `self.tracker.current` to its previous value on failure so the next poll tries again.
```

```
severity: medium
file: too_many_hats/web/app.py
line: 176
issue: A closed WebSocket stays registered until the next event on its session
detail: The handler only sends and never receives, so a client disconnect is noticed only when a send
  fails. Confirmed against a live uvicorn server: after five clients connected and closed,
  `connection_count` was still 5; it dropped to 0 only after an event was dispatched. Every page reload
  or reconnect on an idle session leaves a task and a queue behind. The existing test passes because the
  TestClient cancels the handler on exit.
suggestion: wait on both the queue and `websocket.receive()` (for example `asyncio.wait` with
  FIRST_COMPLETED) and leave the loop when the receive reports a disconnect. Add a test that closes the
  client side without sending an event.
```

## Low

```
severity: low
file: too_many_hats/robot/nfc_input.py
line: 58
issue: A browser reset or hat change is not seen by the tag tracker
detail: `TagTracker.current` only changes on tag readings. If Reset (or Remove, or another hat) is pressed
  in the browser while a hat is on the reader, the tracker still holds that hat, so the same hat produces
  no event until it has been lifted for HATS_NFC_ABSENT_POLLS polls. Confirmed: the reading after a reset
  returns no event. README checklist step 9 ("Press Reset, repeat the story in a different order") fails
  if the new order starts with the hat that is still on the robot.
suggestion: simplest is a line in the README: take the hat off before pressing Reset. Otherwise let the
  robot app subscribe to the hub and clear `tracker.current` when the robot session is reset.
```

```
severity: low
file: too_many_hats/robot/tags.py
line: 60
issue: Daemon error answers are reported as "No tag on the reader" or an empty status
detail: `_read` and `_status` only special-case 503 (and `_status` checks nothing). A daemon older than
  1.16 answers 404 for the NFC routes, which is exactly the case the README warns about; `read` then
  prints "No tag on the reader." and `status` prints `connected: None`.
suggestion: call `response.raise_for_status()` for anything other than 200/503, or print the HTTP status
  with a hint to update Reachy Mini Control.
```

```
severity: low
file: too_many_hats/config.py
line: 124
issue: A missing provider package escapes the startup error handling (not run: langchain is not installed here)
detail: Only the import of `langchain.chat_models` is guarded. `init_chat_model` itself raises ImportError
  when the provider package is missing (for example HATS_MODEL=openai:... with only the `llm` extra), and
  `cli.main` / `web.app.main` catch only ValueError and RuntimeError, so the user gets a traceback instead
  of the promised one-line message.
suggestion: put the `init_chat_model` call inside the same try block and convert ImportError to RuntimeError.
```

```
severity: low
file: too_many_hats/robot/speech.py
line: 39
issue: A failed synthesis is cached as a broken clip (by reading; not run)
detail: The cache check is `path.exists()`. If the engine fails or is interrupted after creating the file,
  every later call for that line skips synthesis and fails in `wav_seconds`, so the line is never spoken
  again in that run. The finale is the line most often repeated.
suggestion: synthesize to a temporary name and rename on success, or delete the file when `wav_seconds`
  raises.
```

## Checked and found sound

- **Security.** No secrets in the tree; `.env` and the SQLite files are ignored. The standalone server binds
  to 127.0.0.1 and a cross-origin `text/plain` POST is rejected with 422, so a web page cannot drive a
  session. A cross-origin WebSocket is accepted in standalone mode and can read session status (hat names
  and fatigue only); the robot app is covered by the SDK's `LocalNetworkGuardMiddleware`. Session ids and
  event bodies are validated; the UI writes with `textContent`.
- **Concurrency.** Per-session locks serialise events and playback; `SqliteSaver` guards its shared
  connection; listeners are called outside the registry lock.
- **SDK use.** `goto_target`, `create_head_pose(pitch, roll, degrees)`, `media.play_sound` and the
  `MoveBusyError` name match reachy-mini 1.16.0; the base class mounts `/static` and `/` before the API
  router is added, with no path clashes.

## Resolution (2026-12-20)

All eight findings were fixed, each with a test that failed before the fix:

| Finding | Fix | Test |
|---|---|---|
| HATS_MODEL ignored by the robot app | `main.py` passes `build_model(settings)` to the runtime; `main()` exits 2 on `RuntimeError` | `test_robot_app.py`: `test_the_robot_app_uses_the_configured_model`, `test_main_exits_2_when_the_model_cannot_be_built` |
| Reset leaves the robot drooped | the hub's reset result carries `("move", "upright")`; the robot app attaches its output before the first reset; `app.js` no longer special-cases the posture | `test_hub.py::test_reset_stands_the_robot_back_up`, `test_robot_app.py::test_run_resets_attaches_the_robot_and_stops` |
| Dispatch error ends the NFC thread | `NfcInput.run` logs once, restores the tracker and retries on the next poll | `test_nfc_input.py`: `test_a_failed_dispatch_is_retried_and_does_not_stop_the_reader`, `test_a_failed_removal_is_retried` |
| Closed WebSockets stay registered | the handler also reads the socket and leaves when the client closes | `test_web.py::test_a_closed_websocket_is_forgotten_without_waiting_for_an_event` (real uvicorn server) |
| Tracker misses a browser reset | `TagTracker.forget()`, called by a hub listener on a reset of the robot session | `test_nfc_input.py::test_a_forgotten_hat_is_placed_again`, `test_robot_app.py::test_run_reads_hats_from_the_nfc_reader_when_it_is_there` |
| Tag tool misreports old daemons | `status` and `read` print the HTTP status and the 1.16 requirement | `test_tags.py::test_a_daemon_without_the_nfc_routes_is_named` |
| Missing provider package | `build_model` turns the `ImportError` into the one-line `RuntimeError` | `test_config.py::test_model_without_its_provider_package_explains_the_fix` |
| Broken speech clip cached | clips are written to a draft file and kept only if they read back as audio | `test_robot_output.py::test_a_broken_clip_is_not_cached` |

Not checked by an automated test: the `app.js` change, and the real robot's move to upright on reset and at start.
