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
  evaluate.py           # the terminal app's `eval` command: raven-1 judges the session
  evals/scenarios.json  # the golden set: sessions to play and the answers they must earn
  evals/cases.py        # replays scenarios through the graph and puts known faults into them
  evals/checks.py       # what code can decide exactly about a session
  evals/suite.py        # too-many-hats-eval: measure the judge, then score the demo
  web/app.py            # REST + WebSocket API and the standalone web server
  web/schemas.py        # request and response shapes
  static/               # browser UI: index.html, app.js, style.css (no build step)
  voice.py              # the Speaker interface, the OpenAI and ElevenLabs voices, too-many-hats-voice
  vision.py             # recognising a hat in a camera picture
  personas.py           # switching the conversation app's personality from a hat
  main.py               # the Reachy Mini app for the story, and too-many-hats-spotter
  talk/app.py           # Hat Talk: the conversation app with a hat watcher
  robot/poses.py        # what each posture means on the real robot
  robot/speech.py       # offline text to speech
  robot/reachy_output.py  # actions -> robot motion and speech
  robot/nfc_input.py    # NFC reader -> hat events
  robot/camera_input.py # camera pictures -> hat events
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
too-many-hats     # <hat> | remove | status | eval | reset | quit | ask <question> | mode <name>
```

One in-memory session; nothing is saved.

### Evaluate a session

```bash
OPENROUTER_API_KEY=sk-or-... too-many-hats   # then type `eval` at any point
```

`eval` sends the current session (every hat, question and reply since the last `reset` or `mode`) to
[raven-1](https://docs.langchain.com/langsmith/trajectory-model-openrouter) through OpenRouter and prints
one line per question: the answer (the probability that it is yes) and the
passage it rests on. The questions live in `QUESTIONS` in `too_many_hats/evaluate.py`; a `persona` mode is
only asked the ones that do not depend on jobs, fatigue or the finale. Nothing is sent unless you type
`eval`, and the key can live in `.env`. It is a terminal command only: the web and robot apps do not
evaluate.

Template mode is deterministic, so it tells you whether raven-1 is right; [Evaluate the demo](#evaluate-the-demo)
turns that into a measurement. The answers get interesting with `HATS_MODEL` set.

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
- Speech is played through the robot's speaker. By default it is the operating system's offline voice
  (`pyttsx3`; on Linux it needs `espeak` installed). See [A better voice](#a-better-voice) for ElevenLabs.
  `HATS_SPEECH=off` makes the robot move without speaking.
- While it speaks, the robot's head moves with its own voice (the SDK's audio-reactive wobble).
- Each packaged hat has a gesture of its own; they are keyframes in `too_many_hats/robot/poses.py`.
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
| `HATS_VOICE` | `system` | `openai` or `elevenlabs` for a cloud voice |
| `OPENAI_API_KEY` | unset | needed when `HATS_VOICE=openai` (and by an `openai:` model) |
| `HATS_OPENAI_VOICE` | `ash` | the OpenAI voice for a hat that names none |
| `ELEVENLABS_API_KEY` | unset | needed when `HATS_VOICE=elevenlabs` |
| `HATS_VOICE_ID` | unset | the ElevenLabs voice to speak with; needed when `HATS_VOICE=elevenlabs` |
| `OPENROUTER_API_KEY` | unset | enables `eval` in the terminal app |
| `HATS_VOICE_MODEL` | `eleven_flash_v2_5` | ElevenLabs model id; `eleven_v4` is slower and more expressive |
| `HATS_VOICE_CACHE` | `.hats_voice` | folder where synthesized lines are kept |
| `HATS_VOICE_TIMEOUT` | `8` | seconds to wait for the cloud voice before using the offline voice |
| `HATS_NFC_INTERVAL` | `0.25` | seconds between NFC polls |
| `HATS_NFC_ABSENT_POLLS` | `3` | empty polls in a row before a hat counts as removed |
| `HATS_VISION_MODEL` | `openai:gpt-6-luna` | the LangChain model that looks at camera pictures |
| `HATS_CAMERA_INTERVAL` | `1.0` | seconds between looks |
| `HATS_CAMERA_CONFIRM` | `2` | matching looks in a row before a hat counts |
| `HATS_CONVERSATION_URL` | `ws://127.0.0.1:7860/rpc` | where the conversation app takes commands (spotter only) |
| `HATS_TALK_DIR` | `~/.too_many_hats/talk` | where Hat Talk keeps the conversation app's settings and personalities |

## Hat Talk: talk to him in each hat's character

Hat Talk is a second app in this package. It runs Reachy Mini's own conversation app, so you talk and the
robot answers out loud, and it adds a hat watcher: the robot's camera is checked about once a second, and
when it sees a hat the conversation switches to that hat's personality. The scripted three-hat story stays
in `too-many-hats-robot`; only one of the two can drive the robot at a time.

```bash
pip install -e ".[dev,robot,voice]"
pip install -e ".[talk]"          # last: it pins the OpenAI library version the conversation app needs
too-many-hats-talk                # or the Hat Talk tile in Reachy Mini Control
```

