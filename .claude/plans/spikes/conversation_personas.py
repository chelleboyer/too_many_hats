"""Spike: can a second program list and switch the main conversation app's personalities?

Needs the Reachy Mini conversation app already running (started from Reachy Mini Control).

    .venv/Scripts/python .claude/plans/spikes/conversation_personas.py                  # list only
    .venv/Scripts/python .claude/plans/spikes/conversation_personas.py captain_circuit  # switch to one
"""

import sys
import json
import time
import asyncio

import websockets


URL = "ws://127.0.0.1:7860/rpc"


async def call(socket, method, params=None, wait=30.0):
    """Send one request and return its answer, printing any notifications that arrive meanwhile."""
    token = f"spike-{time.monotonic_ns()}"
    await socket.send(json.dumps({"jsonrpc": "2.0", "id": token, "method": method, "params": params or {}}))
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline:
        frame = json.loads(await asyncio.wait_for(socket.recv(), deadline - time.monotonic()))
        if frame.get("id") == token:
            return frame.get("result", frame.get("error"))
        print("  notified:", frame.get("method"), json.dumps(frame.get("params"))[:160])
    return "no answer in time"


async def main():
    async with websockets.connect(URL) as socket:
        choices = await call(socket, "personalities.list")
        print("personalities.list ->", json.dumps(choices)[:900])
        print("voices.current ->", json.dumps(await call(socket, "voices.current"))[:200])
        if len(sys.argv) > 1:
            started = time.monotonic()
            answer = await call(socket, "personalities.apply", {"name": sys.argv[1]})
            print(f"personalities.apply {sys.argv[1]} -> {json.dumps(answer)[:300]} in {time.monotonic() - started:.1f}s")
            print("personalities.list ->", json.dumps(await call(socket, "personalities.list"))[:300])


asyncio.run(main())
