"""Input and output adapters: the only place terminal or hardware code lives.

An input adapter turns a device into `InputEvent`s; an output adapter performs the
graph's `say`, `move` and `pause` actions. This module holds the interfaces and the
rehearsal devices (terminal, keyboard, scripted, recording). The robot's adapters
are in `too_many_hats.robot` and are wired by the robot app, not registered here.
"""

import time
import logging
from typing import Any, Protocol
from collections.abc import Callable, Iterable, Collection

from too_many_hats.keyword_simulator import InputEvent, run_simulator


log = logging.getLogger(__name__)

# Every ("move", x) the graph can emit. The first four are resting postures; the rest are gestures,
# which play and end upright.
RESTING = ("upright", "head_tilt", "droop", "lower_head")
GESTURES = ("nod", "celebrate", "regal", "swagger", "flourish", "tip_hat", "inspect", "belly_laugh", "perk_up")
POSTURES = RESTING + GESTURES

Dispatch = Callable[[InputEvent], str | None]
Player = Callable[[list[Any]], None]


class OutputAdapter(Protocol):
    """A device that performs actions. Each call blocks until the action is done."""

    def say(self, text: str) -> None:
        """Speak one line."""

    def move(self, posture: str) -> None:
        """Take one of `POSTURES`."""

    def pause(self, seconds: float) -> None:
        """Hold still for a while."""


class InputAdapter(Protocol):
    """A device that produces input events."""

    def run(self, dispatch: Dispatch) -> None:
        """Feed events to `dispatch`; blocks until the input source ends."""


def make_player(output: OutputAdapter) -> Player:
    """Return a function that plays an action list on `output`, one action at a time."""

    def play(actions: list[Any]) -> None:
        for kind, value in actions:
            try:
                if kind == "say":
                    output.say(value)
                elif kind == "move":
                    output.move(value)
                elif kind == "pause":
                    output.pause(value)
                else:
                    log.warning("Unknown action kind %r skipped", kind)
            except Exception:
                # One failed action must not skip the ones after it (the head drop, the finale).
                log.exception("Output failed on %s action; continuing", kind)

    return play


class TerminalOutput:
    """Prints speech and postures; the stand-in for the robot's body."""

    def say(self, text: str) -> None:
        """Print the line."""
        print(text)

    def move(self, posture: str) -> None:
        """Print the posture in brackets."""
        print(f"[{posture}]")

    def pause(self, seconds: float) -> None:
        """Sleep."""
        time.sleep(seconds)


class RecordingOutput:
    """Fake robot: remembers every action in `played` and never sleeps."""

    def __init__(self) -> None:
        """Start with nothing played."""
        self.played: list[tuple[str, Any]] = []

    def say(self, text: str) -> None:
        """Record the line."""
        self.played.append(("say", text))

    def move(self, posture: str) -> None:
        """Record the posture."""
        self.played.append(("move", posture))

    def pause(self, seconds: float) -> None:
        """Record the pause without waiting."""
        self.played.append(("pause", seconds))


class KeyboardInput:
    """Typed keywords from the terminal."""

    def __init__(self, hats: Collection[str]) -> None:
        """Remember which hat names are valid keywords."""
        self.hats = hats

    def run(self, dispatch: Dispatch) -> None:
        """Prompt until `quit` or end of input."""
        run_simulator(dispatch, self.hats)


class ScriptedInput:
    """Fake NFC reader: dispatches a fixed list of events in order."""

    def __init__(self, events: Iterable[InputEvent]) -> None:
        """Remember the script."""
        self.events = list(events)

    def run(self, dispatch: Dispatch) -> None:
        """Dispatch every scripted event, then return."""
        for event in self.events:
            dispatch(event)


# Rehearsal devices only. The robot app wires NfcInput and ReachyOutput directly (they need the robot).
INPUTS: dict[str, Callable[[Collection[str]], InputAdapter] | None] = {"none": None, "keyboard": KeyboardInput}
OUTPUTS: dict[str, Callable[[], OutputAdapter] | None] = {"none": None, "terminal": TerminalOutput}
