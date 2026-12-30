# Feature: Demo modes, a better voice, and showing the robot a hat

The following plan should be complete, but its important that you validate documentation and codebase patterns and task sanity before you start implementing.

Pay special attention to naming of existing utils types and models. Import from the right files etc.

## Feature Description

Three additions to Too Many Hats, built on the existing hub/graph/adapter structure:

1. **Demo modes.** The app holds several named demos and the operator picks one from the browser (or with
   `HATS_MODE` at startup). Mode `story` is today's demo (crown, pirate, chef, fatigue, finale). Mode
   `personas` is the "Virtual Hats" demo from `docs/reachy-mini-virtual-hats-spec.md`: cowboy, graduation
   cap, hard hat, Santa hat and baseball cap, each with a fixed greeting and gesture, no fatigue, no finale.
2. **A better voice.** Speech can come from ElevenLabs instead of the operating system's offline voice, with
   an optional voice per hat, an on-disk cache, and a fallback to the offline voice so a demo never stalls.
   The same voice plays in the browser.
3. **Showing the robot a hat.** A camera input adapter takes frames from the robot's camera, asks a vision
   model which hat of the active mode it sees, and emits the same `hat_placed` event the NFC reader and the
   browser emit.

## User Story

As the person presenting the Reachy Mini demo
I want to pick a demo mode, hold up a picture of a hat to the robot, and hear it answer in a good voice
So that I can run several convincing demos (including the AIE11 graduation celebration) before the NFC hats arrive

## Problem Statement

The app has exactly one story, one robotic offline voice, and hats can only arrive by browser click or NFC
tag. The NFC kit is not fitted yet, so on the real robot the only input is a mouse click, and the voice
undersells the demo.

## Solution Statement

- Restructure `hats.json` into modes; keep one compiled graph and store the active mode in session state, so
  every listener and the robot agree on the mode exactly as they agree on the hat today.
- Add a `rules` switch per mode (`story` | `persona`) that picks the path through the graph.
- Put a cloud `Speaker` behind the existing `Speaker` seam, cached on disk, wrapped in a fallback.
- Add `CameraInput`, shaped like `NfcInput`: pure confirmation logic plus a polling loop that takes its
  frame source and its classifier as arguments.

## Out of Scope / Non-Goals

- Not included: spoken conversation (microphone, speech to text). Questions are still typed in the browser.
  The spec's "speak after activation" criterion is met with the Ask box.
- Not included: OpenAI as a voice provider. Research found `/v1/audio/speech` models are scheduled to shut
  down on 2027-01-06 with a Realtime-only replacement (see NOTES). The `Speaker` seam stays open for it.
- Not included: using the browser's webcam as the camera. The camera is the robot's.
- Not included: collecting the 25 golden images. The plan ships the eval tool and an empty dataset file.
- Not included: drawn SVG artwork for the five new hats. They use the existing generic labelled hat.
- Not included: a `.env` loader. Keys are ordinary environment variables.
- Not changing: the `story` mode's behaviour, lines, finale, postures or timings.
- Not changing: NFC behaviour. NFC keeps working in every mode.
- Not changing: `main.py` stays the only module that imports `reachy_mini`.

## Feature Metadata

**Feature Type**: New Capability
**Estimated Complexity**: High
**Primary Systems Affected**: `hats.json`/`hats.py`, `graph.py`, `controller.py`, `hub.py`, `config.py`, `web/`, `static/`, `robot/`, `main.py`, new `voice.py`, `vision.py`, `robot/camera_input.py`
**Dependencies**: ElevenLabs REST API (through `httpx`), a vision-capable chat model through LangChain (`llm` extra), Reachy Mini SDK 1.16 camera (`reachy_mini.media.get_frame_jpeg`)

## Related Work

**Implements**: free-form request (2026-12-22) plus `docs/reachy-mini-virtual-hats-spec.md` (v0.2, untracked)   ·   **Epic**: none

**Back-references**:

- `.claude/plans/production-web-app-robot-ready.md` - Why: built the hub, adapters, robot app and NFC input this plan extends
- `.claude/plans/spikes/README.md` - Why: precedent for small throwaway spikes against the SDK

**Forward-references**:

- (none yet)

---

## CONTEXT REFERENCES

### Relevant Codebase Files IMPORTANT: YOU MUST READ THESE FILES BEFORE IMPLEMENTING!

- `AGENTS.md` - Why: the rules this plan must keep (and the three it amends in the last phase)
- `too_many_hats/hats.py` (whole file) - Why: validation style to extend; error messages name the hat and the rule
- `too_many_hats/graph.py` (lines 42-58 state, 79-87 routing, 111-129 response and finale, 167-173 `step`) - Why: all mode logic lands here
- `too_many_hats/controller.py` (lines 23-51) - Why: event kinds and `snapshot`
- `too_many_hats/hub.py` (lines 92-94 `status`, 113-155 `dispatch`) - Why: reset handling becomes mode-aware
- `too_many_hats/config.py` (lines 52-111 `Settings`, 119-132 `build_model`) - Why: pattern for new settings and for "optional package missing" errors
- `too_many_hats/web/app.py` (lines 57-131 `Runtime`, 134-197 router) - Why: new route, new payload fields, speaker and prewarm live on `Runtime`
- `too_many_hats/web/schemas.py` - Why: `EventIn`, `StatusOut`, `HatsOut` change
- `too_many_hats/robot/speech.py` (whole file) - Why: `Speaker` protocol and the cache/draft/lock pattern to mirror
- `too_many_hats/robot/nfc_input.py` (lines 23-118) - Why: `TagTracker` + `NfcInput.run` are the template for the camera adapter
- `too_many_hats/robot/reachy_output.py` (lines 45-72) - Why: `move` becomes keyframes; `say` passes the hat as the voice
- `too_many_hats/robot/poses.py` - Why: gains keyframes and two postures
- `too_many_hats/robot/tags.py` - Why: the CLI style to mirror for the two new CLIs
- `too_many_hats/main.py` (lines 36-83) - Why: wiring pattern (`_start_nfc`, `forget_on_reset`)
- `too_many_hats/keyword_simulator.py` - Why: gains a `mode <name>` command
- `too_many_hats/static/app.js`, `index.html`, `style.css` - Why: mode selector, per-mode buttons, audio playback, two posture animations
- `tests/wardrobe.py`, `tests/test_graph.py` (lines 1-70), `tests/test_web.py` (lines 20-58, 222-235), `tests/test_nfc_input.py` (lines 132-155), `tests/test_robot_output.py` (lines 18-82), `tests/test_robot_app.py` - Why: fixtures and fakes to reuse; `httpx.MockTransport` pattern; tests that pin current payloads
- `docs/reachy-mini-virtual-hats-spec.md` - Why: hats, greetings and acceptance table for the `personas` mode
- `.venv/Lib/site-packages/reachy_mini/media/media_manager.py` (lines 242-261) and `media/camera_base.py` (lines 180-200) - Why: `get_frame_jpeg()` returns JPEG bytes or `None`; it is a one-shot encode "for occasional stills only"

### New Files to Create

- `too_many_hats/voice.py` - `Speaker` protocol, `ElevenLabsSpeaker`, `FallbackSpeaker`, `build_cloud_speaker`, and the `too-many-hats-voice` CLI
- `too_many_hats/vision.py` - `build_vision_model`, `make_classifier`, and the `too-many-hats-vision` CLI
- `too_many_hats/robot/camera_input.py` - `HatSpotter` (pure logic) and `CameraInput` (polling loop)
- `tests/test_voice.py`, `tests/test_vision.py`, `tests/test_camera_input.py`, `tests/test_modes.py`
- `evals/README.md`, `evals/golden_dataset.json` - how to collect images; empty dataset
- `.claude/plans/spikes/camera_frame.py` - ten-line check that the camera returns a JPEG