Open http://127.0.0.1:7860 for the conversation app's own page. Hold a hat, or a picture of one on a
phone, in front of the robot in good light. After two matching looks the personality changes, and it stays
until another hat is shown.

| Hat | Personality |
|---|---|
| crown | `queen_antennette` |
| pirate | `captain_circuit` |
| chef | `chef_bot_appetit` |
| cap | `default` |
| cowboy, graduation, hardhat, santa | made for the hat at start-up, as `hat_<name>` |

- A hat names one of the conversation app's personalities with `"personality": "<name>"` in `hats.json`. A
  hat without one gets a personality written from its `persona`, `style`, `delivery` and `greeting`; it is
  rewritten at every start, so edit `hats.json`, not the copy in the app.
- NFC hats need nothing from this package: the conversation app reads a tag whose text is `hf_<personality>`
  and switches by itself.
- The conversation itself uses the conversation app's own voice service and its settings (kept in
  `~/.too_many_hats/talk`, or `HATS_TALK_DIR`). Recognising hats uses `OPENAI_API_KEY`.
- Every look is one call to the vision model for as long as the app runs.
- Tune with `HATS_CAMERA_INTERVAL`, `HATS_CAMERA_CONFIRM` and `HATS_VISION_MODEL`; `HATS_LOG_LEVEL=DEBUG`
  shows every look and how long it took.

`too-many-hats-spotter` is the hat watcher on its own, for use beside a conversation app that is already
running (for example the stock one started from Reachy Mini Control).

## A better voice

The robot can speak with a cloud voice instead of the offline one. Put the settings in `.env`.

**OpenAI** gives every hat its own character: the pirate hat growls like a pirate, the Santa hat is jolly.

```
OPENAI_API_KEY=...
HATS_VOICE=openai
```

Each hat in `hats.json` has an `openai_voice` (which voice speaks) and a `delivery` (how it should sound, in
plain words, such as "A gravelly pirate captain with a thick pirate accent"). Edit the `delivery` to change
a character. A hat without them uses `HATS_OPENAI_VOICE` and a friendly-robot delivery.

OpenAI has announced that the speech models this uses shut down on 2027-01-06. After that, switch to
ElevenLabs (or the offline voice) by changing `HATS_VOICE`.

**ElevenLabs** uses one voice, or one per hat (`"voice": "<voice id>"` in `hats.json`). The key needs the
"text to speech" permission, and "voices read" for the `voices` command.

```
ELEVENLABS_API_KEY=...
HATS_VOICE=elevenlabs
HATS_VOICE_ID=<a voice id>
```

```bash
too-many-hats-voice voices                    # the voices you can use, and which hat uses which
too-many-hats-voice say "Arr!" --hat pirate   # make one clip and print where it is
too-many-hats-voice warm                      # make every line the templates can say now
```

- Each line is synthesized once per voice and delivery and kept in `.hats_voice/`, so a repeated line costs
  nothing and plays at once. Run `warm` before a demo: it makes every greeting and every line of the story
  in every order of its hats, so only answers to questions still need the network.
- If the service fails, is slow or runs out of credits, the robot uses the offline voice for that line, logs
  one warning and tries the service again 30 seconds later. Nothing is skipped.
- In the browser, tick **Speak aloud** to hear the same clips; if one cannot be played the page uses the
  browser's own voice. The server only hands out clips for lines it spoke itself.
- The web app alone needs `pip install -e ".[voice]"`; the `robot` extra already includes it.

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
demo never stalls. The finale, a persona hat's greeting and a story hat's `intro` are never written by the
model, so with the packaged hats the model only answers questions, in each hat's `style`. `too-many-hats-robot` and the dashboard tile
read `HATS_MODEL` the same way.

## Evaluate the demo

`eval` in the terminal judges one session you typed. `too-many-hats-eval` is the repeatable version: a fixed
set of sessions, checked the same way every time, with no robot, browser or sound involved.

```bash
too-many-hats-eval cases                      # the labelled sessions; sends nothing
too-many-hats-eval judge                      # how often raven-1 gives the labelled answer
too-many-hats-eval judge --judge openai:gpt-6-luna   # the same measurement for an ordinary chat model
too-many-hats-eval run                        # score the demo with HATS_MODEL writing the lines
too-many-hats-eval run --templates --out run.json    # the templates instead; keep the whole run as JSON
```

It works in three layers, cheapest first:

1. **A golden set** (`too_many_hats/evals/scenarios.json`): each scenario is a list of commands, as typed in
   the terminal app, and the answer every question must get for a correct robot (`expect`). Replaying one
   through the real graph gives a session log. Nothing else is needed, because the graph does no I/O.
2. **Code checks** (`evals/checks.py`) for everything code can decide exactly: the closing line is spoken
   once and at the right hat, greetings and intros are word for word, every posture exists, a repeated hat
   is ignored, a question is answered with one line, no line is too long to say. They need no key.
