"""The controller: routes input events from any adapter to the graph.

It knows nothing about where events come from or where actions are played. It keeps a log of
the session's turns, and hands that log to a judge when asked to; the judge is passed in.
"""

import uuid
from typing import Any
from collections.abc import Callable

from too_many_hats.graph import HatState, step
from too_many_hats.adapters import Player, TerminalOutput, make_player
from too_many_hats.keyword_simulator import InputEvent


Turn = tuple[InputEvent, list[Any]]  # one event and the actions the graph answered with
Judge = Callable[[list[Turn], str], str]  # the log and the session's mode ("" for the default) -> a report


class Controller:
    """Routes input events from any adapter (keyboard, browser, NFC) to the graph."""

    def __init__(
        self, graph: Any, play: Player | None = None, thread: str | None = None, judge: Judge | None = None
    ) -> None:
        """Bind a graph to one session thread and one way of playing actions.

        `judge` answers the `eval` event from this controller's log; without one, `eval` only says so.
        """
        self.graph = graph
        self.play = play or make_player(TerminalOutput())
        self.thread = thread or str(uuid.uuid4())
        self.judge = judge
        # Every graph turn since the last reset or mode change, so a log is always one mode's session.
        self.log: list[Turn] = []

    def _turn(self, event: InputEvent, tag: str = "", question: str = "") -> HatState:
        state = step(self.graph, self.thread, tag=tag, question=question)
        self.log.append((event, list(state["actions"])))
        return state

    def dispatch(self, event: InputEvent) -> str | None:
        """Handle one event; return a message for the operator, if any."""
        kind, value = event["kind"], event["value"]
        if kind == "hat_placed":
            self.play(self._turn(event, tag=value)["actions"])
        elif kind == "hat_removed":
            if self._turn(event).get("active_hat"):
                return "The persona stays until another hat is shown."
            return "Hat removed."
        elif kind == "question":
            self.play(self._turn(event, question=value)["actions"])
        elif kind == "status":
            return self.status()
        elif kind == "eval":
            if self.judge is None:
                return "eval works in the terminal app (too-many-hats) only."
            return self.judge(self.log, self.snapshot()["mode"])
        elif kind == "mode_selected":
            state = step(self.graph, self.thread, mode=value)
            if state.get("mode") != value:
                return "Unknown mode. State unchanged."
            self.log = []
            self.play(state["actions"])
            return "Mode changed."
        elif kind == "reset":
            mode = self.snapshot()["mode"]
            self.thread = str(uuid.uuid4())
            self.log = []
            if mode:
                step(self.graph, self.thread, mode=mode)  # a reset clears the story, not the choice of demo
            return "Session cleared."
        return None

    def snapshot(self) -> dict[str, Any]:
        """Read session memory from the checkpoint without modifying it."""
        state = self.graph.get_state({"configurable": {"thread_id": self.thread}}).values
        return {
            "mode": state.get("mode") or "",  # "" means the graph's default mode
            "active_hat": state.get("active_hat") or "",
            "active_persona": state.get("active_persona") or "",
            "responsibilities": list(state.get("responsibilities") or []),
            "hat_history": list(state.get("hat_history") or []),
            "switch_count": state.get("switch_count") or 0,
            "fatigue_level": state.get("fatigue_level") or 0,
            "finale_delivered": bool(state.get("finale_delivered")),
        }

    def status(self) -> str:
        """Describe the session in three lines."""
        state = self.snapshot()
        return (
            f"Persona: {state['active_persona'] or 'none'}\n"
            f"Responsibilities: {', '.join(state['responsibilities']) or 'none'}\n"
            f"Fatigue: {state['fatigue_level']}"
        )