### Relevant Documentation YOU SHOULD READ THESE BEFORE IMPLEMENTING!

Gathered by a research pass on 2026-12-22. Re-check any detail you depend on.

- [ElevenLabs: convert text to speech](https://elevenlabs.io/docs/api-reference/text-to-speech/convert)
  - `POST https://api.elevenlabs.io/v1/text-to-speech/{voice_id}`, header `xi-api-key`, JSON `{"text", "model_id"}`, query `output_format`
  - Why: the one HTTP call the voice makes
- [ElevenLabs: output formats](https://elevenlabs.io/docs/overview/capabilities/text-to-speech)
  - `wav_22050` returns a real WAV file; 44.1 kHz WAV/PCM needs a Pro plan
  - Why: the robot plays WAV files and `wav_seconds` reads them
- [ElevenLabs: models](https://elevenlabs.io/docs/overview/models)
  - `eleven_flash_v2_5` (fast, cheap), `eleven_v4_turbo` (fast, more expressive), `eleven_v4` (most expressive)
- [ElevenLabs: search voices](https://elevenlabs.io/docs/api-reference/voices/search) - `GET /v2/voices`; Why: the CLI lists the account's voice ids
- [ElevenLabs: default voices retirement](https://elevenlabs.io/docs/help-center/product/voices/my-voices/what-are-default-voices) - Why: do not hardcode stock voice ids
- [ElevenLabs: errors](https://elevenlabs.io/docs/eleven-api/resources/errors) - 401 bad key, 402 out of credits, 404 voice not found, 429 busy
- [Claude vision: limits and costs](https://platform.claude.com/docs/en/build-with-claude/vision#image-limits-and-costs) - tokens ≈ ⌈w/28⌉ × ⌈h/28⌉
- [Claude structured outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs#considerations) - enum-constrained JSON; first call with a new schema is slower
- [LangChain ChatAnthropic](https://docs.langchain.com/oss/python/integrations/chat/anthropic) and [models](https://docs.langchain.com/oss/python/langchain/models)
  - image block `{"type": "image", "base64": ..., "mime_type": "image/jpeg"}`; `with_structured_output(..., method="json_schema")`
  - Why: the classifier is provider-agnostic, like `build_model`
- [OpenAI deprecations](https://developers.openai.com/api/docs/deprecations) - Why: the reason OpenAI voice is out of scope

### Patterns to Follow

**Optional dependency, imported inside the function, with a fix-it message** (`config.py:119-132`):

```python
try:
    from langchain.chat_models import init_chat_model
except ImportError:
    raise RuntimeError('HATS_MODEL is set but langchain is not installed. Run: pip install "too-many-hats[llm]"') from None
```

**Synthesize once, cache by hash, never cache a broken clip** (`robot/speech.py:35-54`): write to `draft-<name>`, read its length, then `draft.replace(path)`, `finally: draft.unlink(missing_ok=True)`.

**Pure tracker + polling loop with injected source** (`robot/nfc_input.py:23-118`): the tracker has no I/O; the loop logs an outage once, restores tracker state when `dispatch` fails, and sleeps on `stop_event.wait`.

**Injected HTTP transport for tests** (`robot/nfc_input.py:121-133`, tested at `tests/test_nfc_input.py:132-155`): `httpx.Client(base_url=..., timeout=..., transport=transport)`.

**Settings**: one frozen dataclass field + one line in `from_env` using `_integer` / `_positive` / `_choice`; a bad value raises `ValueError` naming the variable (`config.py:18-49`).

**Errors never stall a demo**: `make_player` logs and continues per action (`adapters.py:48-61`); the hub logs listener and output failures (`hub.py:137-147`); a model failure falls back to the template (`graph.py:69-77`).

**Naming and style**: snake_case modules, one docstring per public function (ruff `D`), line length 119, strict mypy, `log = logging.getLogger(__name__)`, lazy `%s` logging. Tests are plain functions named as sentences (`test_a_brief_gap_is_debounced`).

---

## DESIGN (decided here; do not reopen during implementation)

### `hats.json` becomes modes

```json
{
  "story": {
    "title": "Too Many Hats",
    "rules": "story",
    "hats": {
      "crown": {"persona": "Executive", "capabilities": ["Strategic planning", "Decision making", "Delegation"], "look": "a gold royal crown"},
      "pirate": {"persona": "Finance Manager", "capabilities": ["Budget management", "Cost control"], "look": "a black pirate hat with a skull and crossbones"},
      "chef": {"persona": "Project Manager", "capabilities": ["Resource allocation", "Deadline management"], "look": "a tall white chef's hat"}
    }
  },
  "personas": {
    "title": "Virtual Hats",
    "rules": "persona",
    "hats": {
      "cowboy": {"persona": "Cowboy", "greeting": "Howdy, partner!", "gesture": "head_tilt", "style": "a warm, laconic cowboy", "look": "a wide-brimmed cowboy hat"},
      "graduation": {"persona": "Graduation Celebration", "greeting": "Congratulations, cohort 11, on completing AI Makerspace's AI Engineering Bootcamp! You did it! Now go build something awesome!", "gesture": "celebrate", "style": "an overjoyed host celebrating AI engineering graduates", "look": "a square graduation cap (mortarboard) with a tassel"},
      "hardhat": {"persona": "Engineer", "greeting": "Let's build something!", "gesture": "nod", "style": "a practical, upbeat engineer", "look": "a construction hard hat"},
      "santa": {"persona": "Santa", "greeting": "Ho, ho, ho!", "gesture": "nod", "style": "a jolly Santa Claus", "look": "a red Santa hat with white trim and a pom-pom"},
      "cap": {"persona": "Default", "greeting": "I'm back to being myself.", "gesture": "upright", "style": "a friendly small robot", "look": "a baseball cap"}
    }
  }
}
```

Rules enforced by `hats.py`:

- Mode names and hat names: a single lowercase word, not in `RESERVED` (which gains `mode`).
- Hat names are unique across all modes (NFC tags, the tags CLI and voice lookup use the bare hat name).
- `rules` is `story` or `persona`. `title` is a non-blank string.
- Every hat: non-blank `persona`. Optional non-blank strings: `look` (what the camera should see), `style`, `voice` (an ElevenLabs voice id).
- `story` hats: `capabilities` as today.
- `persona` hats: non-blank `greeting`; `gesture` is a member of `adapters.POSTURES`.
- The first mode in the file is the default mode.

### Graph

- Session memory gains `mode: str`. The turn input gains `mode_request: str`. `step(graph, thread_id, tag="", question="", mode="")` always sends all three inputs, so a stale request never lingers.
- `build_graph(threshold=3, model=None, modes=MODES, default_mode=None, checkpointer=None)`. `default_mode=None` means the first mode; an unknown name raises `ValueError`.
- A session whose stored `mode` is missing or no longer exists uses the default mode.
- Routing, in order:
  1. `mode_request` set → `select_mode` if it names a mode, else END (state untouched).
  2. `question` → `answer_question`.
  3. no `tag` → `remove_hat` in a `story` mode; END (state untouched) in a `persona` mode, because the persona stays after the hat goes.
  4. tag not in the active mode's hats, or equal to `active_hat` → END.
  5. `story` → `load_persona` (today's chain, unchanged). `persona` → `activate_persona`.
- `select_mode` writes the mode, blanks every memory field, and returns `actions: [("move", "upright")]`.
- `activate_persona` sets `active_hat`, `active_persona`, `capabilities: []`, appends to `hat_history`, increments `switch_count`, leaves `fatigue_level` alone, and returns `[("move", hat["gesture"]), ("say", hat["greeting"])]`. The greeting comes from config and is never model-written.
- `answer_question` in a `persona` mode: no active hat → `"I'm just myself right now. Show me a hat."`; otherwise the template `f"As the {persona}: {greeting}"`, or the model with a new `PERSONA_QUESTION_PROMPT` built from `persona`, `style` and `question`.
- `FINALE` and the `story` chain are untouched.

### Controller and hub

- New event kind `mode_selected` (value: mode name). `Controller.dispatch` plays `step(..., mode=value)["actions"]`.
- `Controller.snapshot()` gains `"mode"` (`state.get("mode") or ""`). Its own `reset` (terminal app) re-selects the current mode on the new thread.
- `hat_removed` message: `"Hat removed."` when `active_hat` is empty afterwards, else `"The persona stays until another hat is shown."`.
- `SessionHub(graph, threshold, default_mode="story")`. `status()` reports `snapshot["mode"] or default_mode`.
- In `SessionHub.dispatch`, `reset` and `mode_selected` share one branch: pick the mode (the event value, or the session's current mode for a reset), `delete_thread`, then `controller.dispatch({"kind": "mode_selected", "value": mode})`. Messages: `"Session cleared."` / `"Mode changed."`. The stand-up action now comes from `select_mode`; delete `RESET_ACTION`.

### Postures and gestures

- `POSTURES` gains `nod` and `celebrate`.
- `POSES: dict[str, tuple[Pose, ...]]`: each posture is one or more keyframes played in order. The four existing postures become one-element tuples with today's numbers.
- `nod`: down 15°, back to upright (about 1 s total). `celebrate`: about 4 s of alternating head rolls (±15°) with antennas swinging between `(-1.0, 1.0)` and `(1.0, -1.0)`, ending on the `upright` keyframe.
- `ReachyOutput.move` runs the existing busy-retry once per keyframe.
- Browser: CSS classes `posture-nod` and `posture-celebrate` with keyframe animations; `app.js` waits `MOVE_MS` except for a small per-posture table (`nod: 1000`, `celebrate: 4000`).

### Voice

- `voice.py` owns `Speaker`: `synthesize(self, text: str, voice: str = "") -> tuple[Path, float]`. `voice` is a hat name ("" when no hat is on). `robot/speech.py` imports the protocol from there; `Pyttsx3Speaker` accepts and ignores `voice`.
- `ElevenLabsSpeaker(api_key, voice_id, *, voices, model_id, directory, timeout, transport=None)`:
  - voice id = `voices.get(voice) or voice_id`; cache file = `sha1(f"{model_id}|{voice_id}|{text}")` + `.wav` under `directory`.
  - one lock per cache key (a dict of locks under a registry lock), so a prewarm and a `say` for the same line make one request, and different lines do not queue behind each other.
  - `POST /v1/text-to-speech/{voice_id}?output_format=wav_22050` with `{"text", "model_id"}`; `raise_for_status()`; draft/replace as in `Pyttsx3Speaker`.
- `FallbackSpeaker(primary, fallback)`: on any exception from `primary`, log one warning with the reason and use `fallback`.
- `build_cloud_speaker(settings, modes) -> Speaker | None`: `None` when `HATS_VOICE=system`; raises `RuntimeError` with a pip hint when `httpx` is missing.
- Robot app: `HATS_SPEECH=off` → no speaker. Otherwise `FallbackSpeaker(cloud, Pyttsx3Speaker())` when a cloud speaker exists, else `Pyttsx3Speaker()`.
- `ReachyOutput(mini, speaker, *, voice=None, ...)`: `voice` is a `Callable[[], str]` returning the active hat; `main.py` passes `lambda: hub.status(session)["active_hat"]`. State is saved before output plays, so this is the hat that is speaking.
- Browser audio, without an open "say anything" endpoint:
  - `Runtime` gets `speaker` and remembers the last 64 results (`event_id → (session_id, active_hat, actions)`) in `publish`.
  - `GET /api/sessions/{sid}/speech/{event_id}/{index}` returns the WAV for that `say` action. 404 for no cloud speaker, unknown event, wrong session, or an index that is not a `say`. 503 when synthesis fails.
  - `/api/hats` gains `"voice": true|false`. With "Speak aloud" ticked and `voice` true, the page plays that URL and falls back to the browser's own speech on any error.
- Prewarm: when a cloud speaker exists, `publish` starts a daemon thread that synthesizes the result's `say` lines, so the clip is usually ready when the move before it ends.
- CLI `too-many-hats-voice`: `voices` (list the account's voice ids and names), `say "<text>" [--hat NAME]` (synthesize, print path and seconds), `warm` (synthesize every greeting and `FINALE` for every hat).

### Camera

- `vision.py` (no SDK import):
  - `build_vision_model(settings)`: `init_chat_model(settings.vision_model, timeout=settings.model_timeout, max_retries=0)`, same error handling as `build_model`. `None` when `HATS_VISION_MODEL` is unset.
  - `make_classifier(model) -> Classify`, where `Classify = Callable[[bytes, Mapping[str, str]], str]` takes JPEG bytes and `{hat name: look}` and returns a hat name or `""`.
  - The call: `model.with_structured_output(schema, method="json_schema")` with a JSON-schema dict whose `hat` property is an enum of the hat names plus `"none"`; one `HumanMessage` with a text block and `{"type": "image", "base64": ..., "mime_type": "image/jpeg"}`. Cache the structured runnable per tuple of hat names.
  - The prompt lists each hat with its `look`, says a photo or drawing of a hat on a phone, tablet or card counts, and says to answer `none` unless exactly one listed hat is clearly shown.
  - The answer is case-folded; anything not in the mapping is `""`. Exceptions propagate to the caller.
- `robot/camera_input.py`:
  - `HatSpotter(confirm=2)`: `update(label) -> InputEvent | None`. `""` clears the streak. A label seen `confirm` times in a row emits `hat_placed` once, exactly when the count reaches `confirm`. It never emits `hat_removed`. `forget()` clears the streak. It does not track the "current hat": the graph already ignores a repeat, and the browser may have changed the hat in between.
  - `CameraInput(fetch_frame, classify, wardrobe, *, stop_event, interval=1.0, confirm=2, sleep=None, clock=time.monotonic)`, where `wardrobe: Callable[[], Mapping[str, str]]` returns the active mode's `{hat: look}`.
  - `run(dispatch)` mirrors `NfcInput.run`: one frame, one classify call, one update per loop, so requests never overlap. No frame, or a classify exception → logged once, streak untouched, retried. A failed `dispatch` puts the streak back to `confirm - 1`.
  - Logging: every classification at DEBUG with its latency; every emitted event at INFO with hat and latency.
- `main.py`: `_start_camera(reachy_mini, stop_event)` next to `_start_nfc`; frame source `reachy_mini.media.get_frame_jpeg`; thread `hats-camera`. The existing reset listener is widened to `reset` and `mode_selected` and calls `forget()` on whichever readers are running.
- CLI `too-many-hats-vision`: `classify <image> [--mode NAME]` and `eval <golden.json>`. The dataset file is `{"mode": "personas", "images": {"images/cowboy-1.jpg": "cowboy", "images/mug.jpg": "none"}}`. `eval` prints each result with latency, then accuracy, false activations and mean/max latency; exit code 1 when accuracy is under 90% or any false activation occurred.

### New settings

| Variable | Default | Meaning |
|---|---|---|
| `HATS_MODE` | first mode in `hats.json` | the mode a new or reset-less session starts in |
| `HATS_VOICE` | `system` | `elevenlabs` for the cloud voice |
| `ELEVENLABS_API_KEY` | unset | required when `HATS_VOICE=elevenlabs` |
| `HATS_VOICE_ID` | unset | default ElevenLabs voice id; required when `HATS_VOICE=elevenlabs` |
| `HATS_VOICE_MODEL` | `eleven_flash_v2_5` | ElevenLabs model id |
| `HATS_VOICE_CACHE` | `.hats_voice` | folder for synthesized clips |
| `HATS_VOICE_TIMEOUT` | `8` | seconds before falling back |
| `HATS_CAMERA` | `off` | `on` to watch for hats with the robot's camera |
| `HATS_VISION_MODEL` | unset | LangChain model id, e.g. `openai:gpt-6-luna`; required when `HATS_CAMERA=on` |
| `HATS_CAMERA_INTERVAL` | `1.0` | seconds between looks |
| `HATS_CAMERA_CONFIRM` | `2` | identical looks in a row before a hat counts |

The API key field uses `field(default=None, repr=False)` so it never lands in a log or a traceback.

---

## IMPLEMENTATION PLAN

### Phase 1: Modes

Wardrobe, graph, controller, hub, API, UI. After this phase both demos run from browser clicks and NFC with the offline voice.

### Phase 2: Voice

**Depends on:** Phase 1 (per-hat voices come from the modes; `Runtime` signature)

Cloud speaker, fallback, cache, robot wiring, browser audio, CLI.

### Phase 3: Camera

**Depends on:** Phase 1 (the wardrobe of the active mode)
**Independent of:** Phase 2 in logic, but both edit `config.py`, `main.py`, `pyproject.toml` and the README, so run them one after the other.

Classifier, spotter, polling adapter, robot wiring, eval CLI.

### Phase 4: Docs and full validation

README, `AGENTS.md`, `.gitignore`, the four gate commands, manual checks.

---

## STEP-BY-STEP TASKS

IMPORTANT: Execute every task in order, top to bottom. Each task is atomic and independently testable.
`PY` below means `.venv/Scripts/python`.

### Phase 1

### 1. UPDATE `too_many_hats/hats.json`

- **IMPLEMENT**: the two-mode file from DESIGN, verbatim.
- **GOTCHA**: `story` must stay first; it is the default mode.
- **VALIDATE**: `PY -c "import json,pathlib; d=json.loads(pathlib.Path('too_many_hats/hats.json').read_text('utf-8')); print(list(d), [len(m['hats']) for m in d.values()])"` prints `['story', 'personas'] [3, 5]`
- **SATISFIES**: AC 1, 2

### 2. UPDATE `too_many_hats/adapters.py` and `too_many_hats/hats.py`

- **IMPLEMENT**: add `nod`, `celebrate` to `POSTURES`. In `hats.py`: `RULES = ("story", "persona")`; add `"mode"` to `RESERVED`; frozen dataclass `Mode(name, title, rules, hats)`; `Modes = dict[str, Mode]`; `validate_hats(hats, rules="story")` extended per DESIGN; `validate_modes(data) -> Modes` (names, rules, title, per-mode hats, cross-mode uniqueness); `load_modes(path=None) -> Modes`; `all_hats(modes) -> Hats`. Remove `load_hats`.
- **PATTERN**: `hats.py:18-48`; every error names the mode and the hat: `mode 'personas': hat 'santa': greeting must be a non-blank string`.
- **IMPORTS**: `from too_many_hats.adapters import POSTURES` (no cycle: `adapters` imports only `keyword_simulator`).
- **GOTCHA**: update the module docstring, which says it "knows nothing about the graph or the robot"; it now knows the posture names.
- **VALIDATE**: `PY -m pytest tests/test_hats.py -q --no-cov` (after updating that file in task 8; until then `PY -c "from too_many_hats.hats import load_modes; print({k: v.rules for k, v in load_modes().items()})"`)
- **SATISFIES**: AC 1, 12

### 3. UPDATE `too_many_hats/graph.py`

- **IMPLEMENT**: everything under DESIGN → Graph. Replace `HATS = load_hats()` with `MODES = load_modes()`. Add `PERSONA_QUESTION_PROMPT`. Add nodes `select_mode`, `activate_persona`; add edges from both to END.
- **PATTERN**: node functions as closures inside `build_graph` (`graph.py:89-142`); `generate(prompt, values, fallback)` for the model path.
- **GOTCHA**: do not add a node that returns an empty update for the persona-mode removal; route it to END. Do not touch the `story` chain or `FINALE`.
- **GOTCHA**: `INTRO_PROMPT` is filled with `{**state, ...}`; the new `mode` key in state is harmless there.
- **VALIDATE**: `PY -m mypy` and `PY -c "from too_many_hats.graph import build_graph, step; g=build_graph(); s=step(g,'t',mode='personas'); print(s['mode'], s['actions']); print(step(g,'t',tag='santa')['actions'])"` prints the upright move, then the nod and `Ho, ho, ho!`
- **SATISFIES**: AC 1, 2, 3, 4, 5

### 4. UPDATE `too_many_hats/controller.py` and `too_many_hats/keyword_simulator.py`

- **IMPLEMENT**: `mode_selected` kind, `snapshot()["mode"]`, mode-preserving `reset`, the two `hat_removed` messages. In the simulator add `mode <name>` → `{"kind": "mode_selected", "value": name}`, and make the set of valid hat keywords all hats of all modes.
- **PATTERN**: `controller.py:23-38`; the simulator's existing `ask <question>` parsing.
- **VALIDATE**: `PY -m pytest tests/test_simulator.py tests/test_cli.py -q --no-cov`
- **SATISFIES**: AC 1, 4

### 5. UPDATE `too_many_hats/hub.py`

- **IMPLEMENT**: `default_mode` argument, `status()["mode"]`, the shared `reset` / `mode_selected` branch, remove `RESET_ACTION`.
- **GOTCHA**: read the current mode *before* `delete_thread`. Keep everything inside the session lock exactly as today.
- **VALIDATE**: `PY -m pytest tests/test_hub.py -q --no-cov`
- **SATISFIES**: AC 1, 6

### 6. UPDATE `too_many_hats/config.py`, `web/schemas.py`, `web/app.py`, `cli.py`, `main.py`, `robot/tags.py`

- **IMPLEMENT**:
  - `Settings.mode: str | None = None`; `HATS_MODE` validated in `from_env` against `load_modes()` (imported inside the function, like `INPUTS`).
  - `EventIn.kind` adds `"mode_selected"`; `StatusOut.mode: str`; `HatOut` becomes `persona`, `capabilities: list[str] = []`, `greeting: str = ""`; new `ModeOut(title, rules, hats)`; `HatsOut` replaces `hats` with `modes: dict[str, ModeOut]` and adds `default_mode: str` (and `voice: bool = False`, used in Phase 2).
  - `Runtime(settings, *, model=None, modes=MODES)`, `runtime.modes`, `build_graph(..., modes=, default_mode=settings.mode)`, `SessionHub(graph, threshold, default_mode=...)`.
  - `post_event`: `mode_selected` → 422 `Unknown mode: ...` unless the value is a mode; `hat_placed` → 422 `Unknown hat: ...` unless the hat is in the session's current mode.
  - `create_app(..., modes=MODES)`; the rehearsal keyboard gets `all_hats(modes)`.
  - `main.py`: `NfcInput(all_hats(self.runtime.modes), ...)`. `robot/tags.py` and `cli.py`: take hat names from `all_hats(MODES)`.
- **PATTERN**: `web/app.py:156-168` for validation; `config.py:96-111`.
- **GOTCHA**: `tests/test_robot_app.py` only runs with the `robot` extra, which is installed in this `.venv`; run it.
- **VALIDATE**: `PY -m mypy` then `PY -c "from fastapi.testclient import TestClient; from too_many_hats.web.app import create_app; from too_many_hats.config import Settings; c=TestClient(create_app(Settings(db_path=':memory:'))); c.__enter__(); print(c.post('/api/sessions/a/events', json={'kind':'mode_selected','value':'personas'}).json()['status']['mode'])"` prints `personas`
- **SATISFIES**: AC 1, 6

### 7. UPDATE `too_many_hats/robot/poses.py`, `robot/reachy_output.py`, `static/*`

- **IMPLEMENT**:
  - `POSES` as keyframe tuples with `nod` and `celebrate`; `ReachyOutput.move` loops the keyframes.
  - `index.html`: a labelled `<select id="mode">` above the hat buttons; wrap the Fatigue and Responsibilities blocks in `<div id="story-panel">`.
  - `app.js`: keep `wardrobe.modes`; `renderMode(name)` rebuilds the hat buttons, sets the select, hides `story-panel` and the Remove button when `rules === "persona"`; call it from `renderStatus` when `status.mode` changes; `change` on the select sends `mode_selected`; per-posture wait table; clear the bubble on `mode_selected` as on `reset`.
  - `style.css`: `posture-nod`, `posture-celebrate` animations on the head and antennas.
- **PATTERN**: button creation at `app.js:212-221`; posture classes in `style.css`.
- **GOTCHA**: `textContent` only, no external assets, no `innerHTML` (`tests/test_web.py:222`). `<option>` elements are built with `document.createElement`.
- **GOTCHA**: the busy-retry must apply to each keyframe; a skipped keyframe must not abort the rest.
- **VALIDATE**: `PY -m pytest tests/test_robot_output.py -q --no-cov` (after task 8), then manual check in Level 4.
- **SATISFIES**: AC 2, 6, 12

### 8. UPDATE tests for Phase 1; CREATE `tests/test_modes.py`

- **IMPLEMENT**:
  - `tests/wardrobe.py`: keep `TEST_HATS`; add `TEST_MODES = {"story": Mode(...TEST_HATS), "personas": Mode(... two hats: "santa" with gesture "nod", "cap" with gesture "upright")}`.
  - Mechanical: `hats=TEST_HATS` → `modes=TEST_MODES` in every test; `EMPTY` in `test_web.py` gains `"mode": "story"`; `test_hats_lists_the_wardrobe` asserts the new payload; `test_robot_output.py` asserts one `goto_target` per keyframe and that `set(POSES) == set(POSTURES)`.
  - `test_hats.py`: mode-level validation cases (bad rules, duplicate hat across modes, persona hat without greeting, unknown gesture, reserved `mode`), parametrized like the existing `test_invalid_hat_is_named`.
  - `test_modes.py`: the spec's acceptance rows through the graph and the hub: supported hat activates the persona; graduation plays `celebrate` then the congratulation; same hat twice is one activation; removal keeps the persona; a different hat switches; a `story` hat in `personas` mode changes nothing; question reflects the persona (template and fake model); `mode_selected` blanks memory and stands the robot up; reset keeps the mode; a restart on `:memory:` starts in the default mode; `HATS_MODE` picks the default; unknown mode → 422; a hat from the other mode → 422; every gesture in the packaged file is in `POSTURES`; `story` mode output is byte-for-byte what it was (reuse the finale assertions).
- **PATTERN**: `tests/test_graph.py:31-70`, `tests/test_hub.py`, `tests/test_web.py:36-58`.
- **VALIDATE**: `PY -m pytest -q`
- **SATISFIES**: AC 1-6, 12, 13

### Phase 2

### 9. CREATE `too_many_hats/voice.py`; UPDATE `robot/speech.py`, `config.py`, `pyproject.toml`

- **IMPLEMENT**: `Speaker`, `wav_seconds` (move it here; re-export from `robot/speech.py`), `ElevenLabsSpeaker`, `FallbackSpeaker`, `build_cloud_speaker`, per DESIGN → Voice. Settings from the table, with the two "required when" checks raising `ValueError` naming the variable. `pyproject.toml`: extra `voice = ["httpx>=0.29,<1"]`; script `too-many-hats-voice = "too_many_hats.voice:main"`.
- **PATTERN**: `robot/speech.py:35-54` (cache and draft), `robot/nfc_input.py:121-133` (lazy `httpx`, injected transport), `config.py:119-132` (missing-package message).
- **IMPORTS**: `httpx` inside functions only.
- **GOTCHA**: `output_format` is a query parameter, not a body field. Do not hardcode any voice id.
- **GOTCHA**: the response body is the WAV file; validate it with `wav_seconds(draft)` before `replace`, so an HTML error page is never cached.
- **VALIDATE**: `PY -m pytest tests/test_voice.py tests/test_config.py -q --no-cov`
- **SATISFIES**: AC 7, 8

### 10. UPDATE `robot/reachy_output.py`, `main.py`, `web/app.py`, `static/app.js`

- **IMPLEMENT**: `ReachyOutput(..., voice=None)` and `speaker.synthesize(text, self._voice())`; speaker composition in `main.py`; `Runtime(..., speaker=None)` with the 64-entry memory, the prewarm thread and the speech route; `"voice"` in `/api/hats`; `web.main()` and `TooManyHats.__init__` call `build_cloud_speaker`; `app.js` plays the clip URL when `app.voice` and "Speak aloud" are both on, falling back to `speechSynthesis`.
- **PATTERN**: `web/app.py:98-107` (`publish`), `app.js:96-109` (`speak` with a timeout guard: keep the guard for `Audio` too).
- **GOTCHA**: the speech route is a plain `def` so FastAPI runs the blocking synthesis in its thread pool. Return `FileResponse(path, media_type="audio/wav")`.
- **GOTCHA**: `perform(action)` needs the result's `event_id` and the action's index; pass them from `play`.
- **GOTCHA**: `tests/test_robot_output.py:46-55` `FakeSpeaker.synthesize(text)` must accept the `voice` argument.
- **VALIDATE**: `PY -m pytest tests/test_web.py tests/test_robot_output.py tests/test_robot_app.py -q --no-cov`
- **SATISFIES**: AC 7, 8, 9

### 11. ADD the `too-many-hats-voice` CLI in `voice.py`; CREATE `tests/test_voice.py`

- **IMPLEMENT**: `voices`, `say`, `warm` per DESIGN. Tests with `httpx.MockTransport` returning a tiny WAV built with `wave`: request URL, header, query and body; second call for the same line makes no request; a different hat uses its own voice id; 401/402/429 raise; a non-WAV body is not cached; `FallbackSpeaker` falls back and logs once; `build_cloud_speaker` returns `None` for `system`; two threads asking for one line make one request; the CLI subcommands; the speech route's 200/404/503 cases; prewarm leaves the clip in the cache.
- **PATTERN**: `robot/tags.py` and `tests/test_tags.py` for CLI shape and tests; exit code 2 with a one-line message on bad configuration.
- **VALIDATE**: `PY -m pytest tests/test_voice.py -q --no-cov`
- **SATISFIES**: AC 7, 8, 9

### Phase 3

### 12. CREATE `.claude/plans/spikes/camera_frame.py` and run it if a daemon is up

- **IMPLEMENT**: connect with `ReachyMini()`, call `mini.media.get_frame_jpeg()` five times one second apart, print the byte length and the time each call took, write the last frame to a temp file. No motion commands.
- **GOTCHA**: never start a daemon to run this. If `curl -s http://127.0.0.1:8000/api/daemon/status` fails, skip the run, say so in the hand-back, and leave it on the manual checklist.
- **VALIDATE**: `PY .claude/plans/spikes/camera_frame.py` prints five non-zero sizes (only with a daemon running)
- **SATISFIES**: AC 10 (de-risks it)

### 13. CREATE `too_many_hats/vision.py`; UPDATE `config.py`, `pyproject.toml`

- **IMPLEMENT**: `build_vision_model`, `make_classifier`, the settings from the table (`HATS_CAMERA=on` without `HATS_VISION_MODEL` raises `ValueError`), script `too-many-hats-vision = "too_many_hats.vision:main"`, CLI `classify` and `eval`.
- **PATTERN**: `config.py:119-132`.
- **IMPORTS**: `langchain_core.messages.HumanMessage` (already a dependency through `langgraph`); `base64` from the standard library.
- **GOTCHA**: pass `method="json_schema"` explicitly; the default (forced tool call) is reported to fail on some current Claude models. The schema dict needs a top-level `title` and `description`.
- **GOTCHA**: do not pass sampling parameters (`temperature` and friends).
- **VALIDATE**: `PY -m pytest tests/test_vision.py -q --no-cov`
- **SATISFIES**: AC 10, 11

### 14. CREATE `too_many_hats/robot/camera_input.py`; UPDATE `main.py`

- **IMPLEMENT**: `HatSpotter`, `CameraInput`, `_start_camera`, the widened reset listener, per DESIGN → Camera. `TooManyHats.__init__` builds the vision model so `main()` exits 2 on a bad configuration.
- **PATTERN**: `robot/nfc_input.py:23-118`, `main.py:56-83`.
- **GOTCHA**: `camera_input.py` must not import `reachy_mini`; it receives `fetch_frame`.
- **GOTCHA**: when `HATS_CAMERA=on` but the first frames are `None` (no camera in the mock simulator), log one warning and keep polling; do not exit.
- **VALIDATE**: `PY -m pytest tests/test_camera_input.py tests/test_robot_app.py -q --no-cov`
- **SATISFIES**: AC 10, 11

### 15. CREATE `tests/test_vision.py`, `tests/test_camera_input.py`, `evals/README.md`, `evals/golden_dataset.json`

- **IMPLEMENT**:
  - Vision: a fake model class with `with_structured_output(schema, method=...)` returning a `RunnableLambda`; assert the enum is the hat names plus `none`, the image block shape, case-folding, `none`/unknown → `""`, the runnable is reused per hat set, an exception propagates; `eval` on a temp dataset with a fake classifier gives the right accuracy, false-activation count and exit code.
  - Camera: spotter cases (one look is not enough; two are; a held picture fires once; a gap restarts the count; a different hat needs its own two looks; `forget` re-arms); loop cases mirroring `tests/test_nfc_input.py:100-199` (no frame, classifier outage logged once, failed dispatch retried, stop event ends the loop, wardrobe follows the session's mode); one end-to-end test through a real `SessionHub` in `personas` mode with scripted labels.
  - Robot app: with `HATS_CAMERA=on` and a fake classifier and a `FakeMedia.get_frame_jpeg`, the session's hat changes and the robot moves; a browser reset re-arms the spotter.
  - `evals/`: README explaining the 15 / 5 / 5 image split and the command; dataset file with `"images": {}`.
- **VALIDATE**: `PY -m pytest -q`
- **SATISFIES**: AC 10, 11, 13

### Phase 4

### 16. UPDATE `README.md`, `AGENTS.md`, `.gitignore`

- **IMPLEMENT**:
  - README: modes (table of both, how to switch, how to add a mode or a hat), voice (keys, picking voice ids with `too-many-hats-voice voices`, `warm` before a demo, cost note, `setx` for the dashboard tile), camera (enable, tune, eval), the settings table rows, the API changes, layout tree, a "show him a hat" checklist beside the NFC one.
  - `AGENTS.md`: "`hats.json` is the only place hats **and modes** are defined"; `POSES` are keyframes; new rules: detectors are input adapters that receive their frame source and classifier; a cloud voice or vision failure must never stall or crash a demo; greetings and the finale are never model-written.
  - `.gitignore`: `.hats_voice/`.
- **VALIDATE**: `PYTHONUTF8=1 .venv/Scripts/reachy-mini-app-assistant check .`
- **SATISFIES**: AC 14

### 17. Run the full gate

- **VALIDATE**: the four commands under VALIDATION COMMANDS, Level 1 and 2.
- **SATISFIES**: AC 13

---

## TESTING STRATEGY

### Unit Tests

pytest, plain functions, fakes instead of mocks, no network and no robot. Reuse `RecordingOutput`, `ScriptedInput`, `FakeMini`, `FakeSpeaker`, `httpx.MockTransport`, `FakeListChatModel`. New code must keep the suite at or above the 90% coverage gate; `main.py` is excluded from coverage but is exercised by `tests/test_robot_app.py`.

### Integration Tests

- Hub level: scripted events through a real graph and `SessionHub` for both modes.
- HTTP level: `TestClient` for the mode event, the 422 cases, the `/api/hats` payload and the speech route.
- Robot app level: `TooManyHats.run` in a thread with fake robot, fake classifier and fake frames.

### Edge Cases

- A hat from another mode arrives by NFC or camera: ignored, state untouched.
- Mode switch while a hat is on the NFC reader: the reader is re-armed and the hat is offered to the new mode (and ignored if it does not belong).
- A SQLite session whose stored mode was deleted from `hats.json`: falls back to the default mode.
- `HATS_THRESHOLD=1` in `story` mode still behaves as before.
- ElevenLabs returns 200 with a non-WAV body; times out; returns 402 mid-demo.
- Two browsers and the robot ask for the same uncached line at once.
- The speech route is asked for an event older than the 64 remembered ones.
- Camera returns `None` forever; classifier answers a hat name in different capitalisation; classifier answers a name that is not in the list.
- The same picture is held for a minute; the picture is removed; a second hat is shown before the first is confirmed.

---

## VALIDATION COMMANDS

### Level 1: Syntax & Style

```bash
.venv/Scripts/python -m ruff check .
.venv/Scripts/python -m ruff format --check .
.venv/Scripts/python -m mypy
```

### Level 2: Unit Tests

```bash
.venv/Scripts/python -m pytest -q
```

### Level 3: Integration Tests

```bash
PYTHONUTF8=1 .venv/Scripts/reachy-mini-app-assistant check .
```

Only if a mock simulator daemon is already running (never start a second daemon): `HATS_SIM_PORT=8011 .venv/Scripts/python -m pytest -m sim -q --no-cov`

### Level 4: Manual Validation

Browser only:

1. `HATS_DB=:memory: too-many-hats-web`, open http://127.0.0.1:8765. The mode select shows both modes; `story` plays exactly as before.
2. Switch to Virtual Hats: five hat buttons, no fatigue panel. Click each hat: gesture, then greeting. Click `graduation`: the celebration animation, then the congratulation.
3. Click the same hat twice: one activation. Ask a question: the answer is in persona. Reset: still in Virtual Hats.

Voice (needs `ELEVENLABS_API_KEY` and a voice id; costs credits):

4. `too-many-hats-voice voices`, then `HATS_VOICE=elevenlabs HATS_VOICE_ID=<id> too-many-hats-voice say "Howdy, partner!"` prints a path and a length.
5. Start the web app with the same variables, tick "Speak aloud", click a hat: the ElevenLabs voice plays. Unset the key's validity (use a wrong key): the browser falls back to its own voice and the server logs one warning.

Robot (the user runs this; never from an automated check):

6. `HATS_CAMERA=on HATS_VISION_MODEL=openai:gpt-6-luna HATS_VOICE=elevenlabs ... too-many-hats-robot`, switch to Virtual Hats, hold up a picture of each hat: the persona activates within about three seconds; holding it does not repeat; an unrelated object does nothing; removing the picture keeps the persona.
7. `too-many-hats-vision eval evals/golden_dataset.json` once the images exist.

### Level 5: Additional Validation (Optional)

The `agent-browser` skill can drive steps 1-3 and capture screenshots.

---

## ACCEPTANCE CRITERIA

- [ ] 1. Two modes exist, defined only in `hats.json`; the browser lists them and switching one clears the session, stands the robot up and is seen by every open browser on that session.
- [ ] 2. In `personas` mode each of the five hats activates its persona with its configured gesture and greeting; the graduation cap plays `celebrate` and the AIE11 congratulation.
- [ ] 3. Showing the active hat again changes nothing; a different hat switches persona.
- [ ] 4. Removing the hat in `personas` mode keeps the persona; in `story` mode it behaves as today.
- [ ] 5. A typed question is answered in the active persona, by the model when configured and by a template otherwise.
- [ ] 6. Reset keeps the mode; a restart of the robot app starts in the default mode with no persona; `HATS_MODE` chooses the default.
- [ ] 7. With `HATS_VOICE=elevenlabs` the robot speaks with the ElevenLabs voice, using a hat's own voice id when it has one.
- [ ] 8. A repeated line makes no second request; any provider failure falls back to the offline voice with one warning and no skipped actions.
- [ ] 9. The browser plays the same cloud clip when "Speak aloud" is on, and there is no endpoint that synthesizes arbitrary text.
- [ ] 10. With `HATS_CAMERA=on`, a supported hat shown to the camera activates it after `HATS_CAMERA_CONFIRM` consistent looks, through `SessionHub.dispatch`, in either mode; recognition requests never overlap.
- [ ] 11. Unknown or ambiguous images, camera gaps and classifier errors change nothing and never stop the app; detections, latency and transitions are logged.
- [ ] 12. Every posture the graph can emit, including configured gestures, is in `POSTURES` and has keyframes in `robot/poses.py`; tests enforce it.
- [ ] 13. `ruff check`, `ruff format --check`, `mypy` and `pytest` (90% coverage) pass with and without the `robot` extra; `story` mode output is unchanged.
- [ ] 14. README and `AGENTS.md` describe modes, voice, camera and the new settings; `reachy-mini-app-assistant check .` passes.

---

## COMPLETION CHECKLIST

- [ ] All tasks completed in order
- [ ] Each task validation passed immediately
- [ ] All validation commands executed successfully
- [ ] Full test suite passes (unit + integration)
- [ ] No linting or type checking errors
- [ ] Manual testing confirms feature works
- [ ] Acceptance criteria all met
- [ ] Code reviewed for quality and maintainability

---

## OPEN QUESTIONS / ASSUMPTIONS

The user answered one of six clarifying questions ("2: I need to be able to show him a hat, do the work here"). The rest are defaults the user was told would apply:

- Assumed — the modes are exactly `story` and `personas` (the spec's five hats), confirm before execution.
- Assumed — mode is chosen in the browser at runtime, with `HATS_MODE` for the startup default, confirm before execution.
- Assumed — ElevenLabs is the voice provider. OpenAI voice was offered as a second provider and is now dropped because of the reported 2027-01-06 shutdown, confirm before execution.
- Assumed — the cloud voice plays in the browser as well as on the robot, confirm before execution.
- Assumed — the user has an ElevenLabs API key and an API key for the vision model's provider. Chat subscriptions do not provide these; the research found Claude Max/Team plans include some API credits and Pro is not mentioned.

Unverified facts the plan leans on:

- The robot's camera returns frames through `reachy_mini.media.get_frame_jpeg()` on this Windows + Reachy Mini Lite setup, and does so about once a second without trouble. The SDK calls it "for occasional stills only". Task 12 checks it.
- Whether the mock simulator has a camera at all. The camera adapter tolerates none.
- Which ElevenLabs voices a free-tier key can use after the stock voices retire on 2026-12-31 (Voice Library voices are reported as blocked on the free tier).
- That `with_structured_output(<JSON-schema dict>, method="json_schema")` behaves the same for `anthropic:` and `openai:` model ids. The first real `too-many-hats-vision classify` call proves it.
- End-to-end latency. The spec's "under three seconds" target is two looks one second apart plus two model calls; it may need `HATS_CAMERA_INTERVAL` lowered or a smaller image.

Questions that would change the plan:

- Should the hats in `personas` mode also be shown as a row of pictures the presenter can hold up (printable cards)? Not planned.
- Should the camera be switchable from the browser during a demo, to stop paying for looks while talking? Not planned; it is an environment variable.

## NOTES (open canvas)

**Why one graph with the mode in session state, not a graph per mode.** A per-mode graph needs somewhere outside the checkpoint to remember which mode a session is in; a restart on SQLite would then disagree with the stored memory. One graph keeps the mode in the same checkpoint as everything else, and a mode switch becomes an ordinary event that every listener and the robot hear through `SessionHub.dispatch`.

**Why gestures are postures, not a new action kind.** `("say" | "move" | "pause", value)` is a rule in `AGENTS.md` and three players implement it. A `celebrate` posture with keyframes needs no new kind, and the "every posture has a pose" test keeps covering it.

**Why the voice follows the hat through a callable, not through the action.** A `("say", text)` action has no room for a voice without changing its shape everywhere. The hub saves state before it plays output, so "the active hat right now" is the speaker.

**Why no open speech endpoint.** `POST text → audio` on a server with no authentication is a way to spend someone's ElevenLabs credits. Serving only lines the server itself produced closes that.

**Why the camera never removes a hat.** The spec keeps the persona after the picture goes away, and in `story` mode a removal that depends on a model noticing an absence would be flaky. Removal stays with the browser button and the NFC reader.

**Cost and rate.** One look per second at camera resolution is roughly 1,200 image tokens per call. At the reported Haiku 5.5 price that is well under a dollar an hour, but it runs whenever the app runs with `HATS_CAMERA=on`. If it matters, raise `HATS_CAMERA_INTERVAL`. Resizing frames would need Pillow or OpenCV, neither of which is installed; add one only if latency demands it.

**Vision latency.** The research notes Haiku 5.5 thinks by default at medium effort. If looks are slow, pass a lower effort through `init_chat_model` keyword arguments for Anthropic ids; that is provider-specific, so it is left out of the first cut.

**OpenAI voice.** Reported on the deprecations page: `tts-1`, `tts-1-hd` and `gpt-4o-mini-tts` shut down 2027-01-06 and the named replacement needs the Realtime API. A Realtime-based `Speaker` is possible later behind the same protocol.

**Dashboard tile and keys.** The dashboard starts the app, so variables set in a terminal are not visible to it. On Windows use `setx ELEVENLABS_API_KEY ...` (user-level) and restart Reachy Mini Control.

**Confidence**: 7/10 for one-pass success. Phase 1 is the largest diff but is fully testable offline. The risk sits in Phase 3's two unverified seams (camera frames on this hardware, structured output through LangChain), both of which only a live run can settle.

## EXECUTION SLICES

Run this plan as three separate implementation passes, each on its own branch and PR. Do not start a slice
until its gate has passed.

| Slice | Tasks | Acceptance criteria | Gate before starting |
|---|---|---|---|
| A. Modes | 1-8, plus the modes parts of 16, then 17 | 1-6, 12, 13, 14 | none; fully testable offline |
| B. Voice | 9-11, plus the voice parts of 16, then 17 | 7-9, 13, 14 | Slice A merged; `.claude/plans/spikes/elevenlabs_voice.py` returns a WAV with the user's key and chosen voice id |
| C. Camera | 13-15, plus the camera parts of 16, then 17 | 10, 11, 13, 14 | Slice A merged; `spikes/camera_frame.py` returns frames on the real robot; `spikes/vision_classify.py` names the right hat on a frame from that camera |

Task 12 is replaced by the gate for slice C (the spike script already exists).

If a spike fails, stop and amend the slice before implementing it:

- No WAV from ElevenLabs on the user's plan: request `mp3_44100_128` or `pcm_22050` and convert, or change plan tier.
- No camera frame: try `mini.media.get_frame()` (raw array) or a different media backend; the adapter's `fetch_frame` argument absorbs the change.
- Structured output fails through LangChain: build a pydantic model instead of the schema dict, or call the provider's HTTP API directly with `httpx`.
- Looks slower than ~1.5 s: lower the model's effort, or add Pillow to the `robot` extra and send a 512-pixel frame.

## AMENDMENTS

- 2026-12-22 — the user confirmed every "Assumed" default in OPEN QUESTIONS (two modes, browser mode selector, ElevenLabs only, browser audio, typed questions, user collects eval images).
- 2026-12-22 — slice A implemented on branch `feature/demo-modes` (tasks 1-8 and the modes parts of 16-17). Differences from the design: `Controller.dispatch` returns "Mode changed." / "Unknown mode. State unchanged." itself; the browser `celebrate` wait is 3400 ms; `hats.py` kept `validate_hats(hats, rules)` as the per-mode check.
- 2026-12-22 — the user asked for a `.env` file: `config.load_env_file` added (stdlib, called by `Settings.from_env` for the real environment), with `.env.example`; the "no `.env` loader" non-goal and the `setx` note no longer apply. Slices B and C read their keys the same way.
- 2026-12-22 — the user has an OpenAI key, not an Anthropic one: the vision model and `HATS_MODEL` default examples become `openai:gpt-6-luna` (id read from OpenAI's models page; structured output on it is unconfirmed until `spikes/vision_classify.py` runs). `langchain-openai` added to the `llm` extra. Voice stays ElevenLabs: the OpenAI key does not change the speech-endpoint shutdown.
- 2026-12-22 — the user asked to remove Anthropic: `langchain-anthropic` dropped from the `llm` extra, every example and default now uses `openai:gpt-6-luna`. The Claude-specific notes above (structured-output links, forced tool choice, Haiku effort, Haiku pricing) are background only; slice C targets OpenAI and still calls the model through LangChain, so another provider remains a config change plus its package.
- 2026-12-22 — spike results with the user's keys. **Voice gate passed**: ElevenLabs returned a real WAV (`wav_22050`, 22050 Hz mono) for voice id `6WwXjDDEMyNmFG95zycZ`; on a reused `httpx.Client` a short line took 0.25-0.45 s with `eleven_flash_v2_5` and `eleven_v4_turbo` (6.8 s on a cold first connection, so slice B must keep one client open and prewarm). The key is restricted: it lacks `voices_read`, `user_read` and `models_read`, so `too-many-hats-voice voices` must report a missing permission clearly instead of failing. **Vision call passed**: `openai:gpt-6-luna` through LangChain with the JSON-schema dict and `method="json_schema"` returned the right enum value for 4 of 4 hat or no-hat photos and `none` for an old Santa drawing; 1.3-2.3 s per look. Two confirming looks therefore take about 3-4 s, over the spec's 3 s target: slice C should try a smaller frame or `HATS_CAMERA_CONFIRM=1` with a stricter prompt. Still open for slice C: the camera frame check on the real robot.
- 2026-12-22 — **camera gate passed** on the real robot (Reachy Mini Control daemon, `arducam`): `mini.media.get_frame_jpeg()` returned a 1280x720 JPEG of about 35 KB in under 0.03 s, five times out of five, and `gpt-6-luna` classified that frame (`none`, 2.2 s). The frame was very dark in a dim room: slice C's README section must say the hat picture needs light (a lit phone screen should do). Slice A committed as `90c51ab`; slice B started on `feature/voice`. The ElevenLabs key now has `voices_read`; the account has a custom voice "Middle age Reachy" (`kcJiYRY4zY0LjKWYHf4r`).
- 2026-12-22 — slice B implemented on branch `feature/voice` (tasks 9-11 and the voice parts of 16-17), checked against the real ElevenLabs API (`voices`, `warm`, and a clip fetched through the web app). Differences from the design: `FallbackSpeaker` skips the cloud voice for 30 s after a failure instead of retrying on every line; the speaker keeps one `httpx.Client` open; `fixed_lines` warms the finale once per story hat so per-hat voices are covered; `ElevenLabsSpeaker.list_voices` backs the `voices` command. Not verified: audible playback in a browser (the automated browser cannot hear, and its clicks did not count as a user gesture) and the voice through the robot's speaker.
- 2026-12-22 — after hearing the robot, the user asked for a different character per hat and for OpenAI's voice, needed for a one-to-two-week demo. Added `OpenAISpeaker` (`gpt-4o-mini-tts`, per-hat `openai_voice` and `delivery` in `hats.json`, `HATS_VOICE=openai`), reversing the earlier "no OpenAI voice" non-goal with the 2027-01-06 shutdown documented in the README; ElevenLabs stays as the alternative. OpenAI's WAV reply carries a placeholder length, so raw `pcm` is requested and wrapped locally. Fixed a bug found on the robot: clips were handed to the SDK's player by relative path and failed silently; the cache folder is now resolved to an absolute path. Added drawings for the five persona hats.
- 2026-12-22 — the user asked for stronger personalities and more motion. Added: seven signature gestures (`regal`, `swagger`, `flourish`, `tip_hat`, `inspect`, `belly_laugh`, `perk_up`) with head yaw and lift in `Pose`; an optional `gesture`, `intro` and `style` on story hats (the gesture plays before the fatigue posture, the intro is used verbatim, so the packaged story's lines changed by request); longer greetings; the SDK's audio-reactive head wobble while speaking; `HATS_MODEL=openai:gpt-6-luna` in the user's `.env` for in-character answers (about 2 s). None of the new motion has been seen on the real robot yet.
- 2026-12-22 — change of direction for showing the robot a hat. The user pointed out that Reachy Mini's own conversation app already has personalities. Reading its source (1.3.1) showed 16 built-in personalities, NFC tags carrying `hf_<name>` that switch them, and a local JSON-RPC WebSocket (`ws://127.0.0.1:7860/rpc`) with `personalities.list` / `apply` / `save`. Verified live: `personalities.apply` works from a second process, and the camera can be read while the app runs. Built instead of slice C's original wiring: `vision.py` (classifier), `robot/camera_input.py` (`HatSpotter`, `CameraInput`, as designed), `personas.py` (RPC client, `cast`, `PersonaSwitcher`) and the `too-many-hats-spotter` command in `main.py`, which maps hats to the app's personalities and creates `hat_<name>` personalities for hats without a match. Ran live for 30 s: four personalities created, looks classified in 1.4-5.2 s each (slower and more variable than the spike with fewer hats). Not done: `CameraInput` is not yet wired into `too-many-hats-robot` itself (the `HATS_CAMERA` setting from the design does not exist), no eval CLI, and no real hat has been shown to the camera yet.
- 2026-12-22 — the user chose talking with the robot in each hat's character as the demo. Added Hat Talk (`too_many_hats/talk/app.py`, tile `too_many_hats_talk`, command `too-many-hats-talk`): it runs the conversation app in-process the way `karen_whisperer` does and starts `personas.watch_hats` beside it. The hat watcher logic moved into `personas.watch_hats` and is shared with `too-many-hats-spotter`. New `talk` extra installs `reachy_mini_conversation_app` v1.3.1 and pins `openai==2.28.0` (the conversation app's exact pin; `langchain-openai` 1.8.11 declares `>=2.45` but recognition and answers were re-verified on 2.28.0). Not yet run on the robot: whether the conversation starts from a fresh settings folder with the cached Hugging Face login, and whether the watcher and the conversation app can share `get_frame_jpeg` on one connection.
- 2026-12-22 — split execution into three gated slices (modes, voice, camera) and added spike scripts for the three unverified seams, to raise one-pass confidence. Task 12 became the slice C gate.
