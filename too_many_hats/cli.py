"""Terminal entry point: one in-memory session driven from the keyboard.

Environment variables are described in the README. The terminal app does not open the SQLite file.
"""

import sys

from too_many_hats.hats import all_hats
from too_many_hats.graph import MODES, build_graph
from too_many_hats.config import Settings, build_model, configure_logging
from too_many_hats.adapters import KeyboardInput
from too_many_hats.evaluate import Turn, evaluate
from too_many_hats.controller import Controller


def main() -> None:
    """Run the keyboard simulation until `quit`."""
    try:
        settings = Settings.from_env()
        model = build_model(settings)
    except (ValueError, RuntimeError) as exc:
        print(exc, file=sys.stderr)
        sys.exit(2)
    configure_logging(settings.log_level)
    graph = build_graph(threshold=settings.threshold, model=model, default_mode=settings.mode)
    default_mode = settings.mode or next(iter(MODES))

    def judge(log: list[Turn], mode: str) -> str:
        # `eval`: the only time a session leaves the machine, and only with OPENROUTER_API_KEY set.
        return evaluate(log, MODES[mode or default_mode], settings.openrouter_key)

    KeyboardInput(all_hats(MODES)).run(Controller(graph, judge=judge).dispatch)
