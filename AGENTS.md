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
- **The finale and the greetings are never model-written.** `FINALE` is a constant and a persona hat's
  greeting comes from `hats.json`; a model only writes story intros and answers, and any model failure
  falls back to the template line.
- **`hats.json` is the only place modes and hats are defined.** The UI and the NFC reader both take names
  from it. A hat name belongs to one mode only.
- **The mode lives in session state.** Choosing a mode is an event (`mode_selected`) like any other, so
  browsers and the robot always agree on it. A mode's `rules` (`story` or `persona`) pick the path through
  the graph; a new kind of demo is a new `rules` value, not a second graph.
- **Every posture the graph emits must be in `adapters.POSTURES`**, including every `gesture` in
  `hats.json`, and `robot/poses.py` must have keyframes for each. Tests enforce both.
- **`too_many_hats/main.py` is the only module that imports `reachy_mini`.** Everything in `robot/` takes the
  robot as an argument and imports `httpx` and `pyttsx3` inside functions, so the web app, the tests and CI
  work without the `robot` extra.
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
