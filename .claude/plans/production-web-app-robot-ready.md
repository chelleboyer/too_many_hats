# Feature: Production-grade Too Many Hats: browser, simulated robot, real robot with NFC hats

> Scope was extended on 2026-12-20 (see AMENDMENTS). The app must run three ways from one codebase: browser only, against a simulated Reachy Mini, and on a real Reachy Mini with the NFC kit and real tagged hats. Where the original text below says the robot adapters are "later" or "not included", the section **ROBOT EXTENSION** near the end overrides it. Tasks 1-13 build the web app; tasks 14-20 add the robot.

## START HERE (state of the disk when this plan was handed off, 2026-12-20)

- **Nothing is implemented.** The app code is still the original nine tracked files from commit `68ea03b`. This plan and its spikes are committed on the branch `feature/production-web-app-robot` (not pushed); build on that branch. File and line references under CONTEXT REFERENCES are to those files at the repo root, before task 1 moves them.
- **`.venv` exists** (gitignored, Python 3.11.9) with `langgraph`, `langgraph-checkpoint-sqlite`, `fastapi`, `uvicorn[standard]`, `httpx`, `pytest` and `pyttsx3` installed. `ruff`, `mypy`, `pytest-cov` and `reachy-mini` are not installed yet; tasks 1 and 14 install them through the extras.
- **Verified spikes are saved** in `.claude/plans/spikes/` (see its `README.md`): the WebSocket bridge and SQLite saver check, the mock-simulator pose run, the threaded speech test, and the daemon's NFC responses as JSON. They are reference material; do not import them from the app or ship them.
- **The Reachy Mini SDK is not vendored.** Its source is readable at `C:\code\karen_whisperer\.venv\Lib\site-packages\reachy_mini` (version 1.16.0); every `reachy_mini/...:line` reference in this plan points there. `C:\code\karen_whisperer` is the user's working Reachy Mini app and the house-style reference. Read from it, never edit it.
- **Branch.** Stay on `feature/production-web-app-robot`; do not work on `main`. Commit only when the user asks.
- **Order.** Tasks 1-13 (web app) must be green before tasks 14-20 (robot). Stopping after task 13 leaves a complete, shippable browser app.
- **Hardware.** The robot is a Reachy Mini Lite on USB. The NFC kit is not fitted yet, so Level 4b is for the user to run later; do not attempt to start the real daemon or move the real robot.

The following plan should be complete, but it's important that you validate documentation and codebase patterns and task sanity before you start implementing.

Pay special attention to naming of existing utils, types and models. Import from the right files.

## Feature Description

Turn the Too Many Hats terminal simulation into an installable, tested, persistent web application. A browser page shows a virtual Reachy Mini: click a hat, the robot changes posture, speaks its persona line, accumulates responsibilities and fatigue, and delivers the finale. The same server is built so that the real robot (NFC hat reader in, Reachy speech and motion out) plugs in later as two adapters, with no change to the graph, the controller, the hub, the API or the UI.

## User Story

As the person building the Too Many Hats demo, who has a Reachy Mini Lite but not yet the NFC kit
I want a production-grade app I can test in a browser, then against a simulated robot, then run on the real robot with the NFC kit and real hats
So that each stage proves the next, and putting a real hat on the real robot is the same program with different devices attached.

## Problem Statement

- The app is a flat set of scripts with unpinned dependencies, no packaging, no lint, no type checks, no CI, and tests that cannot currently run (no venv, `langchain_core` missing).
- The only front end is a terminal prompt; nothing visual stands in for the robot.
- Session memory is an `InMemorySaver` and is lost on restart.
- An LLM failure raises out of the graph and kills the turn.
- The hardware seam is informal: a `play()` function and `Controller.dispatch`. Nothing proves that an event arriving from hardware (not from the browser) flows through to an output device and to observers.

## Solution Statement

