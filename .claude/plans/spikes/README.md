# Planning spikes

Throwaway scripts that were run on 2026-12-20 to verify the risky parts of
`../production-web-app-robot-ready.md` before any implementation. They are evidence and
reference patterns. Do not import them from the app, and delete this folder once the plan is built.

| File | What it proved | How to re-run |
|---|---|---|
| `ws_bridge_and_sqlite_saver.py` | `SqliteSaver(sqlite3.connect(..., check_same_thread=False))` works, both savers have `delete_thread`, and a result published from a worker thread reaches a browser WebSocket under FastAPI's `TestClient`. Printed `savers ok` and `ws bridge ok`. | `.venv/Scripts/python .claude/plans/spikes/ws_bridge_and_sqlite_saver.py` |
| `mock_sim_poses.py` | The four planned poses run on the SDK's mock simulator and `goto_target` blocks for the move's duration (about 0.81 s at `duration=0.8`). | Needs `reachy-mini`. Start `reachy-mini-daemon --mockup-sim --no-nfc --no-media --headless --fastapi-port 8011`, run the script, stop the daemon. At planning time both were run from `C:\code\karen_whisperer\.venv\Scripts` with `PYTHONUTF8=1`. |
| `tts_from_threads.py` | `pyttsx3` writes a WAV from three successive non-main threads without hanging. | `.venv/Scripts/python .claude/plans/spikes/tts_from_threads.py` |
| `daemon_responses.json` | The exact JSON the daemon returns for the NFC tag and status routes with no reader, plus a constructed present-tag example. Use as test fixtures. | n/a |

Not covered by any spike: MuJoCo (`--sim`), sound from the real robot, the real NFC reader, and the
browser's WebSocket passing the SDK's `LocalNetworkGuardMiddleware`.
