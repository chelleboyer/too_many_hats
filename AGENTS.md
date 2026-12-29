# Too Many Hats: guide for AI agents

A demo in which a Reachy Mini wears hats. It has several demo modes: in the `story` mode each hat adds a
job and fatigue builds to a finale; in a `persona` mode each hat is a character. One
codebase runs three ways: in a browser with a drawn robot, against the SDK's simulator, and on the real
robot with NFC-tagged hats. Read `README.md` for the layout and how to run each mode.

## Rules that keep the app working

- **The graph never does I/O.** `too_many_hats/graph.py` only updates session state and returns `actions`,
  an ordered list of `("say" | "move" | "pause", value)`. Printing, sleeping, HTTP and hardware belong in
  adapters.
- **Every event goes through `SessionHub.dispatch`.** Browser clicks, typed keywords and NFC reads all take
  that one path, so listeners (browsers) and the attached output (the robot) always agree. Do not call
  the graph or a `Controller` from a route or an adapter.
- **Adapters are the only place terminal or hardware code lives**: `adapters.py` for the rehearsal devices,
  `robot/` for the Reachy ones. A new device is a new adapter, not a change to the graph, controller, hub
  or UI.
- **The finale, greetings and intros are never model-written.** `FINALE` is a constant; a persona hat's
  `greeting` and a story hat's `intro` come from `hats.json` word for word. A model only writes answers,
  and intros for hats that have none, and any model failure falls back to the template line.
- **`hats.json` is the only place modes and hats are defined.** The UI and the NFC reader both take names
  from it. A hat name belongs to one mode only.
- **The mode lives in session state.** Choosing a mode is an event (`mode_selected`) like any other, so
  browsers and the robot always agree on it. A mode's `rules` (`story` or `persona`) pick the path through
  the graph; a new kind of demo is a new `rules` value, not a second graph.
- **Every posture the graph emits must be in `adapters.POSTURES`**, including every `gesture` in
  `hats.json`, and `robot/poses.py` must have keyframes for each. Tests enforce both. A gesture
  (`adapters.GESTURES`) ends upright, stays inside the limits the pose test checks, and has a matching
  animation in `static/style.css` and a duration in `GESTURE_MS` in `static/app.js`.
- **Only `too_many_hats/main.py` and `too_many_hats/talk/app.py` import `reachy_mini`**, and only
  `talk/app.py` imports `reachy_mini_conversation_app`. Both are left out of coverage and CI. Everything in `robot/` takes the
  robot as an argument and imports `httpx` and `pyttsx3` inside functions, so the web app, the tests and CI
  work without the `robot` extra. `voice.py` imports `httpx` inside functions for the same reason.
- **The camera is an input adapter** (`robot/camera_input.py`): it is given its frame source and its
  classifier, emits the same `hat_placed` event as every other input, and never emits `hat_removed`. A
  camera gap or a model error changes nothing and never stops the loop.
- **Hat Talk (`talk/app.py`) wraps the conversation app; it does not reimplement it.** The hat watcher
  (`personas.watch_hats`) only reads the camera and speaks the conversation app's JSON-RPC, the same way
  from inside Hat Talk and from `too-many-hats-spotter`. It must never move the robot. `talk/` has no
  `static` folder on purpose: the SDK would serve it instead of the conversation app's page.
- **The `talk` extra pins `openai` to the version the conversation app needs.** Do not raise it without
  raising the conversation app, and check hat recognition still works after any change.
- **A voice is a `Speaker`** (`voice.py`): `synthesize(text, voice)` returns a WAV file, by absolute path,
  and its length. How a hat sounds (`openai_voice`, `delivery`, `voice`) is set in `hats.json`, not in
  code. A cloud voice is always wrapped in `FallbackSpeaker` on the robot, so a failed or slow service never
  silences or stalls a demo. Tests use `httpx.MockTransport`; no test calls a real service.
- **No route synthesizes arbitrary text.** The page may only fetch clips for lines the server itself
  produced (`Runtime.speech`), so an unauthenticated server cannot be used to spend voice credits.
- **Judging happens in two places only: the terminal app's `eval` and `too-many-hats-eval`.** The
  controller keeps the session's log but never judges it itself: `cli.py` passes in the judge
  (`evaluate.py`, standard library only). The hub, the web app and the robot apps never evaluate. Nothing
  is sent until someone asks, and never without a key. No test calls a real judge.
- **The eval suite (`evals/`) reads session logs and nothing else.** It replays scenarios through a
  `Controller` with no output attached, so it needs no robot, browser or sound. What code can decide goes
  in `evals/checks.py`, not to a judge. A scenario's `expect` holds only labels that are certain; a fault
  sets a label to `None` when it makes the answer arguable. Every question must be labelled both ways
  somewhere in the labelled set; a test enforces it.
- **API keys live in `.env` or the environment, never in the repo or in logs.** Key fields on `Settings`
  use `repr=False`.
- **Keep the platform structure**: the `reachy_mini_apps` entry point, `class TooManyHats(ReachyMiniApp)` in
  `too_many_hats/main.py`, the UI in `too_many_hats/static/` (the SDK serves that folder), the README front
  matter tags, and root `index.html` / `style.css`. Check with `reachy-mini-app-assistant check .`
  (set `PYTHONUTF8=1` first on Windows).
- **The browser UI has no build step and no external assets**, and writes dynamic text with `textContent`
  only. Tests check both.
- **Never start a second Reachy Mini daemon**, and never move the real robot from an automated check.

## Before handing work back

```bash
.venv/Scripts/python -m ruff check .
.venv/Scripts/python -m ruff format --check .
.venv/Scripts/python -m mypy
.venv/Scripts/python -m pytest -q
```

The suite needs 90% coverage to pass. `tests/test_robot_app.py` is skipped without the `robot` extra, and
`tests/test_sim.py` is skipped unless a simulator daemon is running (see the README).

## Reference

The Reachy Mini SDK is not vendored. Its guides ship with its source:
https://github.com/pollen-robotics/reachy_mini (`AGENTS.md`, `skills/`, `docs/source/`).
