# Too Many Hats

Reachy Mini wears three hats, accumulates three jobs, and learns what Todd feels like.

```text
too_many_hats/
  main.py               # controller and entry point; `play()` is the output adapter
  graph.py              # state, nodes, routing, checkpointing
  keyword_simulator.py  # keyboard input adapter (stands in for NFC)
  hats.json             # persona configuration
  evaluate.py           # `eval` command: raven-1 judges the session
  test_graph.py         # graph behavior tests
  test_simulator.py     # keyword parsing and controller tests
  test_evaluate.py      # trajectory and report tests (no network)
```

## Run

```bash
pip install -r requirements.txt
python main.py     # crown | pirate | chef | remove | status | eval | reset | quit | ask <question>
pytest
```

Templates generate the speech by default. To use an LLM:

```bash
pip install langchain langchain-anthropic
HATS_MODEL=anthropic:claude-haiku-4-5 python main.py
```

`HATS_THRESHOLD=5 python main.py` delays the finale for longer demos.

## Evaluate a session

```bash
OPENROUTER_API_KEY=sk-or-... python main.py   # then type `eval` at any point
```

`eval` sends the current session (every hat, question and reply since the last
`reset`) to [raven-1](https://docs.langchain.com/langsmith/trajectory-model-openrouter)
through OpenRouter and prints one line per question: the answer (a probability for
yes/no questions, a level for `fatigue_arc`) and the passage it rests on. The
questions live in `QUESTIONS` in `evaluate.py`. Nothing is sent unless you type `eval`.

Template mode is deterministic, so it tells you whether raven-1 is right. The
answers get interesting with `HATS_MODEL` set.

## Add a hat

Add one entry to `hats.json`:

```json
"hardhat": {"persona": "Facilities Manager", "capabilities": ["Building maintenance", "Safety compliance"]}
```

That's it. The name must be a single lowercase word and not a simulator command
(`remove`, `status`, `eval`, `reset`, `quit`, `ask`); `pytest` checks this for you.
The finale still fires at `HATS_THRESHOLD` (default 3), however many hats exist.

## How it works

An input adapter emits `InputEvent`s (`{"kind": ..., "value": ...}`). `Controller.dispatch`
in `main.py` routes each one: hat and question events go to the graph through
`step(graph, thread_id, tag=..., question=...)` and are logged, `status` reads the
checkpoint, `eval` sends the log to raven-1, and `reset` starts a new thread and log.

| Event | Path through the graph |
|---|---|
| New hat tag | load_persona → update_workload → evaluate_fatigue → generate_response → (deliver_finale) |
| Same tag again, or unknown tag | straight to END; state untouched |
| Hat removed (no tag, no question) | remove_hat |
| Question | answer_question; no fatigue |

The graph returns `actions`, an ordered list such as
`[("move", "droop"), ("say", "..."), ("move", "lower_head"), ("pause", 3), ("say", "Now I know what Todd feels like.")]`.
An output adapter plays them. The terminal one is `play()` in `main.py`.

Session memory lives in an `InMemorySaver` checkpoint keyed by `thread_id`.
A new thread ID is a reset. Memory does not survive a process restart.

## Hardware phase

Two things to write once the NFC and robot APIs are verified:

1. An input adapter that turns reader events into `hat_placed` and `hat_removed` `InputEvent`s for `Controller.dispatch`.
2. A replacement for `play()` that maps `say`, `move` and `pause` to Reachy's speech and motion calls.

The controller and graph do not change.