1. Repackage as `too_many_hats/` with `pyproject.toml`, pinned bounds, ruff, mypy, pytest-cov and GitHub Actions CI.
2. Keep `graph.py` and `Controller` as the core; add a `checkpointer` parameter (SQLite in the web app) and a template fallback around every LLM call.
3. Add formal adapter interfaces (`InputAdapter`, `OutputAdapter`) with terminal, keyboard, scripted and recording implementations. The scripted input and recording output are the fake robot.
4. Add a `SessionHub`: the single place every event passes through, whatever its source. It serialises events per session, runs the controller, broadcasts the result to listeners (browsers) and plays it on any output adapter attached to that session (the robot).
5. Add a FastAPI app: REST to send events, a WebSocket per session to receive results, and a static no-build browser UI with an SVG robot.
6. Add a "rehearsal" mode: `HATS_INPUT=keyboard HATS_OUTPUT=terminal` attaches adapters to a fixed robot session inside the web server. Typing in the terminal drives the browser at `/?session=robot`. This is the robot topology with fake devices, and it is the proof of robot-readiness.
7. Add the robot (ROBOT EXTENSION): a Reachy output adapter (motion through the SDK, speech through offline text-to-speech played on the robot's speaker), an NFC input adapter that polls the daemon's tag route, a tag-writing command for preparing real hats, and a Reachy Mini dashboard app that hosts the same web UI. The same robot app runs against the SDK's simulator daemon and the real robot.

## Out of Scope / Non-Goals

- Not included: verifying on physical hardware inside this plan's automated checks. The real-robot and real-NFC steps are a manual checklist for the user (Level 4b), because the NFC kit is not here yet.
- Not included: voice input, the conversation app, camera use, dances, or publishing to a Hugging Face Space.
- Not included: cloud text-to-speech. Speech is offline `pyttsx3` behind a `Speaker` interface so a better voice can be swapped in later.
- Not included: authentication, multi-user accounts, CORS, TLS, Docker, cloud hosting. The server binds to `127.0.0.1` by default.
- Not included: a JavaScript build step, framework, or browser test framework (Playwright etc.).
- Not included: Postgres or any multi-process deployment. One process, one SQLite file.
- Not changing: graph routing, fatigue rules, template wording, the hardcoded finale, `parse_keyword` behaviour, the `InputEvent` shape, the `actions` shape.
- Not changing: hat removal stays silent (no action emitted). See Open Questions.

## Feature Metadata

**Feature Type**: New Capability plus Refactor (packaging)
**Estimated Complexity**: High
**Primary Systems Affected**: project layout, `graph.py`, `main.py` (split into `controller.py` and `cli.py`), new `hub.py`, `adapters.py`, `config.py`, `hats.py`, `web/`
**Dependencies**: `langgraph`, `langgraph-checkpoint-sqlite`, `fastapi`, `uvicorn[standard]`; dev: `pytest`, `pytest-cov`, `httpx`, `ruff`, `mypy`; optional extra `llm`: `langchain`, `langchain-anthropic`; optional extra `robot`: `reachy-mini>=1.16,<1.17`, `pyttsx3>=2.99,<3`, `httpx>=0.29,<1`; optional extra `sim`: `reachy-mini[mujoco]>=1.16,<1.17`

## Related Work

**Implements**: free-form request "production grade app that I can test without the robot first", amended "we have to make it work with the robot too, when I get the kit"   ·   **Epic**: none

**Back-references**:

- (none; first plan in this repo)

**Forward-references**:

- (none yet; the robot work is in this plan as ROBOT EXTENSION)

---

## CONTEXT REFERENCES

### Relevant Codebase Files IMPORTANT: YOU MUST READ THESE FILES BEFORE IMPLEMENTING!

- `graph.py` (whole file, 152 lines) - Why: the core. Note `build_graph` closure (58-143), `InMemorySaver` at 143, LLM calls at 95 and 119, postures at 90 and 112, `step()` at 146-151 which resets `actions` to `[]` every turn.
- `main.py` (17-59) - Why: `play()` output adapter and `Controller`; both are moved and extended, not rewritten.
- `main.py` (62-69) - Why: lazy `init_chat_model` import pattern to keep.
- `keyword_simulator.py` (whole file) - Why: `InputEvent`, `parse_keyword`, `run_simulator`; moved unchanged.
- `test_simulator.py` (13-28) - Why: the `Session` class with a recording `play=self.played.extend`. The hub uses exactly this collection pattern.
- `test_simulator.py` (118-124) - Why: `test_nfc_style_events_match_typed_keywords` is the existing robot-parity test; the new hub tests extend the idea.
- `test_graph.py` (15-23, 147-163) - Why: `TEST_HATS`, `RESERVED`, and the `hats.json` validity rules that move into runtime validation.
- `README.md` - Why: must be rewritten to match; the "Hardware phase" section defines the two adapters the user expects.
- `C:\code\karen_whisperer\pyproject.toml` (whole file) - Why: the user's house packaging, ruff and mypy configuration to copy.
- `C:\code\karen_whisperer\AGENTS.md` - Why: model for this repo's `AGENTS.md` (task 13) and the pre-hand-back command list.

### New Files to Create

- `pyproject.toml` - packaging, dependencies, entry points, ruff, mypy, pytest config
- `too_many_hats/__init__.py`, `__main__.py`
- `too_many_hats/hats.py` - `load_hats()`, validation, `RESERVED`
- `too_many_hats/config.py` - `Settings`, `build_model()`, `configure_logging()`
- `too_many_hats/adapters.py` - protocols, `POSTURES`, `make_player`, terminal/recording outputs, keyboard/scripted inputs, `INPUTS`/`OUTPUTS` registries
- `too_many_hats/controller.py` - `Controller` (from `main.py`)
- `too_many_hats/hub.py` - `SessionHub`, `Result`, `open_checkpointer()`
- `too_many_hats/cli.py` - terminal entry point (rest of `main.py`)
- `too_many_hats/web/__init__.py`, `web/app.py`, `web/schemas.py`
- `too_many_hats/static/index.html`, `app.js`, `style.css`
- `tests/wardrobe.py` - `TEST_HATS`
- `tests/test_hats.py`, `test_config.py`, `test_adapters.py`, `test_hub.py`, `test_web.py`
- `.github/workflows/ci.yml`
- `AGENTS.md` - rules for AI agents working in this repo
- Robot (tasks 14-20): `too_many_hats/main.py`, `too_many_hats/robot/{__init__,poses,speech,reachy_output,nfc_input,tags}.py`, `tests/test_robot_output.py`, `test_nfc_input.py`, `test_tags.py`, `test_robot_app.py`, `test_sim.py`, root `index.html` and `style.css`

Moved with `git mv` (history preserved): `graph.py`, `keyword_simulator.py`, `hats.json` into `too_many_hats/`; `test_graph.py`, `test_simulator.py` into `tests/`. `main.py` and `requirements.txt` are deleted after their content is rehomed.

### Relevant Documentation YOU SHOULD READ THESE BEFORE IMPLEMENTING!

Versions were resolved by a real install during planning (see task 1), and the two risky APIs were exercised in a throwaway spike: `SqliteSaver(sqlite3.connect(..., check_same_thread=False))`, `delete_thread` on both savers, and the thread-to-WebSocket bridge under `TestClient` (see task 8).

- [LangGraph persistence](https://langchain-ai.github.io/langgraph/concepts/persistence/)
  - Section: checkpointer libraries, threads
  - Why: `SqliteSaver` construction and `delete_thread`
- [langgraph-checkpoint-sqlite on PyPI](https://pypi.org/project/langgraph-checkpoint-sqlite/)
  - Why: `SqliteSaver(sqlite3.connect(path, check_same_thread=False))` usage
- [FastAPI WebSockets](https://fastapi.tiangolo.com/advanced/websockets/) and [Testing WebSockets](https://fastapi.tiangolo.com/advanced/testing-websockets/)
  - Why: the push channel and how to test it with `TestClient`
- [FastAPI lifespan events](https://fastapi.tiangolo.com/advanced/events/)
  - Why: open and close the SQLite connection, start adapter threads
- [FastAPI static files](https://fastapi.tiangolo.com/tutorial/static-files/)
  - Why: serving the UI folder at `/static`
- [LangChain `init_chat_model`](https://python.langchain.com/docs/how_to/chat_models_universal_init/)
  - Why: passing `timeout` and `max_retries`

### Patterns to Follow

**Naming:** snake_case modules and functions, PascalCase classes, UPPER_CASE module constants (`HATS`, `FINALE`, `INTRO_PROMPT`). Private helpers prefixed `_` (`_phrase`, graph.py:53).

**Docstrings:** every module opens with a one-paragraph docstring saying what it is and what it is not. The ruff config copied in task 1 turns docstring rules on, so every public module, class, method and function outside `tests/` gets a docstring; keep them to one useful line, in the existing voice. Inner functions (the graph nodes) are not checked and stay as they are.

**Graph nodes:** inner functions of `build_graph` returning partial state dicts; node name is `node.__name__` (graph.py:131-133). Do not add nodes in this plan.

**Recording output (mirror in the hub):**

```python
# test_simulator.py:16-18
self.played = []
self.controller = Controller(build_graph(hats=TEST_HATS), play=self.played.extend)
```

**Lazy optional import (keep):**

```python
# main.py:64-67
if os.getenv("HATS_MODEL"):
    from langchain.chat_models import init_chat_model
```

**Actions are pairs, not always tuples:** after a checkpoint round trip they can come back as lists (test_graph.py:58 already does `list(a)`). Always unpack `for kind, value in actions`; never compare to tuples without normalising.

**Error handling:** the codebase has none today because nothing fails. New rule: validate at the edges (config, `hats.json`, HTTP payloads) and fail fast at startup; inside a turn, an LLM or output-device failure is logged and degraded, never raised to the user.

**Logging (new, no precedent):** stdlib only. `log = logging.getLogger(__name__)` per module; configured once in entry points by `configure_logging()`. One INFO line per dispatched event: session, kind, action count, fatigue. Never log API keys; truncate question text to 80 chars.

**Tests:** behaviour-level, no network, `TEST_HATS` fixed wardrobe, `step(graph, "t", ...)` with literal thread ids, small helper functions (`said`, `memory`) instead of fixtures where possible.

---

## TARGET DESIGN (read before the tasks)

### Layout

```text
pyproject.toml
too_many_hats/
  __init__.py  __main__.py
  hats.json  hats.py  config.py
  graph.py  keyword_simulator.py
  adapters.py  controller.py  hub.py  cli.py
  web/__init__.py  web/app.py  web/schemas.py
  static/index.html  app.js  style.css        # must be <package>/static: the Reachy app base class serves this folder
  main.py                                     # robot: class TooManyHats(ReachyMiniApp) (tasks 14-20)
  robot/__init__.py  poses.py  speech.py  reachy_output.py  nfc_input.py  tags.py
tests/
  wardrobe.py  test_graph.py  test_simulator.py
  test_hats.py  test_config.py  test_adapters.py  test_hub.py  test_web.py
  test_robot_output.py  test_nfc_input.py  test_tags.py  test_robot_app.py  test_sim.py
index.html  style.css                         # repo root: Reachy app landing page required by the platform check
.github/workflows/ci.yml
```

### Data flow

```text
browser click ── POST /api/sessions/{sid}/events ─┐
keyboard / scripted / NFC InputAdapter ───────────┤
                                                  ▼
                                   SessionHub.dispatch(sid, InputEvent)
                                     per-session lock
                                     Controller(graph, play=collected.extend, thread=sid)
                                     Result(event_id, session_id, actions, message, status)
                                       ├─► listeners  ─► WebSocket /api/sessions/{sid}/ws ─► browser plays actions
                                       └─► attached OutputAdapter for sid (terminal, or Reachy in the robot app), blocking
```

### Settings (`config.py`, frozen dataclass, `Settings.from_env(environ=os.environ)`)

| Env var | Field | Default | Validation |
|---|---|---|---|
| `HATS_THRESHOLD` | `threshold: int` | `3` | integer >= 1 |
| `HATS_MODEL` | `model: str \| None` | `None` | empty string means None |
| `HATS_MODEL_TIMEOUT` | `model_timeout: float` | `10.0` | > 0 |
| `HATS_DB` | `db_path: str` | `hats.sqlite3` | `:memory:` means `InMemorySaver` |
| `HATS_HOST` | `host: str` | `127.0.0.1` | non-empty |
| `HATS_PORT` | `port: int` | `8765` | 1-65535 (not 8000: the Reachy Mini daemon owns it; not 7860: the conversation app's UI) |
| `HATS_LOG_LEVEL` | `log_level: str` | `INFO` | a `logging` level name |
| `HATS_INPUT` | `input: str` | `none` | key of `adapters.INPUTS` |
| `HATS_OUTPUT` | `output: str` | `none` | key of `adapters.OUTPUTS` |
| `HATS_ROBOT_SESSION` | `robot_session: str` | `robot` | matches `SESSION_ID_PATTERN` |

Invalid values raise `ValueError("HATS_PORT must be ...")` naming the variable. Entry points catch it, print the message, exit with code 2.

### Adapters (`adapters.py`)

```python
POSTURES = ("upright", "head_tilt", "droop", "lower_head")   # every ("move", x) the graph can emit
Dispatch = Callable[[InputEvent], str | None]

class OutputAdapter(Protocol):
    def say(self, text: str) -> None: ...
    def move(self, posture: str) -> None: ...
    def pause(self, seconds: float) -> None: ...

class InputAdapter(Protocol):
    def run(self, dispatch: Dispatch) -> None: ...   # blocks until the input source ends

def make_player(output: OutputAdapter) -> Callable[[list], None]: ...  # maps say/move/pause pairs to the adapter; unknown kind -> log warning, skip

class TerminalOutput:   # behaviour of today's play(): print text, print "[posture]", time.sleep
class RecordingOutput:  # fake robot: appends (kind, value) to .played, never sleeps
class KeyboardInput:    # __init__(hats); run() calls run_simulator(dispatch, hats)
class ScriptedInput:    # fake NFC: __init__(events); run() dispatches each event in order

INPUTS  = {"none": None, "keyboard": KeyboardInput}      # rehearsal devices only; the robot app wires
OUTPUTS = {"none": None, "terminal": TerminalOutput}     # NfcInput and ReachyOutput directly (they need the robot)
```

### Controller (`controller.py`)

Same class as `main.py:28-59` with two additions:

- `__init__(self, graph, play=..., thread: str | None = None)`; `self.thread = thread or str(uuid.uuid4())`. Default `play` is `make_player(TerminalOutput())`.
- `snapshot(self) -> dict` returning `active_hat`, `active_persona`, `responsibilities`, `hat_history`, `switch_count`, `fatigue_level`, `finale_delivered` with empty defaults (`""`, `[]`, `0`, `False`). `status()` formats its existing three lines from `snapshot()`; output string must stay byte-identical (test_simulator.py:103-104).

### Hub (`hub.py`)

```python
SESSION_ID_PATTERN = r"^[A-Za-z0-9_-]{1,64}$"

@dataclass(frozen=True)
class Result:
    event_id: str            # uuid4, lets the browser de-duplicate POST response vs WebSocket push
    session_id: str
    kind: str                # the InputEvent kind that produced it
    actions: list[tuple[str, str | int]]
    message: str | None
    status: dict             # Controller.snapshot() plus "threshold"

def open_checkpointer(db_path: str): ...   # ":memory:" -> InMemorySaver(); else SqliteSaver(sqlite3.connect(db_path, check_same_thread=False))

class SessionHub:
    def __init__(self, graph, threshold: int): ...
    def status(self, session_id: str) -> dict
    def subscribe(self, listener: Callable[[Result], None]) -> Callable[[], None]   # returns unsubscribe
    def attach_output(self, session_id: str, play: Callable[[list], None]) -> None
    def dispatch(self, session_id: str, event: InputEvent) -> Result
    def dispatcher(self, session_id: str) -> Dispatch                               # for InputAdapter.run; returns Result.message
```

`dispatch` rules:

1. Take the per-session `threading.Lock` (locks live in a dict guarded by one registry lock).
2. `reset`: call `graph.checkpointer.delete_thread(session_id)`; the session id does NOT change (the robot session and open WebSockets keep working). Message `"Session cleared."`, actions `[]`.
3. `status`: no graph call; message is `Controller.status()`.
4. Anything else: `collected = []`, `Controller(graph, play=collected.extend, thread=session_id).dispatch(event)`.
5. Build `Result`, normalising actions to tuples.
6. Call every listener; a listener exception is logged and swallowed.
7. If an output is attached for this session, call it with the actions while still holding the lock (so robot speech never overlaps); an exception is logged and swallowed, state is already committed.
8. Log one INFO line. Return the `Result`.

### HTTP API (`web/app.py`, `create_app(settings: Settings | None = None, *, model=None, hats=HATS) -> FastAPI`)

| Method and path | Body | Success | Errors |
|---|---|---|---|
| `GET /healthz` | - | `200 {"status": "ok"}` | - |
| `GET /api/hats` | - | `200 {"hats": {name: {persona, capabilities}}, "threshold": n, "postures": [...]}` | - |
| `GET /api/sessions/{sid}` | - | `200` status dict | `422` bad sid |
| `POST /api/sessions/{sid}/events` | `{"kind": "hat_placed"\|"hat_removed"\|"question"\|"reset", "value": ""}` | `200` Result as JSON, actions as `[{"kind","value"}]` | `422` bad sid, unknown hat, empty or >500-char question |
| `WS /api/sessions/{sid}/ws` | - | first frame `{"type": "status", "status": {...}}`, then one `{"type": "result", ...Result}` per dispatch on that session | close code `1008` on bad sid |
| `GET /` and assets | - | static UI | - |

- **Structure for reuse by the robot app.** Split `web/app.py` into three pieces so the Reachy dashboard app can host the same API on the FastAPI instance its base class already runs:
  - `build_runtime(settings, *, model=None, hats=HATS) -> Runtime`: opens the checkpointer, builds graph and hub, owns the WebSocket connection registry, has `close()`.
  - `make_router(runtime, *, default_session: str | None = None) -> APIRouter`: every `/healthz`, `/api/...` and WebSocket route.
  - `create_app(settings, ...)`: `FastAPI(lifespan=...)` that builds a runtime, includes the router, mounts `too_many_hats/static` at `/static` and serves `static/index.html` at `/`. This is exactly how `ReachyMiniApp` serves `<package>/static` (`reachy_mini/apps/app.py:76-89`), so `index.html` must reference `static/app.js` and `static/style.css` and works unchanged in both hosts.
- `GET /api/hats` also returns `"default_session"`: `null` in the plain web app, the robot session id in the robot app. The UI uses it when the URL has no `?session=`.
- Endpoints that call the hub are plain `def` (FastAPI runs them in its threadpool; the graph is synchronous).
- Sessions are created lazily: any well-formed id is a valid, empty session. The browser generates its own id.
- WebSocket bridge: on connect, the handler creates an `asyncio.Queue`, captures `asyncio.get_running_loop()`, and registers both under the session id. One hub listener, registered in `build_runtime`, does `loop.call_soon_threadsafe(queue.put_nowait, payload)` for every connection on `result.session_id`. The handler loops `await queue.get()` then `send_json`; on `WebSocketDisconnect` it unregisters.
- Lifespan: open checkpointer, build graph and hub; if `settings.output != "none"` attach `make_player(OUTPUTS[...]())` to `settings.robot_session`; if `settings.input != "none"` start `INPUTS[...](hats).run(hub.dispatcher(settings.robot_session))` in a daemon thread. On shutdown close the SQLite connection.
- Static files: `app.mount("/static", StaticFiles(directory=<package>/static))` plus a `GET /` route returning `FileResponse(index.html)`. Do not mount at `/`.

### Browser UI (`static/`, vanilla JS, no build)

- Session id: `?session=` query parameter if present, else `default_session` from `GET /api/hats` when it is not null, else `localStorage["hats.session"]`, else `crypto.randomUUID()` saved to localStorage.
- Layout: SVG robot (head group, two antennas, hat slot), speech bubble, hat buttons built from `GET /api/hats`, "Remove hat", question input with "Ask", "Reset", status panel (persona, responsibilities list, fatigue meter `n / threshold`), connection indicator, "Speak aloud" checkbox (off by default, uses `speechSynthesis` if available).
- Postures are CSS classes on the robot root: `posture-upright`, `posture-head_tilt`, `posture-droop`, `posture-lower_head`, animated with CSS transitions on the head group transform. The worn hat is drawn from `status.active_hat` (crown, pirate, chef get simple SVG shapes; any other hat name gets a generic hat with the name as a label, so adding a hat to `hats.json` needs no UI change).
- Playback: one async queue. `say` writes the bubble with `textContent` and waits ~`max(1200, 45 * length)` ms; `move` sets the posture class and waits 600 ms; `pause` waits `value` seconds. Status panel updates when a result's actions finish.
- De-duplication: keep a `Set` of played `event_id`s. Play a result from whichever arrives first, the POST response or the WebSocket frame.
- WebSocket reconnects with backoff (1 s doubling to 10 s); the indicator shows connected or reconnecting. A 422 shows its `detail` in a dismissible error line.
- All dynamic text (LLM output, persona names, capabilities, questions) is inserted with `textContent`, never `innerHTML`.

---

## IMPLEMENTATION PLAN

### Phase 1: Foundation (packaging, validation, config)

Make the project installable and the existing 2 test files green in a venv, then add runtime `hats.json` validation and settings.

### Phase 2: Core (graph hardening, adapters, controller, hub)

**Depends on:** Phase 1

Checkpointer injection, LLM fallback, formal adapters, `Controller` additions, `SessionHub`.

### Phase 3: Web (API, WebSocket, UI, entry points, rehearsal mode)

**Depends on:** Phase 2

### Phase 4: Quality gates and docs

**Depends on:** Phase 1 for tool config; final pass after Phase 3. CI workflow and README are **independent of** each other.

---

## STEP-BY-STEP TASKS

IMPORTANT: Execute every task in order, top to bottom. All commands assume Git Bash on Windows with the venv active (`source .venv/Scripts/activate`; on Linux/macOS `source .venv/bin/activate`).

### 1. CREATE `pyproject.toml`, venv, and move files into a package directory

- **IMPLEMENT**:
  - `.venv` already exists (Python 3.11.9, created during planning with the runtime dependencies installed). Activate it; recreate with `python -m venv .venv` only if it is missing.
  - Layout is flat (`too_many_hats/` package at the repo root, not `src/`), mirroring `C:\code\karen_whisperer`, the user's working Reachy Mini app, so the later dashboard-app step uses a layout already proven with `reachy-mini-app-assistant check`.
  - `git mv graph.py keyword_simulator.py hats.json too_many_hats/` and `git mv test_graph.py test_simulator.py tests/`. Create empty `too_many_hats/__init__.py` with a one-line docstring and `__version__ = "0.1.0"`.
  - `pyproject.toml`: build backend `setuptools>=61.0`, copying the packaging blocks of `C:\code\karen_whisperer\pyproject.toml:1-4,33-42` with the package name changed (`package-dir = { "" = "." }`, `packages.find include = ["too_many_hats*"]`, `package-data too_many_hats = ["**/*"]`, which ships `hats.json` and `static/`); `requires-python = ">=3.11"`; dependencies `langgraph`, `langgraph-checkpoint-sqlite`, `fastapi`, `uvicorn[standard]`; optional extras `llm = ["langchain", "langchain-anthropic"]` and `dev = ["pytest", "pytest-cov", "httpx", "ruff", "mypy"]`; scripts `too-many-hats = "too_many_hats.cli:main"` and `too-many-hats-web = "too_many_hats.web.app:main"`.
  - `[tool.pytest.ini_options] testpaths = ["tests"]`, `pythonpath = ["tests"]` (so `from wardrobe import TEST_HATS` works), `addopts = "--cov=too_many_hats --cov-report=term-missing --cov-fail-under=90"` (add the `addopts` line only in task 12, once the new code has tests).
  - Ruff and mypy config: copy `[tool.ruff]`, `[tool.ruff.lint]`, `[tool.ruff.lint.per-file-ignores]`, `[tool.ruff.lint.isort]`, `[tool.ruff.format]` and `[tool.mypy]` from `C:\code\karen_whisperer\pyproject.toml:47-75` (line length 119, docstring rules on, `strict = true`), changing `known-first-party` to `["too_many_hats"]`, mypy `files` to `["too_many_hats"]` and `python_version` to `"3.11"`. This is the user's house style. Consequence: every public module, class and function outside `tests/` needs a docstring.
  - `pip install -e ".[dev]"`, then pin with compatible-release bounds. Versions resolved during planning (2026-12-20): `langgraph==1.3.5` → `>=1.3,<2`; `langgraph-checkpoint-sqlite==3.2.0` → `>=3.2,<4`; `fastapi==0.168.3` → `>=0.168,<1`; `uvicorn==0.58.0` → `uvicorn[standard]>=0.58,<1`; dev `httpx==0.29.0` → `>=0.29,<1`, `pytest==9.2.0` → `>=9,<10`. `langchain-core` (1.9.5) arrives through `langgraph`; do not list it separately.
  - Create `tests/wardrobe.py` holding `TEST_HATS` (cut from `tests/test_graph.py:15-19`). Fix imports: `from too_many_hats.graph import ...`, `from too_many_hats.keyword_simulator import ...`, `from wardrobe import TEST_HATS`. Leave `main.py` at the root for now, with its imports changed to the package, and have `tests/test_simulator.py` import `Controller` from it via a temporary `pythonpath = ["tests", "."]`; it is rehomed in task 6.
  - Add to `.gitignore`: `*.sqlite3`, `*.sqlite3-*`, `.coverage`, `.mypy_cache/`, `.ruff_cache/`, `dist/`, `*.egg-info/`.
  - Delete `requirements.txt`.
- **GOTCHA**: `graph.py:16` loads `hats.json` relative to `__file__`; it keeps working only because the JSON moves with it.
- **GOTCHA**: this check passed during planning against the versions above; re-run it after pinning and STOP if it fails:
  `python -c "import sqlite3; from langgraph.checkpoint.memory import InMemorySaver; from langgraph.checkpoint.sqlite import SqliteSaver; s = SqliteSaver(sqlite3.connect(':memory:', check_same_thread=False)); assert hasattr(s, 'delete_thread') and hasattr(InMemorySaver(), 'delete_thread'); print('ok')"`
- **VALIDATE**: `python -m pytest -q` (all pre-existing tests pass) and the assumption check prints `ok`.
- **SATISFIES**: AC 1, AC 9

### 2. CREATE `too_many_hats/hats.py`; UPDATE `graph.py` to use it

- **IMPLEMENT**: `RESERVED = frozenset({"remove", "status", "reset", "quit", "ask"})`; `validate_hats(hats: dict) -> dict` enforcing exactly the rules of `tests/test_graph.py:147-154` (non-empty mapping; key is a single lowercase word equal to `key.strip().casefold()` with no whitespace; not reserved; `persona` a non-blank string; `capabilities` a non-empty list of non-blank strings) and raising `ValueError` naming the offending hat and rule; `load_hats(path: Path | None = None) -> dict` reading the packaged `hats.json` by default, wrapping `json.JSONDecodeError` in a `ValueError` that names the file. In `graph.py` replace line 16 with `HATS = load_hats()`.
- **PATTERN**: rule wording from `tests/test_graph.py:150-151` assert messages.
- **UPDATE**: `tests/test_graph.py` imports `RESERVED` from `too_many_hats.hats` (delete the local copy at line 20).
- **CREATE** `tests/test_hats.py`: valid wardrobe passes; one parametrised case per rule fails with a message naming the hat (`"Top Hat"`, `"remove"`, missing persona, empty capabilities, non-string capability, empty mapping); malformed JSON file via `tmp_path` raises `ValueError`.
- **VALIDATE**: `python -m pytest tests/test_hats.py tests/test_graph.py -q`
- **SATISFIES**: AC 8

### 3. CREATE `too_many_hats/config.py`

- **IMPLEMENT**: `Settings` frozen dataclass and `from_env` per the Settings table. `configure_logging(level)` calling `logging.basicConfig(level=..., format="%(asctime)s %(levelname)s %(name)s %(message)s")`. `build_model(settings)` returning `None` when `settings.model` is None, else lazily importing `init_chat_model` and returning `init_chat_model(settings.model, timeout=settings.model_timeout, max_retries=1)`; an `ImportError` becomes `RuntimeError('HATS_MODEL is set but langchain is not installed. Run: pip install "too-many-hats[llm]"')`.
- **PATTERN**: lazy import from `main.py:64-67`.
- **GOTCHA**: `from_env` takes the mapping as a parameter so tests never mutate `os.environ`. `input`/`output` validation against the registries happens in task 5 once `adapters.py` exists; until then validate only that they are non-empty.
- **CREATE** `tests/test_config.py`: defaults from `{}`; every override; each invalid value (`HATS_THRESHOLD=0`, `abc`, `HATS_PORT=70000`, `HATS_MODEL_TIMEOUT=0`, `HATS_ROBOT_SESSION="bad id!"`, unknown log level) raises `ValueError` containing the variable name; `HATS_MODEL=""` gives `None`; `build_model` returns `None` with no model.
- **VALIDATE**: `python -m pytest tests/test_config.py -q`
- **SATISFIES**: AC 8

### 4. UPDATE `too_many_hats/graph.py`: checkpointer injection, LLM fallback, logging

- **IMPLEMENT**:
  - Signature `build_graph(threshold: int = 3, model=None, hats: dict = HATS, checkpointer=None)`; compile with `checkpointer or InMemorySaver()`.
  - Add inside the closure:
    ```python
    def generate(prompt, values: dict, fallback: str) -> str:
        if model is None:
            return fallback
        try:
            text = (prompt | model | StrOutputParser()).invoke(values).strip()
        except Exception:
            log.warning("Model call failed; using template", exc_info=True)
            return fallback
        return text or fallback
    ```
  - `generate_response`: always build the template text first (current lines 97-104), then `text = generate(INTRO_PROMPT, {**state, "threshold": threshold}, template)`.
  - `answer_question`: the no-hat branch is unchanged and never calls the model; otherwise `generate(QUESTION_PROMPT, state, template)`.
- **IMPORTS**: `import logging`; `from langchain_core.output_parsers import StrOutputParser`; `log = logging.getLogger(__name__)`.
- **GOTCHA**: `StrOutputParser` replaces `.content` so providers that return content blocks still yield a string; `FakeListChatModel` keeps working, so `test_model_writes_the_intro_but_never_the_finale` must pass unchanged.
- **GOTCHA**: catching `Exception` here is deliberate (the user chose "fall back so the demo never stalls"); do not narrow it and do not catch `BaseException`.
- **ADD** to `tests/test_graph.py`: a failing model (`RunnableLambda` whose function raises `RuntimeError`) yields the exact template intro and answer and the finale still fires; a model returning `"   "` falls back; a warning is logged (`caplog`); every `("move", x)` emitted across all hat orders and the finale is in `adapters.POSTURES` (add this last assertion in task 5).
- **VALIDATE**: `python -m pytest tests/test_graph.py -q`
- **SATISFIES**: AC 5

### 5. CREATE `too_many_hats/adapters.py`

- **IMPLEMENT**: everything in the Adapters design block. `TerminalOutput` reproduces `main.py:17-25` exactly (`print(text)`, `print(f"[{posture}]")`, `time.sleep(seconds)`). Finish `Settings.from_env` validation of `input`/`output` against `INPUTS`/`OUTPUTS` keys (import the registries inside `from_env` to avoid an import cycle if one appears).
- **IMPORTS**: `InputEvent`, `run_simulator` from `too_many_hats.keyword_simulator`.
- **GOTCHA**: `make_player` must accept pairs as tuples or lists.
- **CREATE** `tests/test_adapters.py`: `make_player(RecordingOutput())` records say/move/pause in order and returns instantly for a `("pause", 3)`; list-shaped actions work; an unknown kind is skipped with a warning; `TerminalOutput` prints the same lines as today (`capsys`, with `time.sleep` monkeypatched); `ScriptedInput` dispatches its events in order; `KeyboardInput` driven by monkeypatched `input()` yielding `["crown", "nonsense", "quit"]` dispatches exactly one `hat_placed`; `RecordingOutput`, `TerminalOutput` satisfy `OutputAdapter` and both inputs satisfy `InputAdapter` (assign to annotated variables so mypy checks it).
- **VALIDATE**: `python -m pytest tests/test_adapters.py tests/test_config.py tests/test_graph.py -q`
- **SATISFIES**: AC 6

### 6. CREATE `controller.py` and `cli.py` from `main.py`; REMOVE `main.py`

- **IMPLEMENT**: `controller.py` per the Controller design block. `cli.py`: `main()` does `Settings.from_env()` (on `ValueError`/`RuntimeError` print to stderr and `sys.exit(2)`), `configure_logging`, `build_graph(threshold=..., model=build_model(settings))`, `KeyboardInput(HATS).run(Controller(graph).dispatch)`. `__main__.py` calls `cli.main()`. Delete root `main.py`; set pytest `pythonpath = ["tests"]`; `tests/test_simulator.py` imports `Controller` from `too_many_hats.controller`.
- **GOTCHA**: the CLI stays in-memory and single-session; it does not open the SQLite file.
- **GOTCHA**: `status()` output must stay byte-identical; `test_status_on_a_fresh_session` guards it.
- **ADD** to `tests/test_simulator.py`: `Controller(graph, thread="fixed").thread == "fixed"`; `snapshot()` on a fresh session returns the empty defaults; after `crown` it has `active_hat == "crown"` and `fatigue_level == 1`.
- **VALIDATE**: `python -m pytest -q && printf 'crown\nstatus\nquit\n' | python -m too_many_hats`
- **SATISFIES**: AC 1, AC 7

### 7. CREATE `too_many_hats/hub.py`

- **IMPLEMENT**: per the Hub design block and its eight dispatch rules.
- **PATTERN**: collector from `tests/test_simulator.py:16-18`.
- **GOTCHA**: `reset` must go through `delete_thread`, not through `Controller`'s uuid swap, so the session id is stable.
- **GOTCHA**: `open_checkpointer` for a file path should also run `PRAGMA journal_mode=WAL` on the connection before handing it to `SqliteSaver`; expose the connection (return a small object or keep `saver.conn`) so the lifespan can close it.
- **CREATE** `tests/test_hub.py` (graphs built with `hats=TEST_HATS`):
  - three hats on one session reach the finale; `Result.actions` equals what a plain `Controller` session plays for the same events (parity with `test_nfc_style_events_match_typed_keywords`);
  - two sessions do not leak into each other;
  - `reset` clears state, keeps the id, and a following hat has fatigue 1;
  - `status` event returns the three-line message and no actions;
  - a listener receives every `Result`; an unsubscribed listener receives none; a raising listener does not break dispatch or other listeners;
  - **robot rehearsal**: attach `make_player(RecordingOutput())` to session `"robot"`, run `ScriptedInput([...three hats...]).run(hub.dispatcher("robot"))`; the recording output ends with `("say", FINALE)`, a subscribed listener saw three results for `"robot"`, and a hat dispatched to another session plays nothing on the robot output;
  - a raising output adapter is logged and the state is still committed;
  - **persistence**: with `tmp_path / "t.sqlite3"`, dispatch two hats, close the connection, open a new checkpointer, graph and hub on the same file; `status` shows fatigue 2 and the third hat delivers the finale;
  - concurrency smoke: 8 threads each dispatching `hat_placed` alternately `crown`/`pirate` on one session finish without error and `switch_count` equals the number of non-ignored dispatches reported by the results.
- **VALIDATE**: `python -m pytest tests/test_hub.py -q`
- **SATISFIES**: AC 3, AC 4, AC 6

### 8. CREATE `too_many_hats/web/schemas.py` and `web/app.py`

- **IMPLEMENT**: pydantic models `EventIn` (`kind: Literal["hat_placed", "hat_removed", "question", "reset"]`, `value: str = Field("", max_length=500)`), `ActionOut`, `StatusOut`, `ResultOut`, `HatsOut`. `create_app` and `main()` per the HTTP API design block. `main()` handles config errors like `cli.main` and calls `uvicorn.run(create_app(settings), host=settings.host, port=settings.port, log_level=settings.log_level.lower())`.
- **IMPLEMENT** request validation in the events endpoint: `sid` path parameter with `pattern=SESSION_ID_PATTERN`; `hat_placed` whose value is not in `hats` raises `HTTPException(422, "Unknown hat: ...")`; `question` whose stripped value is empty raises 422; `hat_removed`/`reset` ignore `value`.
- **PATTERN**: the WebSocket bridge below ran green during planning (fastapi 0.168.3, starlette 1.11.2): a frame arrived for a POST handled in the threadpool and for a publish from a plain `threading.Thread` (the hardware case), and the connection list was empty after disconnect. Build the real one from it.
    ```python
    conns: dict[str, list] = {}

    def publish(sid, payload):                      # called from worker threads
        for loop, q in list(conns.get(sid, [])):
            loop.call_soon_threadsafe(q.put_nowait, payload)

    @app.websocket("/ws/{sid}")
    async def ws(websocket: WebSocket, sid: str):
        await websocket.accept()
        q: asyncio.Queue = asyncio.Queue()
        entry = (asyncio.get_running_loop(), q)
        conns.setdefault(sid, []).append(entry)
        await websocket.send_json({"type": "status"})
        try:
            while True:
                await websocket.send_json(await q.get())
        except WebSocketDisconnect:
            pass
        finally:
            conns[sid].remove(entry)

    # test
    with TestClient(app) as client, client.websocket_connect("/ws/a") as a:
        assert a.receive_json() == {"type": "status"}
        client.post("/e/a")
        assert a.receive_json() == {"type": "result", "sid": "a"}
    ```
- **GOTCHA**: build the graph, hub and checkpointer inside the lifespan and store them on `app.state`; tests must use `with TestClient(app) as client:` or the lifespan never runs.
- **GOTCHA**: `create_app(Settings(db_path=":memory:", ...), hats=TEST_HATS)` must work with no environment access so tests are hermetic; only `main()` reads the environment.
- **GOTCHA**: for the WebSocket, validate the session id manually and `await websocket.close(code=1008)` on mismatch; path `pattern` validation does not apply the same way to WebSocket routes.
- **GOTCHA**: create a placeholder `too_many_hats/static/index.html` now so the mount has a directory. Asset URLs are `/static/app.js` and `/static/style.css`.
- **CREATE** `tests/test_web.py`:
  - `GET /healthz`; `GET /api/hats` returns `TEST_HATS`, threshold and postures;
  - fresh session status has empty defaults and the threshold;
  - three `hat_placed` posts reach the finale; the last response's actions end with `{"kind": "say", "value": FINALE}`; every response has a distinct `event_id`;
  - question, remove, reset behave as in the hub tests, over HTTP;
  - 422 for unknown hat, blank question, 501-char question, unknown kind, bad session id; state unchanged after each;
  - WebSocket: connect, receive the `status` frame, post a hat, receive a `result` frame whose `event_id` equals the POST response's; a second socket on a different session receives nothing for it (assert by posting to its own session afterwards and checking the first frame it gets is its own);
  - rehearsal wiring: `create_app(Settings(output="terminal", db_path=":memory:"))` with `time.sleep` monkeypatched prints the say/move lines to stdout (`capsys`) when a hat is posted to the `robot` session and prints nothing for another session;
  - persistence over HTTP: two app instances on the same `tmp_path` database file share session state;
  - `GET /` returns 200 HTML.
- **VALIDATE**: `python -m pytest tests/test_web.py -q`
- **SATISFIES**: AC 2, AC 3, AC 4, AC 6, AC 8

### 9. CREATE the browser UI in `too_many_hats/static/`

- **IMPLEMENT**: `index.html`, `style.css`, `app.js` per the Browser UI design block. No external CDN assets, fonts or scripts; the app must work offline.
- **GOTCHA**: build the WebSocket URL from `location` (`ws:` for `http:`, `wss:` for `https:`).
- **GOTCHA**: disable nothing while actions play; queue incoming results instead, so a fast clicker or a hardware event during playback is not lost.
- **GOTCHA**: `textContent` only for dynamic strings.
- **VALIDATE**: `python -m pytest tests/test_web.py -q` (static file served) then the Level 4 manual checklist below.
- **SATISFIES**: AC 2

### 10. UPDATE `tests/test_web.py`: static asset checks

- **IMPLEMENT**: `GET /static/app.js` and `/static/style.css` return 200; `index.html` references both by relative path and contains no `http://` or `https://` asset URLs; `app.js` does not contain `innerHTML`.
- **VALIDATE**: `python -m pytest tests/test_web.py -q`
- **SATISFIES**: AC 2

### 11. VERIFY rehearsal mode end to end by hand

- **IMPLEMENT**: nothing new; fix whatever this exposes.
- **VALIDATE**: `HATS_INPUT=keyboard HATS_OUTPUT=terminal HATS_DB=:memory: too-many-hats-web`, open `http://127.0.0.1:8765/?session=robot`, type `crown`, `pirate`, `chef` in the terminal. The terminal prints the lines and the browser robot performs the same sequence, ending in the finale.
- **GOTCHA**: uvicorn's access log interleaves with the prompt; if it makes the prompt unusable, pass `access_log=False` to `uvicorn.run` when `settings.input == "keyboard"`.
- **SATISFIES**: AC 6

### 12. ADD quality gates: ruff, mypy, coverage, CI

- **IMPLEMENT**: run `ruff format .` once and `ruff check --fix .`; fix remaining findings by hand. Make `mypy` pass (add precise annotations; use `Any` for the compiled graph and chat model types rather than `# type: ignore`). Add the coverage `addopts` from task 1. Create `.github/workflows/ci.yml`: on push and pull_request; matrix `os: [ubuntu-latest, windows-latest]`, `python-version: ["3.11", "3.13"]`; steps checkout, setup-python with pip cache, `pip install -e ".[dev]"`, `ruff check .`, `ruff format --check .`, `mypy`, `pytest`.
- **GOTCHA**: `cli.main` and `web.app.main` are thin; cover them with one test each that monkeypatches `uvicorn.run` / `input` rather than excluding them from coverage.
- **VALIDATE**: `ruff check . && ruff format --check . && mypy && python -m pytest -q`
- **SATISFIES**: AC 9

### 13. UPDATE `README.md`

- **IMPLEMENT**: new tree; install (`python -m venv .venv`, `pip install -e ".[dev]"`); run web (`too-many-hats-web`, open the URL); run terminal (`too-many-hats`); the Settings table; API table; "Add a hat" now edits `too_many_hats/hats.json` and needs no UI change; persistence and how to wipe it (delete the file or press Reset); LLM section with `pip install -e ".[llm]"`, `HATS_MODEL=anthropic:claude-haiku-5-5` (confirm the id is current before writing it) and the fallback behaviour; rehearsal mode; a "Robot" section left as a stub heading that task 20 fills in; state plainly that the server has no authentication and binds to localhost.
- **CREATE** `AGENTS.md` in the style of `C:\code\karen_whisperer\AGENTS.md`: what the app is; the rules that keep it working (the graph never does I/O; every event goes through `SessionHub.dispatch`; adapters are the only place hardware or terminal code lives; the finale is never model-written; `hats.json` is the only place hats are defined); the four commands to run before handing work back (ruff check, ruff format --check, mypy, pytest).
- **VALIDATE**: follow the README install and run commands verbatim in a fresh clone directory; they work.
- **SATISFIES**: AC 10

---

## TESTING STRATEGY

### Unit Tests

pytest, behaviour-level, hermetic (no network, no environment mutation, `tmp_path` for files, `:memory:` checkpointer by default). `hats`, `config`, `adapters`, graph fallback.

### Integration Tests

`test_hub.py` (controller + graph + checkpointer + adapters) and `test_web.py` (FastAPI `TestClient`, including WebSocket and SQLite persistence across app instances).

### Edge Cases

- Unknown hat, blank question, 500 vs 501 characters, malformed session id
- Repeated hat (ignored), remove then re-place, reset keeps the session id
- LLM raises; LLM returns whitespace; `HATS_MODEL` set without langchain installed
- Actions returned as lists after a SQLite round trip
- Listener raises; output adapter raises
- Hardware-originated event while a browser is connected; event on a different session does not reach the robot output
- Concurrent dispatches on one session
- Invalid `hats.json` and invalid env values fail at startup with a named cause
- WebSocket disconnect and reconnect (manual)

---

## VALIDATION COMMANDS

### Level 1: Syntax & Style

```bash
ruff check . && ruff format --check . && mypy
```

### Level 2: Unit Tests

```bash
python -m pytest tests/test_hats.py tests/test_config.py tests/test_adapters.py tests/test_graph.py tests/test_simulator.py -q
```

### Level 3: Integration Tests

```bash
python -m pytest -q        # full suite with the 90% coverage gate
```

### Level 4: Manual Validation

1. `too-many-hats-web`, open `http://127.0.0.1:8765`.
2. Click crown, pirate, chef: postures go upright, head tilt, droop; the third ends with the head lowering, a 3-second pause, and "Now I know what Todd feels like."
3. Ask a question: answered in persona, fatigue unchanged. Remove hat: hat disappears, persona "none", responsibilities kept.
4. Stop the server (Ctrl+C), start it again, reload: status is intact.
5. Reset: status clears; the finale can be reached again.
6. `curl -s -X POST localhost:8765/api/sessions/demo/events -H "content-type: application/json" -d '{"kind":"hat_placed","value":"crown"}'` returns a Result; with `/?session=demo` open, the browser plays it.
7. Rehearsal mode (task 11).
8. `HATS_PORT=abc too-many-hats-web` exits with code 2 and a one-line message.

### Level 5: Additional Validation (Optional)

The `agent-browser` skill can drive steps 2-5 and capture screenshots as evidence.

---

## ACCEPTANCE CRITERIA

- [ ] AC 1: `pip install -e ".[dev]"` in a fresh venv works; `too-many-hats` behaves as the old `python main.py`; all pre-existing tests pass after the move.
- [ ] AC 2: `too-many-hats-web` serves a browser UI where the full three-hat story, questions, removal and reset can be exercised with no robot and no network.
- [ ] AC 3: every event has one path (`SessionHub.dispatch`) and results reach connected browsers over WebSocket regardless of who sent the event.
- [ ] AC 4: session state survives a server restart when `HATS_DB` is a file.
- [ ] AC 5: with a model configured, a failing or empty model response produces the template line and a logged warning; the finale is never model-written.
- [ ] AC 6: a scripted input adapter and a recording output adapter attached to the robot session reproduce the story in tests, and rehearsal mode (`HATS_INPUT=keyboard HATS_OUTPUT=terminal`) mirrors terminal input in the browser. The robot adapters of tasks 15-16 plug into the same hub with no change to the graph, controller, hub or UI.
- [ ] AC 7: the terminal status string and all template wording are unchanged.
- [ ] AC 8: invalid `hats.json`, invalid environment values and invalid HTTP payloads are rejected with a message naming the cause; no state changes.
- [ ] AC 9: `ruff check`, `ruff format --check`, `mypy` and `pytest` (coverage >= 90%) pass locally and in CI on Ubuntu and Windows.
- [ ] AC 10: README matches the shipped behaviour, including the hardware hand-off steps.

---

## COMPLETION CHECKLIST

- [ ] All tasks completed in order
- [ ] Each task validation passed immediately
- [ ] All validation commands executed successfully
- [ ] Full test suite passes with the coverage gate
- [ ] No linting or type checking errors
- [ ] Manual checklist (Level 4) confirmed
- [ ] Acceptance criteria all met

---

## ROBOT EXTENSION (tasks 14-20)

**Depends on:** tasks 1-13 complete and green. Nothing in tasks 1-13 changes except where task 15 says so.

### Three ways to run, one codebase

| Mode | Start | Hats come from | Output goes to |
|---|---|---|---|
| Browser only | `too-many-hats-web` | browser clicks | browser robot |
| Simulated robot | `reachy-mini-daemon --sim` (or `--mockup-sim`), then `too-many-hats-robot` | browser clicks (the daemon turns NFC off in simulation) | simulated Reachy + browser mirror |
| Real robot | Reachy Mini Control (daemon), then `too-many-hats-robot` or the dashboard tile | real hats on the NFC reader, and browser clicks | real Reachy + browser mirror |

The robot app is `SessionHub` with `ReachyOutput` attached to the robot session and `NfcInput` feeding it. The browser UI is served by the robot app and defaults to the robot session, so it mirrors whatever the hardware does and can also drive it.

### Verified during planning (2026-12-20, this machine, `reachy-mini` 1.16.0 from `C:\code\karen_whisperer\.venv`)

- Mock daemon: `reachy-mini-daemon --mockup-sim --no-nfc --no-media --headless --fastapi-port 8011` started; `ReachyMini(port=8011, connection_mode="localhost_only", media_backend="no_media")` connected; four `goto_target` calls with the poses below each blocked for about 0.81 s at `duration=0.8` and raised nothing.
- `GET /api/nfc/tag` on that daemon answered `{"present": false, "uid": null, "content": null, "readable": false, ...}` and `GET /api/nfc/status` answered `{"connected": false, "enabled": false, "error": "NFC reader disabled", "error_code": "DISABLED", ...}`. Both routes always answer, reader or not.
- `pyttsx3` 2.99 wrote a 2.2 s, 22050 Hz WAV of a persona line in under a second, three times in a row from three different non-main threads, using a fresh `pyttsx3.init()` per call followed by `save_to_file`, `runAndWait`, `stop`.
- `media.play_sound(path)` accepts an absolute file path and returns immediately (`reachy_mini/media/audio_gstreamer.py:540-586`), so the adapter must wait for the clip's length itself.
- `ReachyMiniApp` builds a FastAPI `settings_app` when `custom_app_url` is set, serves `<module dir>/static/index.html` at `/` and the folder at `/static`, and runs it on the URL's host and port (`reachy_mini/apps/app.py:59-89, 110-135`). `_get_instance_path` is the file of the module that defines the subclass (`app.py:179-185`), which is why the class lives in `too_many_hats/main.py` and the UI in `too_many_hats/static/`.

NOT verified, so each has a task check or a manual step: the MuJoCo simulator (`--sim`) on this machine; sound actually coming out of the robot; the real NFC reader; whether `LocalNetworkGuardMiddleware` on `settings_app` lets the WebSocket through (task 19 checks it with the mock daemon).

### Additional settings

| Env var | Field | Default | Validation |
|---|---|---|---|
| `HATS_DAEMON_URL` | `daemon_url: str` | `http://127.0.0.1:8000` | starts with `http://` or `https://`; trailing slash stripped |
| `HATS_SPEECH` | `speech: str` | `robot` | `robot` or `off` |
| `HATS_NFC_INTERVAL` | `nfc_interval: float` | `0.25` | > 0 (seconds between polls) |
| `HATS_NFC_ABSENT_POLLS` | `nfc_absent_polls: int` | `3` | >= 1 (consecutive empty polls before a hat counts as removed) |

In the robot app `HATS_PORT` and `HATS_HOST` are ignored (the port is fixed by `custom_app_url`) and `HATS_DB` defaults to `:memory:`.

### Robot modules (`too_many_hats/robot/`)

```python
# poses.py - one entry per adapters.POSTURES member; a test enforces the match
@dataclass(frozen=True)
class Pose:
    pitch: float                      # degrees
    roll: float                       # degrees
    antennas: tuple[float, float]     # radians, (right, left)
    duration: float                   # seconds

POSES = {
    "upright":    Pose(0, 0,  (-0.17, 0.17), 0.8),
    "head_tilt":  Pose(0, 15, (0.5, 0.5),    0.8),
    "droop":      Pose(20, 0, (-1.5, 1.5),   1.0),
    "lower_head": Pose(35, 0, (-2.5, 2.5),   1.5),
}

# speech.py
class Speaker(Protocol):
    def synthesize(self, text: str) -> tuple[Path, float]: ...   # (wav path, seconds)

class Pyttsx3Speaker:   # fresh engine per call under a lock; file cached as <sha1(text)>.wav in a temp dir; length read with `wave`

# reachy_output.py - implements adapters.OutputAdapter
class ReachyOutput:
    def __init__(self, mini, speaker: Speaker | None, *, head_pose=None, sleep=time.sleep): ...
    def move(self, posture): ...   # POSES lookup -> mini.goto_target(head=head_pose(pitch=, roll=), antennas=[...], duration=)
    def say(self, text): ...       # speaker.synthesize -> mini.media.play_sound(str(path)) -> sleep(seconds + 0.2)
    def pause(self, seconds): ...  # sleep

# nfc_input.py - implements adapters.InputAdapter
class TagTracker:                   # pure logic, no I/O
    def __init__(self, hats, absent_polls: int = 3): ...
    def update(self, tag: dict) -> InputEvent | None: ...

class NfcInput:
    def __init__(self, hats, fetch_tag: Callable[[], dict], *, interval=0.25, absent_polls=3, stop_event: threading.Event, sleep=None): ...
    def run(self, dispatch: Dispatch) -> None: ...   # poll until stop_event is set

def daemon_tag_fetcher(daemon_url: str) -> Callable[[], dict]: ...   # httpx GET {daemon_url}/api/nfc/tag, timeout 2 s
def nfc_status(daemon_url: str) -> dict: ...                         # httpx GET {daemon_url}/api/nfc/status
```

`TagTracker.update` rules (the hat name is the tag's text, compared after `.strip().casefold()`):

1. `present` true, `content` names a known hat different from the current one: remember it, reset the absence counter, return `hat_placed`. Swapping hats without a gap is just a new `hat_placed`.
2. `present` true, same hat as current: reset the absence counter, return nothing.
3. `present` true, content missing, unreadable or not a known hat: log a warning once per `uid` (including the tag's `error`), reset the absence counter, return nothing. An unknown tag never removes the current hat.
4. `present` false: increment the absence counter; when it reaches `absent_polls` and a hat is current, clear it and return `hat_removed`. This debounces a tag that flickers as the hat is nudged.

`NfcInput.run`: a failed fetch (daemon down, timeout, bad JSON) is logged once per outage, counted as neither present nor absent, and retried after `interval`; recovery is logged once.

### Robot app (`too_many_hats/main.py`)

```python
class TooManyHats(ReachyMiniApp):  # type: ignore[misc]
    custom_app_url = "http://0.0.0.0:8765/"
    dont_start_webserver = False

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.settings = Settings.from_env(robot=True)        # robot=True applies the robot defaults above
        self.runtime = build_runtime(self.settings)
        self.settings_app.include_router(make_router(self.runtime, default_session=self.settings.robot_session))

    def run(self, reachy_mini, stop_event):
        hub, sid = self.runtime.hub, self.settings.robot_session
        speaker = Pyttsx3Speaker() if self.settings.speech == "robot" else None
        hub.dispatch(sid, {"kind": "reset", "value": ""})    # every robot run starts with a clean slate
        hub.attach_output(sid, make_player(ReachyOutput(reachy_mini, speaker)))
        # log nfc_status(); if it is connected and enabled start NfcInput in a daemon thread,
        # otherwise log "NFC reader not available (<error>): use the web UI to place hats" and carry on
        stop_event.wait()
        self.runtime.close()

def main() -> None:   # same shape as C:\code\karen_whisperer\karen_whisperer\main.py:51-57
```

`pyproject.toml` gains `too-many-hats-robot = "too_many_hats.main:main"`, `too-many-hats-tags = "too_many_hats.robot.tags:main"`, `[project.entry-points."reachy_mini_apps"] too_many_hats = "too_many_hats.main:TooManyHats"` and `keywords = ["reachy-mini-app"]`.

### 14. ADD robot extras; CREATE `robot/poses.py` and `robot/speech.py`

- **IMPLEMENT**: the `robot` and `sim` extras from Feature Metadata; `pip install -e ".[dev,robot]"`. The four new settings and `Settings.from_env(environ, *, robot=False)`. `poses.py` and `speech.py` per the design block. Add `[tool.pytest.ini_options] markers = ["sim: needs a running Reachy Mini simulator daemon", "tts: needs a working local speech engine"]`.
- **PATTERN**: the synthesis sequence that passed during planning: `e = pyttsx3.init(); e.save_to_file(text, path); e.runAndWait(); e.stop()`.
- **GOTCHA**: import `pyttsx3` inside `Pyttsx3Speaker`, never at module top, so the web app and CI work without the `robot` extra.
- **GOTCHA**: `pyttsx3` on Linux needs `espeak`; the real-synthesis test is marked `tts` and skipped unless `sys.platform == "win32"` and the import succeeds.
- **CREATE** tests in `tests/test_robot_output.py`: `set(POSES) == set(adapters.POSTURES)`; every duration > 0; (`tts`) `Pyttsx3Speaker().synthesize("hello")` returns an existing WAV with length > 0, the same text returns the cached path, and it works from a non-main thread. Extend `tests/test_config.py` for the new settings and `robot=True` defaults.
- **VALIDATE**: `python -m pytest tests/test_robot_output.py tests/test_config.py -q`
- **SATISFIES**: AC 11

### 15. CREATE `robot/reachy_output.py`; UPDATE `adapters.make_player`

- **IMPLEMENT**: `ReachyOutput` per the design block. `head_pose` defaults to a lazy import of `reachy_mini.utils.create_head_pose` (signature `create_head_pose(x=0, y=0, z=0, roll=0, pitch=0, yaw=0, mm=False, degrees=True)`). `move`: unknown posture logs a warning and returns; on `MoveBusyError` (lazy import from `reachy_mini.io.protocol`) wait 0.3 s and retry, three attempts, then log and give up. `say` with `speaker=None` logs the text and returns.
- **UPDATE** `make_player`: wrap each action in its own `try/except Exception` that logs and continues, so a failed `say` cannot skip the head drop and finale that follow it. Add a test for it in `tests/test_adapters.py`.
- **GOTCHA**: the tests must not need the SDK. Use a `FakeMini` with `goto_target(**kwargs)` recording calls and a `media.play_sound(path)` recorder, pass `head_pose=lambda **kw: kw`, `sleep=recorded.append`, and a `FakeSpeaker`. Raise a locally defined exception class named `MoveBusyError` from the fake; match busy errors by `type(exc).__name__ == "MoveBusyError"` so no SDK import is needed to recognise it.
- **ADD** to `tests/test_robot_output.py`: each posture produces one `goto_target` call with that pose's pitch, roll, antennas and duration; `say` synthesizes, plays the returned path and sleeps for the clip length plus 0.2; `pause` sleeps for its value; busy twice then success makes three calls; busy three times logs and does not raise; a speaker that raises is logged and does not raise; `ReachyOutput` satisfies `OutputAdapter` (annotated assignment); driving the full three-hat story from `SessionHub` through `make_player(ReachyOutput(fake, fake_speaker))` yields goto calls in the order upright, head_tilt, droop, lower_head and the last spoken text is `FINALE`.
- **VALIDATE**: `python -m pytest tests/test_robot_output.py tests/test_adapters.py -q`
- **SATISFIES**: AC 11

### 16. CREATE `robot/nfc_input.py`

- **IMPLEMENT**: `TagTracker`, `NfcInput`, `daemon_tag_fetcher`, `nfc_status` per the design block and the four update rules.
- **GOTCHA**: `httpx` is imported inside `daemon_tag_fetcher` and `nfc_status`; `TagTracker` and `NfcInput` import nothing outside the standard library and the package.
- **GOTCHA**: read tag dicts defensively (`tag.get("present")`, `tag.get("content")`); the daemon's full `NfcTag` shape is in `reachy_mini/nfc/reader.py:98-112`.
- **CREATE** `tests/test_nfc_input.py` (no network; a list of dicts as the fetch sequence, `sleep` replaced, `stop_event` set by the fake when the sequence ends):
  - empty reader forever: no events;
  - crown appears: one `hat_placed` crown, however many polls it stays;
  - content `"  Crown\n"`: normalised to crown;
  - crown then two empty polls then crown: no events after the first (debounce); crown then three empty polls: `hat_removed`;
  - crown then pirate with no gap: `hat_placed` pirate, no removal;
  - unknown tag text, blank tag, `readable` false: no event, one warning per uid, the current hat is kept;
  - tag already present on the first poll: `hat_placed`;
  - fetch raises twice then recovers: no events lost, one outage warning, one recovery line;
  - `daemon_tag_fetcher` against `httpx.MockTransport` returning the exact JSON captured during planning (`present: false ...`) and a present tag;
  - end to end: `NfcInput` feeding `hub.dispatcher("robot")` with crown, gap, pirate, gap, chef reaches the finale on a `RecordingOutput`, and fatigue is 3.
- **VALIDATE**: `python -m pytest tests/test_nfc_input.py -q`
- **SATISFIES**: AC 12

### 17. CREATE `robot/tags.py` (command `too-many-hats-tags`)

- **IMPLEMENT**: `argparse` subcommands, all against `HATS_DAEMON_URL`:
  - `list`: the hat names from `hats.json`.
  - `status`: `GET /api/nfc/status`; prints connected, enabled, port and `error`.
  - `read`: `GET /api/nfc/tag`; prints uid, model, content, and whether the content is a known hat.
  - `write <hat>`: refuses a name not in `hats.json`; prints "Hold the tag on the reader..."; `POST /api/nfc/write` with `{"text": "<hat>"}` and a 30 s timeout; then reads back and confirms `content` equals the hat.
- **GOTCHA**: `write` errors are codes in the JSON (`NO_TAG`, `TOO_LONG`, `LOCKED`, `WRITE_REFUSED`, `BUSY`, `NOT_CONNECTED`, ... `reachy_mini/nfc/reader.py:166-183`); print the code and the `detail`. HTTP 503 means the reader is off or absent; say so and point at `status`. Exit code 0 on success, 1 on any failure, 2 on usage errors.
- **CREATE** `tests/test_tags.py` with `httpx.MockTransport` (inject the client through a module-level factory): each subcommand's happy path; unknown hat refused without a request; `success: false` with a code exits 1 and prints the code; 503 exits 1 with the reader-off message; read-back mismatch exits 1.
- **VALIDATE**: `python -m pytest tests/test_tags.py -q && too-many-hats-tags list`
- **SATISFIES**: AC 13

### 18. CREATE `too_many_hats/main.py` (the Reachy Mini app) and platform files

- **IMPLEMENT**: the class and `main()` per the design block; the `pyproject.toml` entries; root `index.html` and `style.css` (a short landing page, modelled on `C:\code\karen_whisperer\index.html`); README front matter with the tags `reachy_mini` and `reachy_mini_python_app` (copy the shape of `C:\code\karen_whisperer\README.md:1-12`). Add `[tool.coverage.run] omit = ["too_many_hats/main.py"]` because CI has no SDK.
- **PATTERN**: `C:\code\karen_whisperer\karen_whisperer\main.py:20-57`.
- **GOTCHA**: `too_many_hats/main.py` is the only module that imports `reachy_mini` at import time. Nothing in the web app, CLI or tests (other than `test_robot_app.py`) may import it.
- **GOTCHA**: do not add a `/` route or a `/static` mount in `make_router`; the base class already registers both from `too_many_hats/static/`.
- **GOTCHA**: `run()` must return promptly once `stop_event` is set: the NFC thread is a daemon thread watching the same event, and `runtime.close()` runs in a `finally`.
- **CREATE** `tests/test_robot_app.py`, starting with `pytest.importorskip("reachy_mini")`: the entry point group `reachy_mini_apps` contains `too_many_hats`; `TooManyHats().settings_app` has the `/api/hats` and `/api/sessions/{sid}/events` routes; `run(FakeMini(), stop_event)` with the event set from a timer returns, having reset the robot session and attached an output (a hat dispatched to the robot session before the event is set produces `goto_target` calls on the fake); with `nfc_status` monkeypatched to "not connected" no NFC thread starts and the warning is logged.
- **VALIDATE**: `python -m pytest tests/test_robot_app.py -q` then `PYTHONUTF8=1 reachy-mini-app-assistant check .` (fix what it reports; if it demands something that conflicts with this plan, stop and report).
- **SATISFIES**: AC 14

### 19. VERIFY against the simulator; CREATE `tests/test_sim.py`

- **IMPLEMENT**: `tests/test_sim.py`, marked `sim`, skipped unless `HATS_SIM_PORT` is set and `GET http://127.0.0.1:<port>/api/daemon/status` answers. It connects `ReachyMini(port=<port>, connection_mode="localhost_only", media_backend="no_media")`, attaches `ReachyOutput(mini, speaker=None)` to a hub, plays crown, pirate, chef with the pause patched to zero, and asserts no adapter error was logged and the elapsed time is at least the sum of the four pose durations (proof the moves really ran and blocked).
- **VALIDATE** (automated, mock simulator, the exact daemon command that worked during planning):
  ```bash
  reachy-mini-daemon --mockup-sim --no-nfc --no-media --headless --fastapi-port 8011 &
  HATS_SIM_PORT=8011 python -m pytest -m sim -q ; kill %1
  ```
- **VALIDATE** (manual, full app on the mock simulator; close Reachy Mini Control first, never run two daemons): terminal 1 `reachy-mini-daemon --mockup-sim --headless`; terminal 2 `too-many-hats-robot`; open `http://127.0.0.1:8765`. The page opens on the robot session with no `?session=`; clicking crown, pirate, chef plays the story in the browser while terminal 2 logs each move; the log says the NFC reader is not available and the app keeps running; Ctrl+C stops it cleanly.
- **VALIDATE** (manual, 3D simulator): `pip install -e ".[sim]"`, then the same with `reachy-mini-daemon --sim`. Watch the MuJoCo robot: `droop` and `lower_head` must tilt the head DOWN and `head_tilt` must lean it sideways. If pitch goes up instead, negate the pitch values in `POSES`. Tune angles and antenna positions here until the four postures read clearly.
- **GOTCHA**: if the browser's WebSocket or POST is rejected under the robot app but works under `too-many-hats-web`, the cause is `LocalNetworkGuardMiddleware` on `settings_app` (`reachy_mini/daemon/app/middleware.py`); read it and adapt the client (same-origin requests from `localhost` are its intended case) rather than removing the middleware.
- **GOTCHA**: MuJoCo on this machine was not tried during planning. If `--sim` will not install or start, record that in the report and rely on `--mockup-sim` plus the browser robot; do not block the rest.
- **SATISFIES**: AC 14, AC 15

### 20. UPDATE `README.md` and `AGENTS.md` for the robot

- **IMPLEMENT**: the three-modes table; simulator instructions; the real-robot checklist below, verbatim; `too-many-hats-tags` usage; the new settings; speech notes (offline voice, `HATS_SPEECH=off`); "never run two daemons"; install into the dashboard environment for the tile (`& "<dashboard app venv>\Scripts\python.exe" -m pip install -e C:\code\too_many_hats[robot]`, as in `C:\code\karen_whisperer\README.md:69-74`). Add to `AGENTS.md`: `too_many_hats/main.py` is the only module importing `reachy_mini`; keep the platform structure (entry point, class in `main.py`, UI in `too_many_hats/static/`, root `index.html` and `style.css`, README front matter).
- **VALIDATE**: `ruff check . && ruff format --check . && mypy && python -m pytest -q`
- **SATISFIES**: AC 10, AC 16

### Level 4b: real robot checklist (manual, for the user, once the NFC kit is fitted)

1. Update Reachy Mini Control so the daemon is on the 1.16 line (the NFC routes need it), power the robot, connect USB, open Reachy Mini Control. Nothing else may be running a daemon.
2. `too-many-hats-tags status` shows `connected: true`. If it shows `DISABLED`, switch the reader on in Reachy Mini Control.
3. For each hat: hold its tag on the reader and run `too-many-hats-tags write crown` (then `pirate`, `chef`); each ends with "verified". Fix the tags inside the hats.
4. `too-many-hats-robot`, open `http://127.0.0.1:8765`.
5. Put the crown on: the robot sits upright and speaks the Executive line through its own speaker; the browser shows the same.
6. Swap to the pirate hat, then the chef hat: head tilt, then droop, head lowers, three-second pause, "Now I know what Todd feels like."
7. Take the hat off: the browser shows no hat within about a second. Nudge a hat without removing it: nothing happens.
8. Put an untagged or unknown card on the reader: nothing happens and the log has one warning.
9. Press Reset in the browser, repeat the story in a different order.
10. Stop the app from the dashboard or with Ctrl+C: it exits cleanly and the daemon stays up.
11. Note anything to tune: pose angles, speech rate, the removal debounce (`HATS_NFC_ABSENT_POLLS`), poll interval.

### Additional acceptance criteria

- [ ] AC 11: `ReachyOutput` turns every posture the graph can emit into a `goto_target` call and every line into synthesized speech played through the robot's media, and a failure in one action never skips the rest.
- [ ] AC 12: `NfcInput` turns daemon tag readings into `hat_placed` and `hat_removed` with debounce, ignores unknown tags, and survives daemon outages; a scripted tag sequence reaches the finale through the hub.
- [ ] AC 13: `too-many-hats-tags` can list hats, report reader status, read a tag, and write and verify a hat name, with clear messages for every daemon error code.
- [ ] AC 14: `too-many-hats-robot` runs as a Reachy Mini app (entry point registered, platform check passes), serves the same UI on the robot session, and runs with or without an NFC reader.
- [ ] AC 15: the full story plays on the simulator: automated on the mock daemon, and by eye in the browser (and in MuJoCo if it installs).
- [ ] AC 16: the README carries the simulator steps and the real-robot checklist, and the web-only install still works without the `robot` extra (CI proves it).

---

## OPEN QUESTIONS / ASSUMPTIONS

Answered by the user before planning: web app (CLI kept), SQLite checkpoint, LLM optional with template fallback, interfaces plus fakes now, and the robot must plug in later.

- Verified - library versions, `SqliteSaver(conn)`, `delete_thread` on both savers, and the WebSocket bridge (install and spike run during planning).
- Assumed - local, single-user use: no auth, localhost bind, no Docker. Confirm before exposing it on a network.
- Assumed - the robot is one session with a fixed id (`robot`); browser visitors each get their own session unless they open `/?session=robot`.
- Assumed - reset keeps the session id and deletes its checkpoint (the CLI keeps its existing new-uuid reset).
- Assumed - hat removal stays silent. With a real robot you may want a motion or line on removal; that is a graph change and is left for you to decide.
- Assumed - browser speech is optional and off by default; robot speech is the Reachy adapter's job.
- Assumed - `origin` is GitHub, so CI is GitHub Actions.
- Assumed - robot speech is offline `pyttsx3` (a plain Windows system voice), played through the robot's speaker. It was chosen because it needs no key or network and was verified here; say so if you want a neural voice and it becomes a second `Speaker` class.
- Assumed - a tag names its hat by carrying the hat name as text (`crown`), written with `too-many-hats-tags write`. No UID mapping file.
- Assumed - every start of the robot app resets the robot session, so a demo never begins already fatigued. Browser-only sessions still persist.
- Assumed - in simulation, hats are placed from the browser, because the daemon disables NFC in both simulator modes.
- Not verifiable until the kit arrives - the real NFC reader, and audio out of the robot. Level 4b is the check.

## HARDWARE FACTS (read from the installed SDK; the ROBOT EXTENSION builds on them)

Read from the SDK installed at `C:\code\karen_whisperer\.venv\Lib\site-packages\reachy_mini` (`reachy-mini` 1.16.0) and from the user's working app in `C:\code\karen_whisperer`. The machine's robot is a Reachy Mini Lite on USB (`C:\code\karen_whisperer\agents.local.md`).

- **Motion blocks.** `ReachyMini.goto_target(head=<4x4 pose>, antennas=[right, left], duration=...)` (`reachy_mini.py:674`) waits for the move to finish, so the `OutputAdapter.move` contract holds. It raises `MoveBusyError` if another move is running; the adapter must catch it (the hub already logs and swallows adapter errors).
- **NFC is owned by the daemon.** Apps never open the reader; they poll `GET http://localhost:8000/api/nfc/tag` (`daemon/app/routers/nfc.py:47`), which returns `NfcTag` (`nfc/reader.py:98`): `present`, `uid`, `content` (first text or URI value), `readable`, `error`. `GET /api/nfc/status` reports whether the reader is connected. The NFC `InputAdapter` is therefore a polling loop with edge detection: `present` turning true with a known hat in `content` → `hat_placed`; `present` turning false → `hat_removed`. `POST /api/nfc/write` can write the hat name onto a tag.
- **Simulation exists.** The daemon has `--sim` (MuJoCo) and `--mockup-sim` (no MuJoCo) (`daemon/app/main.py:836-846`), so the Reachy output adapter can be tested with no hardware. NFC is disabled in both simulation modes, so the NFC adapter is tested against a fake HTTP response.
- **No text-to-speech.** Audio out is `media.play_sound(sound_file)` and `push_audio_sample(...)` (`media/media_manager.py:263,340`). `say` needs a TTS step that produces audio first.
- **Dashboard app shape.** A subclass of `ReachyMiniApp` with `run(self, reachy_mini, stop_event)` (`apps/app.py:164`), registered under the `reachy_mini_apps` entry point, README front-matter tags, root `index.html` and `style.css`, checked with `reachy-mini-app-assistant check .` (`C:\code\karen_whisperer\AGENTS.md:22-24`, `pyproject.toml:30-31`). `ReachyMiniApp` can host a FastAPI `settings_app` via `custom_app_url`; the web app from this plan can be mounted there.
- **Ports.** The daemon is on 8000 and the conversation app UI on 7860; this app defaults to 8765.
- **Dependency pin.** `reachy-mini>=1.16,<1.17`, as an optional `robot` extra so the web app installs without it.

## NOTES (open canvas)

**Why a hub instead of calling `Controller` from the endpoint.** With only a browser, request/response is enough. The robot changes the topology: events originate from a reader attached to the server, and the output is a device, with the browser demoted to a monitor. The hub makes "who sent it" and "who hears it" independent, so the web-only app and the robot app are the same program with different adapters attached.

**Why WebSocket rather than SSE or polling.** All three work. FastAPI's `TestClient` tests WebSockets synchronously and deterministically; infinite SSE streams are awkward to test.

**Why the browser plays actions instead of the server sleeping.** The server returns the ordered action list immediately; timing belongs to whichever device performs it. The robot output adapter blocks under the session lock; browsers time their own playback.

**Why per-dispatch `Controller` instances.** `Controller` holds only a thread id and a `play` callable, so constructing one per event with `play=collected.extend` reuses its routing and status code untouched and keeps the CLI path identical.

**Rejected:** pydantic-settings (one more dependency for ten variables); a JS framework and build step; Postgres; changing `Controller.reset` semantics for the CLI; making unknown hats a silent no-op over HTTP (the graph still ignores them for hardware, but an HTTP caller deserves a 422).

**Risk order (after the planning spike):** strict mypy and docstring lint on LangGraph-typed code (task 12), keyboard thread sharing a terminal with uvicorn logs (task 11), browser playback timing (task 9, manual check only). The WebSocket bridge and `delete_thread` are verified.

## AMENDMENTS

- 2026-12-20 — before execution: dependencies installed and pinned from real versions; SQLite saver API and WebSocket bridge verified by spike; layout changed from `src/` to flat and build backend, ruff and mypy config changed to mirror `C:\code\karen_whisperer`; default port moved off 8000 (Reachy daemon); Reachy SDK facts recorded from the locally installed SDK, replacing the "unverified" note.
- 2026-12-20 — before execution, at the user's request ("simulate the app with a robot, then run it with a real robot that has the NFC kit and real hats"): robot adapters moved into scope as ROBOT EXTENSION, tasks 14-20 (Reachy output, offline speech, NFC polling input, tag-writing command, Reachy Mini dashboard app, simulator verification, real-robot checklist). UI moved to `too_many_hats/static/` and the web app split into runtime, router and app so the Reachy app base class can host it. Mock simulator motion, NFC route shapes and threaded speech synthesis were verified by spike first.
