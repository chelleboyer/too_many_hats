"""FastAPI application: send events over REST, receive results over a WebSocket per session.

Three pieces, so the Reachy Mini app can host the same API on its own FastAPI instance:
`Runtime` (graph, hub, storage, open sockets), `make_router` (every route) and
`create_app` (a standalone server that also serves the static UI).
"""

import re
import sys
import asyncio
import logging
import threading
from typing import Any
from pathlib import Path
from contextlib import asynccontextmanager
from collections import OrderedDict
from collections.abc import AsyncIterator

from fastapi import Path as PathParam, FastAPI, APIRouter, WebSocket, HTTPException, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from too_many_hats.hub import Result, SessionHub, Checkpointer, open_checkpointer
from too_many_hats.hats import Modes, all_hats
from too_many_hats.graph import MODES, build_graph
from too_many_hats.voice import Speaker, build_cloud_speaker
from too_many_hats.config import SESSION_ID_PATTERN, Settings, build_model, configure_logging
from too_many_hats.adapters import INPUTS, OUTPUTS, POSTURES, make_player
from too_many_hats.web.schemas import EventIn, HatsOut, ResultOut, StatusOut
from too_many_hats.keyword_simulator import InputEvent


log = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"
POLICY_VIOLATION = 1008
REMEMBERED_RESULTS = 64  # how many recent results can still be asked for as speech

Connection = tuple[asyncio.AbstractEventLoop, "asyncio.Queue[dict[str, Any]]"]


def result_payload(result: Result) -> dict[str, Any]:
    """Turn a Result into the JSON shape shared by the POST response and the WebSocket frame."""
    return {
        "event_id": result.event_id,
        "session_id": result.session_id,
        "kind": result.kind,
        "actions": [{"kind": kind, "value": value} for kind, value in result.actions],
        "message": result.message,
        "status": result.status,
    }


async def _until_closed(websocket: WebSocket) -> None:
    """Return when the client closes the socket; anything it sends is ignored."""
    while (await websocket.receive())["type"] != "websocket.disconnect":
        pass


