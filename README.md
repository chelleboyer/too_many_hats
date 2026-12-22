---
title: Too Many Hats
emoji: 🎩
colorFrom: green
colorTo: yellow
sdk: static
pinned: false
short_description: Reachy Mini wears three hats and learns what Todd feels like
tags:
 - reachy_mini
 - reachy_mini_python_app
---

# Too Many Hats

Reachy Mini wears three hats, accumulates three jobs, and learns what Todd feels like.

One codebase runs three ways:

| Mode | Start | Hats come from | Output goes to |
|---|---|---|---|
| Browser only | `too-many-hats-web` | browser clicks | a drawn robot in the browser |
| Simulated robot | `reachy-mini-daemon --mockup-sim` (or `--sim`), then `too-many-hats-robot` | browser clicks (the daemon turns NFC off in simulation) | simulated Reachy + browser mirror |
| Real robot | Reachy Mini Control (the daemon), then `too-many-hats-robot` or the dashboard tile | real hats on the NFC reader, and browser clicks | real Reachy + browser mirror |

There is also a terminal version, `too-many-hats`, where you type the hat names.

## Demo modes

The app holds more than one demo. Pick one from the **Demo** list in the browser; choosing a mode clears
the session and stands the robot up, and every browser on that session follows.

| Mode | Title | Hats | What happens |
|---|---|---|---|
| `story` | Too Many Hats | crown, pirate, chef | each hat adds a job; the third ends with the finale |
| `personas` | Virtual Hats | cowboy, graduation, hardhat, santa, cap | each hat is a character with its own gesture and greeting; nothing piles up and the persona stays until another hat is shown |

`HATS_MODE` sets the mode new sessions start in (the first one in `hats.json` otherwise). Reset keeps the
mode. In the terminal, type `mode personas`.

## Layout

```text
pyproject.toml
too_many_hats/
  hats.json             # the modes and their hats: the only place either is defined
  hats.py               # loads and validates hats.json
  config.py             # HATS_* settings, optional chat model, logging
  graph.py              # state, nodes, routing, checkpointing (LangGraph); no I/O
  keyword_simulator.py  # typed keywords -> input events
  adapters.py           # input/output interfaces; terminal, keyboard, scripted and recording devices
  controller.py         # routes an input event to the graph
  hub.py                # SessionHub: the one path every event takes
  cli.py                # terminal app
  web/app.py            # REST + WebSocket API and the standalone web server
  web/schemas.py        # request and response shapes
  static/               # browser UI: index.html, app.js, style.css (no build step)
  main.py               # the Reachy Mini app (the only module that needs the SDK)
  robot/poses.py        # what each posture means on the real robot
  robot/speech.py       # offline text to speech
  robot/reachy_output.py  # actions -> robot motion and speech
  robot/nfc_input.py    # NFC reader -> hat events
  robot/tags.py         # too-many-hats-tags: write and check hat tags
tests/
index.html  style.css   # landing page required by the Reachy Mini app platform
```

## Install

Requires Python 3.11 or newer.

```bash
python -m venv .venv
source .venv/Scripts/activate      # Linux/macOS: source .venv/bin/activate
pip install -e ".[dev]"            # web app, terminal app and the test tools
pip install -e ".[dev,robot]"      # add this for the simulator or the real robot
pytest
```

## Run in a browser

```bash
too-many-hats-web
```

Open http://127.0.0.1:8765. Click a hat: the robot changes posture, introduces its persona and adds the
hat's responsibilities. The third hat ends with the head lowering, a three-second pause and the finale.
Ask a question, remove the hat, or reset.

Session memory is kept in `hats.sqlite3` in the folder you start the server from, so it survives a
restart. To wipe it, press Reset in the page or delete the file. `HATS_DB=:memory:` keeps nothing.

The server has **no authentication** and listens on `127.0.0.1` only. Do not expose it to a network you
do not trust.

## Run in the terminal

```bash
too-many-hats     # <hat> | remove | status | reset | quit | ask <question> | mode <name>
```

One in-memory session; nothing is saved.

## Rehearsal mode

The robot's topology with fake devices: a keyboard attached to the *server* stands in for the NFC reader,
the terminal stands in for the robot's body, and the browser watches.

```bash
HATS_INPUT=keyboard HATS_OUTPUT=terminal HATS_DB=:memory: too-many-hats-web
```

Open http://127.0.0.1:8765/?session=robot and type `crown`, `pirate`, `chef` in the terminal. The terminal
prints each line and the browser robot performs the same sequence.

## Robot

### Simulator

