"""Too Many Hats: application controller and terminal entry point.

Optional environment variables:
  HATS_THRESHOLD      activations before the finale (default 3)
  HATS_MODEL          e.g. "anthropic:claude-haiku-4-5" (needs `pip install langchain`
                      plus the provider package); unset uses built-in templates
  OPENROUTER_API_KEY  enables the `eval` command (see evaluate.py)
"""

import os
import time
import uuid

from evaluate import evaluate
from graph import HATS, build_graph, step
from keyword_simulator import InputEvent, run_simulator


def play(actions: list) -> None:
    """Terminal output adapter. The robot adapter will replace this function."""
    for kind, value in actions:
        if kind == "say":
            print(value)
        elif kind == "move":
            print(f"[{value}]")
        elif kind == "pause":
            time.sleep(value)


class Controller:
    """Routes input events from any adapter (keyboard now, NFC later) to the graph."""

    def __init__(self, graph, play=play):
        self.graph = graph
        self.play = play
        self.thread = str(uuid.uuid4())
        self.log = []  # (event, actions) per graph turn this session; `eval` judges it

    def dispatch(self, event: InputEvent) -> str | None:
        kind, value = event["kind"], event["value"]
        if kind in ("hat_placed", "hat_removed", "question"):
            tag, question = (value, "") if kind == "hat_placed" else ("", value)
            actions = step(self.graph, self.thread, tag=tag, question=question)["actions"]
            self.log.append((event, actions))
            self.play(actions)
            return "Hat removed." if kind == "hat_removed" else None
        if kind == "status":
            return self.status()
        if kind == "eval":
            return evaluate(self.log, HATS)
        if kind == "reset":
            self.thread = str(uuid.uuid4())
            self.log = []
            return "Session cleared."
        return None

    def status(self) -> str:
        """Read the checkpoint without modifying it."""
        state = self.graph.get_state({"configurable": {"thread_id": self.thread}}).values
        return (
            f"Persona: {state.get('active_persona') or 'none'}\n"
            f"Responsibilities: {', '.join(state.get('responsibilities', [])) or 'none'}\n"
            f"Fatigue: {state.get('fatigue_level', 0)}"
        )


def main() -> None:
    model = None
    if os.getenv("HATS_MODEL"):
        from langchain.chat_models import init_chat_model

        model = init_chat_model(os.environ["HATS_MODEL"])
    graph = build_graph(threshold=int(os.getenv("HATS_THRESHOLD", "3")), model=model)
    run_simulator(Controller(graph).dispatch, HATS)


if __name__ == "__main__":
    main()
