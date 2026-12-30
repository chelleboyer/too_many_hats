import asyncio, sqlite3, threading
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.testclient import TestClient
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.sqlite import SqliteSaver

s = SqliteSaver(sqlite3.connect(":memory:", check_same_thread=False))
assert hasattr(s, "delete_thread") and hasattr(InMemorySaver(), "delete_thread")
print("savers ok; lock:", type(getattr(s, "lock", None)).__name__)

app = FastAPI()
conns: dict[str, list] = {}

def publish(sid, payload):  # called from worker threads
    for loop, q in list(conns.get(sid, [])):
        loop.call_soon_threadsafe(q.put_nowait, payload)

@app.post("/e/{sid}")
def event(sid: str):  # sync def -> threadpool
    publish(sid, {"type": "result", "sid": sid})
    return {"ok": True}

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

with TestClient(app) as client:
    with client.websocket_connect("/ws/a") as a:
        assert a.receive_json() == {"type": "status"}
        assert client.post("/e/a").json() == {"ok": True}
        assert a.receive_json() == {"type": "result", "sid": "a"}
        t = threading.Thread(target=publish, args=("a", {"type": "result", "sid": "hw"})); t.start(); t.join()
        assert a.receive_json()["sid"] == "hw"
print("ws bridge ok; leftover conns:", conns)