Nothing else may be running a daemon: close Reachy Mini Control first. **Never run two daemons.**

```bash
reachy-mini-daemon --mockup-sim --headless      # terminal 1: a robot with no physics and no window
too-many-hats-robot                             # terminal 2
```

Open http://127.0.0.1:8765. The page opens on the robot's session, so clicking a hat moves the simulated
robot and the drawn one together. The log says the NFC reader is not available; that is expected, because
the daemon switches NFC off in simulation.

For the 3D simulator, `pip install -e ".[sim]"` and start the daemon with `--sim` instead. Watch the head:
`droop` and `lower_head` must tilt it down and `head_tilt` must lean it sideways. If the pitch goes up
instead, negate the pitch values in `too_many_hats/robot/poses.py`. That file is where all four postures
are tuned.

An automated check of the motion path against the mock simulator:

```bash
reachy-mini-daemon --mockup-sim --no-nfc --no-media --headless --fastapi-port 8011 &
HATS_SIM_PORT=8011 python -m pytest -m sim -q --no-cov ; kill %1
```

### Preparing the hats

Each hat carries an NFC tag whose text is the hat's name. With the robot connected and the reader on:

```bash
too-many-hats-tags list           # hat names that can be written
too-many-hats-tags status         # is the reader connected and switched on
too-many-hats-tags write crown    # hold a tag on the reader; ends with "verified"
too-many-hats-tags read           # what is on the tag that is on the reader
```

### Real robot checklist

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

### Dashboard tile

To make the app appear in the Reachy Mini dashboard, install this repo into the dashboard's app
environment (editable, so edits apply on the next start):

```powershell
& "<dashboard app venv>\Scripts\python.exe" -m pip install -e "C:\code\too_many_hats[robot]"
```

### Robot notes

- Every start of the robot app clears the robot's session, so a demo never begins already tired. Its
  memory is in-process unless `HATS_DB` names a file.
- Speech is the operating system's offline voice (`pyttsx3`), played through the robot's speaker.
  `HATS_SPEECH=off` makes the robot move without speaking. On Linux `pyttsx3` needs `espeak` installed.
- Taking a hat off is silent: the robot does not react, but the browser shows the bare head.
- Reset stands the robot back up. A hat still on the reader then counts as the first hat of the new story.
  Choosing a mode does the same.
- NFC tags work in every mode; a hat that belongs to another mode is ignored.
- A hat counts as removed after `HATS_NFC_ABSENT_POLLS` empty readings in a row, so a nudged hat is not
  treated as taken off. An unknown tag never removes the current hat.
- The app's page is served on port 8765 on all interfaces, behind the SDK's local-network guard.

## Settings

All optional, all environment variables. A bad value stops the program at startup with a one-line message.

Instead of setting them in a terminal you can keep them, and your API keys, in a `.env` file: copy
`.env.example` to `.env` in the project folder and fill it in. `.env` is ignored by git. The file is looked
for in the folder you start the program from and then in the project folder, so the dashboard tile finds
it too. A variable already set in the terminal wins over the file.

| Variable | Default | Meaning |
|---|---|---|
| `HATS_ENV_FILE` | `.env` | another file to read settings from; `off` reads none |
| `HATS_THRESHOLD` | `3` | hat activations before the finale (1 or more) |
| `HATS_MODE` | first mode in `hats.json` | the demo mode new sessions start in |
| `HATS_MODEL` | unset | a LangChain model id such as `openai:gpt-6-luna`; unset uses the built-in templates |
| `HATS_MODEL_TIMEOUT` | `10` | seconds to wait for the model before using the template |
| `HATS_DB` | `hats.sqlite3` (`:memory:` in the robot app) | SQLite file for session memory; `:memory:` keeps nothing |
| `HATS_HOST` | `127.0.0.1` | address the web server listens on (ignored by the robot app) |
| `HATS_PORT` | `8765` | port of the web server (ignored by the robot app, which always uses 8765) |
| `HATS_LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR` or `CRITICAL` |
| `HATS_INPUT` | `none` | `keyboard` attaches a terminal prompt to the robot session (rehearsal) |
| `HATS_OUTPUT` | `none` | `terminal` prints the robot session's actions (rehearsal) |
| `HATS_ROBOT_SESSION` | `robot` | id of the session the robot and the rehearsal devices use |
| `HATS_DAEMON_URL` | `http://127.0.0.1:8000` | the Reachy Mini daemon, for NFC |
| `HATS_SPEECH` | `robot` | `off` to move without speaking |
| `HATS_NFC_INTERVAL` | `0.25` | seconds between NFC polls |
| `HATS_NFC_ABSENT_POLLS` | `3` | empty polls in a row before a hat counts as removed |