class Runtime:
    """Everything one running server owns: storage, graph, hub and the open WebSockets."""

    def __init__(
        self, settings: Settings, *, model: Any = None, modes: Modes = MODES, speaker: Speaker | None = None
    ) -> None:
        """Remember the configuration; nothing is opened until `open()`.

        `speaker` is a voice whose clips the page may play; None leaves the page to its own voice.
        """
        self.settings = settings
        self.modes = modes
        self.speaker = speaker
        self._spoken: OrderedDict[str, tuple[str, str, list[str | None]]] = OrderedDict()
        self.default_mode = settings.mode or next(iter(modes))
        self._model = model
        self._checkpointer: Checkpointer | None = None
        self._hub: SessionHub | None = None
        self._connections: dict[str, list[Connection]] = {}
        self._lock = threading.Lock()

    @property
    def hub(self) -> SessionHub:
        """The session hub; only available between `open()` and `close()`."""
        if self._hub is None:
            raise RuntimeError("The runtime is not open")
        return self._hub

    def open(self) -> "Runtime":
        """Open storage and build the graph and hub."""
        if self._hub is None:
            self._checkpointer = open_checkpointer(self.settings.db_path)
            graph = build_graph(
                threshold=self.settings.threshold,
                model=self._model,
                modes=self.modes,
                default_mode=self.default_mode,
                checkpointer=self._checkpointer.saver,
            )
            self._hub = SessionHub(graph, self.settings.threshold, self.default_mode)
            self._hub.subscribe(self.publish)
        return self

    def close(self) -> None:
        """Close storage; safe to call twice."""
        if self._checkpointer is not None:
            self._checkpointer.close()
        self._checkpointer = None
        self._hub = None

    def publish(self, result: Result) -> None:
        """Queue a result for every WebSocket on its session. Called from worker threads."""
        frame = {"type": "result", **result_payload(result)}
        lines = [str(value) if kind == "say" else None for kind, value in result.actions]
        hat = str(result.status.get("active_hat") or "")
        with self._lock:
            connections = list(self._connections.get(result.session_id, []))
            if self.speaker is not None and any(lines):
                self._spoken[result.event_id] = (result.session_id, hat, lines)
                while len(self._spoken) > REMEMBERED_RESULTS:
                    self._spoken.popitem(last=False)
        if self.speaker is not None and any(lines):
            # Start on the clips now: they are usually ready by the time the move before them ends.
            threading.Thread(target=self._prewarm, args=(lines, hat), name="hats-voice", daemon=True).start()
        for loop, queue in connections:
            try:
                loop.call_soon_threadsafe(queue.put_nowait, frame)
            except RuntimeError:  # the socket's event loop has shut down
                log.debug("Dropped a frame for a closed connection on session %s", result.session_id)

    def _prewarm(self, lines: list[str | None], hat: str) -> None:
        assert self.speaker is not None
        for line in lines:
            if line:
                try:
                    self.speaker.synthesize(line, hat)
                except Exception as exc:  # whoever plays the line meets the same failure and handles it
                    log.debug("Could not prepare a clip: %s", exc)

    def speech(self, session_id: str, event_id: str, index: int) -> tuple[Path, float] | None:
        """Return the clip for one `say` action of a recent result, or None if there is no such line.

        Only lines the server itself produced can be asked for, so nobody can spend the voice on other text.
        """
        with self._lock:
            session, hat, lines = self._spoken.get(event_id, ("", "", []))
        if self.speaker is None or session != session_id or not 0 <= index < len(lines):
            return None
        line = lines[index]
        return self.speaker.synthesize(line, hat) if line else None

    def connect(self, session_id: str, connection: Connection) -> None:
        """Register a WebSocket's queue for a session."""
        with self._lock:
            self._connections.setdefault(session_id, []).append(connection)

    def disconnect(self, session_id: str, connection: Connection) -> None:
        """Forget a WebSocket's queue."""
        with self._lock:
            remaining = [entry for entry in self._connections.get(session_id, []) if entry is not connection]
            if remaining:
                self._connections[session_id] = remaining
            else:
                self._connections.pop(session_id, None)

    def connection_count(self, session_id: str) -> int:
        """Return how many WebSockets are listening to a session."""
        with self._lock:
            return len(self._connections.get(session_id, []))


def build_runtime(
    settings: Settings, *, model: Any = None, modes: Modes = MODES, speaker: Speaker | None = None
) -> Runtime:
    """Create and open a runtime."""
    return Runtime(settings, model=model, modes=modes, speaker=speaker).open()


