"""The controller: routes input events from any adapter to the graph.

It knows nothing about where events come from or where actions are played.
"""

import uuid
from typing import Any

from too_many_hats.graph import step
from too_many_hats.adapters import Player, TerminalOutput, make_player
from too_many_hats.keyword_simulator import InputEvent


class Controller:
    """Routes input events from any adapter (keyboard, browser, NFC) to the graph."""

    def __init__(self, graph: Any, play: Player | None = None, thread: str | None = None) -> None:
        """Bind a graph to one session thread and one way of playing actions."""
        self.graph = graph
        self.play = play or make_player(TerminalOutput())
        self.thread = thread or str(uuid.uuid4())

    def dispatch(self, event: InputEvent) -> str | None:
        """Handle one event; return a message for the operator, if any."""
        kind, value = event["kind"], event["value"]
        if kind == "hat_placed":
            self.play(step(self.graph, self.thread, tag=value)["actions"])
        elif kind == "hat_removed":
            if step(self.graph, self.thread).get("active_hat"):
                return "The persona stays until another hat is shown."
            return "Hat removed."
        elif kind == "question":
            self.play(step(self.graph, self.thread, question=value)["actions"])
        elif kind == "status":
            return self.status()
        elif kind == "mode_selected":
            state = step(self.graph, self.thread, mode=value)
            if state.get("mode") != value:
                return "Unknown mode. State unchanged."
            self.play(state["actions"])
            return "Mode changed."
        elif kind == "reset":
            mode = self.snapshot()["mode"]
            self.thread = str(uuid.uuid4())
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