## Using a language model

Templates write the speech by default. To have a model write the introductions and answers:

```bash
pip install -e ".[llm]"
HATS_MODEL=openai:gpt-6-luna OPENAI_API_KEY=... too-many-hats-web
```

Or put both lines in `.env` and just run `too-many-hats-web`.

Another provider works the same way once its LangChain package is installed: the part of `HATS_MODEL`
before the colon names the provider.

If the model fails, times out or returns nothing, the template line is used and a warning is logged, so a
demo never stalls. The finale is never written by the model. `too-many-hats-robot` and the dashboard tile
read `HATS_MODEL` the same way.

## HTTP API

A session id is any 1-64 characters from `A-Z a-z 0-9 _ -`. Sessions are created on first use.

| Method and path | Body | Answer |
|---|---|---|
| `GET /healthz` | | `{"status": "ok"}` |
| `GET /api/hats` | | `modes` (each with `title`, `rules` and `hats`), `default_mode`, `threshold`, `postures`, `default_session` |
| `GET /api/sessions/{sid}` | | the session's status, including its `mode` |
| `POST /api/sessions/{sid}/events` | `{"kind": "hat_placed" \| "hat_removed" \| "question" \| "reset" \| "mode_selected", "value": "..."}` (a reset or a mode change answers with one `move` to `upright`) | a result: `event_id`, `actions` as `[{"kind", "value"}]`, `message`, `status`. `422` for an unknown mode, a hat that is not in the session's mode, an empty or over-500-character question, or a bad session id |
| `WS /api/sessions/{sid}/ws` | | first a `{"type": "status"}` frame, then a `{"type": "result"}` frame for every event on that session, whoever sent it |

```bash
curl -s -X POST localhost:8765/api/sessions/demo/events \
  -H "content-type: application/json" -d '{"kind":"hat_placed","value":"crown"}'
```

With http://127.0.0.1:8765/?session=demo open, the browser plays it.

## Add a hat or a mode

Add one entry to a mode's `hats` in `too_many_hats/hats.json`. In a `story` mode a hat is a job:

```json
"visor": {"persona": "Facilities Manager", "capabilities": ["Building maintenance", "Safety compliance"]}
```

In a `persona` mode a hat is a character. `gesture` is one of the postures (`upright`, `head_tilt`, `droop`,
`lower_head`, `nod`, `celebrate`); `style` is optional and guides a language model's answers:

```json
"wizard": {"persona": "Wizard", "greeting": "Abracadabra!", "gesture": "nod", "style": "a kindly old wizard"}
```

That's it: the browser draws a generic hat with the name on it, and `too-many-hats-tags write wizard`
prepares its tag. A new mode is a new top-level entry with a `title`, `rules` (`story` or `persona`) and
`hats`. Mode and hat names must be a single lowercase word and not a simulator command (`remove`, `status`,
`reset`, `quit`, `ask`, `mode`), and a hat name may be used by one mode only; the app refuses to start
otherwise and says which mode and hat are wrong. In a `story` mode the finale still fires at
`HATS_THRESHOLD`, however many hats exist.

## How it works

Every input, whatever its source, becomes an `InputEvent` (`{"kind": ..., "value": ...}`) and goes to
`SessionHub.dispatch(session_id, event)`. The hub runs it through the controller and the graph, then
sends the result to every listener (browsers, over WebSocket) and plays it on the output attached to
that session (the robot), one event at a time per session.

| Event | Path through the graph |
|---|---|
| Mode chosen | select_mode: memory cleared, one `move` to `upright` |
| New hat, `story` mode | load_persona → update_workload → evaluate_fatigue → generate_response → (deliver_finale) |
| New hat, `persona` mode | activate_persona: the hat's gesture, then its greeting |
| Same hat again, unknown hat, or another mode's hat | straight to END; state untouched |
| Hat removed | remove_hat in a `story` mode; nothing in a `persona` mode |
| Question | answer_question; no fatigue |

The graph returns `actions`, an ordered list such as
`[("move", "droop"), ("say", "..."), ("move", "lower_head"), ("pause", 3), ("say", "Now I know what Todd feels like.")]`.
The browser times its own playback; the robot's output adapter blocks until each action is done.

## Development

```bash
ruff check . && ruff format --check . && mypy && pytest
```

CI runs the same four commands on Ubuntu and Windows, Python 3.11 and 3.13, without the `robot` extra.
See `AGENTS.md` for the rules that keep the three modes working.