def make_router(runtime: Runtime, *, default_session: str | None = None) -> APIRouter:
    """Build every `/healthz`, `/api/...` and WebSocket route against a runtime."""
    router = APIRouter()
    session_path = PathParam(pattern=SESSION_ID_PATTERN)

    @router.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @router.get("/api/hats", response_model=HatsOut)
    def hats() -> dict[str, Any]:
        return {
            "modes": {
                name: {"title": mode.title, "rules": mode.rules, "hats": mode.hats}
                for name, mode in runtime.modes.items()
            },
            "default_mode": runtime.default_mode,
            "voice": runtime.speaker is not None,
            "threshold": runtime.settings.threshold,
            "postures": list(POSTURES),
            "default_session": default_session,
        }

    @router.get("/api/sessions/{sid}", response_model=StatusOut)
    def session_status(sid: str = session_path) -> dict[str, Any]:
        return runtime.hub.status(sid)

    @router.post("/api/sessions/{sid}/events", response_model=ResultOut)
    def post_event(event: EventIn, sid: str = session_path) -> dict[str, Any]:
        value = ""
        if event.kind == "hat_placed":
            value = event.value
            # Only the hats of the session's own mode: the page offers no others.
            if value not in runtime.modes[runtime.hub.status(sid)["mode"]].hats:
                raise HTTPException(422, f"Unknown hat: {value[:80]}")
        elif event.kind == "mode_selected":
            value = event.value
            if value not in runtime.modes:
                raise HTTPException(422, f"Unknown mode: {value[:80]}")
        elif event.kind == "question":
            value = event.value.strip()
            if not value:
                raise HTTPException(422, "A question needs some text")
        dispatched: InputEvent = {"kind": event.kind, "value": value}
        return result_payload(runtime.hub.dispatch(sid, dispatched))

    @router.get("/api/sessions/{sid}/speech/{event_id}/{index}", response_class=FileResponse)
    def speech(event_id: str, index: int, sid: str = session_path) -> FileResponse:
        try:
            clip = runtime.speech(sid, event_id, index)
        except Exception as exc:
            log.warning("No clip for the page (%s); it will use its own voice", exc)
            raise HTTPException(503, "The voice is not available") from None
        if clip is None:
            raise HTTPException(404, "No such line")
        return FileResponse(clip[0], media_type="audio/wav")

    @router.websocket("/api/sessions/{sid}/ws")
    async def session_socket(websocket: WebSocket, sid: str) -> None:
        await websocket.accept()
        if not re.fullmatch(SESSION_ID_PATTERN, sid):
            await websocket.close(code=POLICY_VIOLATION)
            return
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        connection: Connection = (asyncio.get_running_loop(), queue)
        runtime.connect(sid, connection)
        # The page never sends anything, so reading is only how a closed socket is noticed.
        closed = asyncio.create_task(_until_closed(websocket))
        try:
            status = await asyncio.to_thread(runtime.hub.status, sid)
            await websocket.send_json({"type": "status", "status": status})
            while True:
                frame = asyncio.create_task(queue.get())
                await asyncio.wait({closed, frame}, return_when=asyncio.FIRST_COMPLETED)
                if closed.done():
                    frame.cancel()
                    break
                await websocket.send_json(frame.result())
        except WebSocketDisconnect:
            pass
        finally:
            closed.cancel()
            runtime.disconnect(sid, connection)

    return router


def create_app(
    settings: Settings | None = None, *, model: Any = None, modes: Modes = MODES, speaker: Speaker | None = None
) -> FastAPI:
    """Build the standalone web app. Reads no environment: `main()` does that."""
    settings = settings or Settings()
    runtime = Runtime(settings, model=model, modes=modes, speaker=speaker)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        runtime.open()
        session = settings.robot_session
        output = OUTPUTS[settings.output]
        if output is not None:
            runtime.hub.attach_output(session, make_player(output()))
        source = INPUTS[settings.input]
        if source is not None:
            # Rehearsal: a device attached to the server drives the robot session, as the NFC reader will.
            thread = threading.Thread(
                target=source(all_hats(modes)).run,
                args=(runtime.hub.dispatcher(session),),
                name="hats-input",
                daemon=True,
            )
            thread.start()
        try:
            yield
        finally:
            runtime.close()

    app = FastAPI(title="Too Many Hats", lifespan=lifespan)
    app.state.runtime = runtime
    app.include_router(make_router(runtime))
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    return app


def main() -> None:
    """Run the web server from the command line."""
    import uvicorn

    try:
        settings = Settings.from_env()
        model = build_model(settings)
        speaker = build_cloud_speaker(settings, MODES)
    except (ValueError, RuntimeError) as exc:
        print(exc, file=sys.stderr)
        sys.exit(2)
    configure_logging(settings.log_level)
    uvicorn.run(
        create_app(settings, model=model, speaker=speaker),
        host=settings.host,
        port=settings.port,
        log_level=settings.log_level.lower(),
        access_log=settings.input != "keyboard",  # the access log would bury the keyboard prompt
    )
