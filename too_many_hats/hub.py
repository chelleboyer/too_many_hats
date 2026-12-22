"""The session hub: the single path every event takes, whatever its source.

A browser click, a typed keyword and an NFC read all arrive at `SessionHub.dispatch`.
The hub serialises events per session, runs the controller, tells every listener
(browsers) what happened and plays the result on the output attached to that
session (the robot). It knows nothing about HTTP or hardware.
"""

import uuid
import logging
import sqlite3
import threading
from typing import Any
from dataclasses import dataclass
from collections.abc import Callable

from langgraph.checkpoint.memory import InMemorySaver

from too_many_hats.config import SESSION_ID_PATTERN
from too_many_hats.adapters import Player, Dispatch
from too_many_hats.controller import Controller
from too_many_hats.keyword_simulator import InputEvent


__all__ = ["SESSION_ID_PATTERN", "Checkpointer", "Result", "SessionHub", "open_checkpointer"]

log = logging.getLogger(__name__)

Listener = Callable[["Result"], None]


@dataclass(frozen=True)
class Result:
    """What one event did to one session."""

    event_id: str  # uuid4, lets the browser de-duplicate the POST response and the WebSocket push
    session_id: str
    kind: str  # the InputEvent kind that produced it
    actions: list[tuple[str, Any]]
    message: str | None
    status: dict[str, Any]  # Controller.snapshot() plus "threshold"


@dataclass
class Checkpointer:
    """A LangGraph saver together with the SQLite connection it owns, if any."""

    saver: Any
    connection: sqlite3.Connection | None = None

    def close(self) -> None:
        """Close the SQLite connection; safe to call twice."""
        if self.connection is not None:
            self.connection.close()
            self.connection = None


def open_checkpointer(db_path: str) -> Checkpointer:
    """Open session storage: `:memory:` keeps it in the process, anything else is a SQLite file."""
    if db_path == ":memory:":
        return Checkpointer(InMemorySaver())
    from langgraph.checkpoint.sqlite import SqliteSaver

    connection = sqlite3.connect(db_path, check_same_thread=False)
    connection.execute("PRAGMA journal_mode=WAL")
    saver = SqliteSaver(connection)
    saver.setup()
    return Checkpointer(saver, connection)


class SessionHub:
    """Runs events against sessions and fans the results out."""

    def __init__(self, graph: Any, threshold: int, default_mode: str = "story") -> None:
        """Wrap a compiled graph; `threshold` and the mode are reported in every status.

        `default_mode` must be the graph's default: it names the mode of a session that has not chosen one.
        """
        self.graph = graph
        self.threshold = threshold
        self.default_mode = default_mode
        self._registry = threading.Lock()
        self._locks: dict[str, threading.Lock] = {}
        self._listeners: list[Listener] = []
        self._outputs: dict[str, Player] = {}

    def _lock(self, session_id: str) -> threading.Lock:
        with self._registry:
            return self._locks.setdefault(session_id, threading.Lock())

    def _controller(self, session_id: str, play: Player | None = None) -> Controller:
        return Controller(self.graph, play=play or (lambda actions: None), thread=session_id)

    def status(self, session_id: str) -> dict[str, Any]:
        """Return the session's memory, with its mode filled in, plus the finale threshold."""
        snapshot = self._controller(session_id).snapshot()
        return {**snapshot, "mode": snapshot["mode"] or self.default_mode, "threshold": self.threshold}

    def subscribe(self, listener: Listener) -> Callable[[], None]:
        """Call `listener` with every Result; returns a function that unsubscribes it."""
        with self._registry:
            self._listeners.append(listener)

        def unsubscribe() -> None:
            with self._registry:
                if listener in self._listeners:
                    self._listeners.remove(listener)

        return unsubscribe

    def attach_output(self, session_id: str, play: Player) -> None:
        """Play this session's actions on a device, in addition to notifying listeners."""
        with self._registry:
            self._outputs[session_id] = play

    def dispatch(self, session_id: str, event: InputEvent) -> Result:
        """Run one event on one session and deliver the result to listeners and the attached output."""
        kind = event["kind"]
        with self._lock(session_id):
            collected: list[Any] = []
            controller = self._controller(session_id, collected.extend)
            if kind in ("reset", "mode_selected"):
                # Not Controller's reset: the session id must stay the same for the robot and open sockets.
                # A reset keeps the mode; choosing a mode is a reset into that mode.
                mode = event["value"] if kind == "mode_selected" else self.status(session_id)["mode"]
                self.graph.checkpointer.delete_thread(session_id)
                # Selecting the mode stands the browser's robot and the real one back up.
                message: str | None = controller.dispatch({"kind": "mode_selected", "value": mode})
                if kind == "reset":
                    message = "Session cleared."
            else:
                message = controller.dispatch(event)
            result = Result(
                event_id=str(uuid.uuid4()),
                session_id=session_id,
                kind=kind,
                actions=[(str(action[0]), action[1]) for action in collected],
                message=message,
                status=self.status(session_id),
            )
            with self._registry:
                listeners = list(self._listeners)
                output = self._outputs.get(session_id)
            for listener in listeners:
                try:
                    listener(result)
                except Exception:
                    log.exception("Listener failed for session %s", session_id)
            if output is not None and result.actions:
                # Still holding the session lock, so the robot never talks over itself.
                try:
                    output(list(result.actions))
                except Exception:
                    log.exception("Output failed for session %s; state is already saved", session_id)
            log.info(
                "session=%s kind=%s actions=%d fatigue=%s",
                session_id,
                kind,
                len(result.actions),
                result.status["fatigue_level"],
            )
            return result

    def dispatcher(self, session_id: str) -> Dispatch:
        """Return a dispatch function bound to one session, for an InputAdapter."""

        def dispatch(event: InputEvent) -> str | None:
            return self.dispatch(session_id, event).message

        return dispatch