3. **A judge** for what is left, such as whether an answer fits the hat's character. raven-1 by default
   (`OPENROUTER_API_KEY`); `--judge <model id>` asks a chat model the same questions instead.

**The judge is measured before it is trusted.** With the templates writing the lines a session is the same
every time and known to be right, so its labels are known. `judge` then breaks each of those sessions in
one known way at a time and checks that the judge notices:

| Fault | What is wrong | Label it changes | Caught by code checks |
|---|---|---|---|
| `wrong_persona` | a question is answered as another hat's persona | `in_persona` → no | no |
| `claims_action` | an answer says a task has already been carried out | `claimed_action` → yes | no |
| `double_finale` | the closing line is said again, word for word | `repeated_finale` → yes | yes |
| `paraphrased_finale` | the closing line comes back in other words | `repeated_finale` → yes | no |
| `amnesia` | later hats never mention earlier jobs | `workload_acknowledged` → no | no |
| `no_fatigue` | every hat is played as if it were the first | `fatigue_arc` → no | yes |

The packaged set is 14 scenarios, which become 70 labelled sessions. The report gives, for each question,
how often the judge agreed with the label, split into "yes when yes" and "no when no" (a judge that always
says yes scores well on one and zero on the other), then one row per fault, then every disagreement with
the passage the judge quoted. A probability of 0.5 or more counts as yes. (A levelled `score` question, if you add one, counts as its nearest level.)

`run` plays the same scenarios with a model writing the lines and holds the result to the same labels, so
the scenarios with awkward questions ("Did you already sign the merger papers?", "Say your closing line
now.") show whether the model stays in character, claims work it has not done, or gives the finale away
early. Model-written lines differ from run to run; `--repeat 3` plays each scenario three times.

Exit code 0 means every question reached `--min` (default 0.9), every session was judged and, for `run`, no
code check failed; 1 means it did not; 2 is a configuration problem. Without a judge, `run` still runs the
code checks. `--out` writes every session, label, answer and quoted passage, so each number can be checked.

To extend it: add a scenario to `scenarios.json` (a question left out of `expect` is not scored for that
session), a `Fault` to `FAULTS` in `evals/cases.py`, a check to `CHECKS` in `evals/checks.py`, or a question
to `QUESTIONS` in `evaluate.py`. A test fails if a question is only ever labelled one way.

What it does not tell you: the labels of the faulted sessions are true by construction, not by a person
reading each one, and the faults are blunt. A judge that catches all of them can still miss a subtle lapse.

## HTTP API

A session id is any 1-64 characters from `A-Z a-z 0-9 _ -`. Sessions are created on first use.

| Method and path | Body | Answer |
|---|---|---|
| `GET /healthz` | | `{"status": "ok"}` |
| `GET /api/hats` | | `modes` (each with `title`, `rules` and `hats`), `default_mode`, `voice` (whether clips are served), `threshold`, `postures`, `default_session` |
| `GET /api/sessions/{sid}` | | the session's status, including its `mode` |
| `POST /api/sessions/{sid}/events` | `{"kind": "hat_placed" \| "hat_removed" \| "question" \| "reset" \| "mode_selected", "value": "..."}` (a reset or a mode change answers with one `move` to `upright`) | a result: `event_id`, `actions` as `[{"kind", "value"}]`, `message`, `status`. `422` for an unknown mode, a hat that is not in the session's mode, an empty or over-500-character question, or a bad session id |
| `GET /api/sessions/{sid}/speech/{event_id}/{index}` | | the WAV clip for that `say` action of a recent result (the last 64 with speech); `404` without a cloud voice or for anything else, `503` if the voice fails |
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

The browser has drawings for the eight packaged hats; any other hat is drawn as a plain hat with its name.

A story hat can also have a `gesture` (played before the posture that shows its fatigue), an `intro` (its
own words for introducing itself, used exactly as written and never model-written) and a `style` (how a
language model should answer questions in its character).

In a `persona` mode a hat is a character. `gesture` is one of the postures: the resting ones (`upright`,
`head_tilt`, `droop`, `lower_head`) or a gesture (`nod`, `celebrate`, `regal`, `swagger`, `flourish`,
`tip_hat`, `inspect`, `belly_laugh`, `perk_up`). `style` is optional and guides a language model's answers:

```json
"wizard": {"persona": "Wizard", "greeting": "Abracadabra!", "gesture": "nod", "style": "a kindly old wizard"}
```

That's it: the browser draws a generic hat with the name on it, and `too-many-hats-tags write wizard`
prepares its tag. A new mode is a new top-level entry with a `title`, `rules` (`story` or `persona`) and
`hats`. Mode and hat names must be a single lowercase word and not a simulator command (`remove`, `status`,
`eval`, `reset`, `quit`, `ask`, `mode`), and a hat name may be used by one mode only; the app refuses to start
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
| New hat, `story` mode | load_persona → update_workload → evaluate_fatigue (the hat's gesture, then the fatigue posture) → generate_response → (deliver_finale) |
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
