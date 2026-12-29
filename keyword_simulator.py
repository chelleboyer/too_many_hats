"""Keyboard input adapter: turns typed keywords into normalized input events.

Standard library only. The NFC adapter will emit the same InputEvent shape,
so the controller and graph never know where a hat came from.
"""

from typing import Callable, Collection, Literal, TypedDict


class InputEvent(TypedDict):
    kind: Literal["hat_placed", "hat_removed", "question", "status", "eval", "reset", "quit", "invalid"]
    value: str


def parse_keyword(raw: str, hats: Collection[str]) -> InputEvent:
    """Exact match, ignoring case and surrounding whitespace. No LLM involved."""
    raw = raw.strip()
    keyword = raw.casefold()
    if keyword in hats:
        return {"kind": "hat_placed", "value": keyword}
    if keyword == "remove":
        return {"kind": "hat_removed", "value": ""}
    if keyword in {"status", "eval", "reset", "quit"}:
        return {"kind": keyword, "value": ""}
    if keyword.startswith("ask ") and raw[4:].strip():
        return {"kind": "question", "value": raw[4:].strip()}
    return {"kind": "invalid", "value": raw}


def run_simulator(dispatch: Callable[[InputEvent], str | None], hats: Collection[str]) -> None:
    print(f"{' | '.join(hats)} | remove | status | eval | reset | quit")
    print("Use ask <question> to talk to the active persona.")
    while True:
        try:
            event = parse_keyword(input("Hat command > "), hats)
        except (EOFError, KeyboardInterrupt):
            break
        if event["kind"] == "quit":
            break
        if event["kind"] == "invalid":
            print("Unknown command. State unchanged.")
            continue
        result = dispatch(event)
        if result is not None:
            print(result)
