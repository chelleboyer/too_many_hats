"""Driving the Reachy Mini conversation app's personalities from a hat.

The conversation app (Reachy Mini's main app) holds a spoken conversation in one of its
personalities and accepts commands on a local WebSocket. This module is a small client for
that: it lists personalities, creates the ones our hats need, and applies one when a hat is
shown. It does not import the conversation app; it only speaks its JSON-RPC protocol.

A hat names the personality it switches on with `personality` in `hats.json` (for example the
pirate hat and the app's own `captain_circuit`). A hat without one gets a personality of its
own, `hat_<name>`, created in the app from the hat's persona, style and greeting.
"""

import json
import logging
import itertools
import threading
from typing import Any

from too_many_hats.hats import Hats
from too_many_hats.vision import Classify
from too_many_hats.keyword_simulator import InputEvent
from too_many_hats.robot.camera_input import FetchFrame, CameraInput


log = logging.getLogger(__name__)

USER_PERSONALITIES = "user_personalities"  # where the app keeps personalities it did not ship with
ANSWER_TIMEOUT = 30.0


class ConversationAppError(RuntimeError):
    """The conversation app could not be reached or refused a request."""


def _connect(url: str) -> Any:
    from websockets.sync.client import connect  # imported here: only the hat spotter needs it

    return connect(url, open_timeout=5)


class ConversationApp:
    """One request at a time to the conversation app's `/rpc` WebSocket."""

    def __init__(self, url: str, *, connect: Any = _connect) -> None:
        """Remember where the app listens; each call opens its own short connection."""
        self.url = url
        self._connect = connect
        self._ids = itertools.count(1)

    def call(self, method: str, params: dict[str, Any] | None = None) -> Any:
        """Send one request and return its result; raises ConversationAppError on any failure."""
        token = f"hats-{next(self._ids)}"
        request = {"jsonrpc": "2.0", "id": token, "method": method, "params": params or {}}
        try:
            with self._connect(self.url) as socket:
                socket.send(json.dumps(request))
                while True:
                    # The app also pushes notifications (sound levels, transcripts); skip to our answer.
                    frame = json.loads(socket.recv(timeout=ANSWER_TIMEOUT))
                    if frame.get("id") == token:
                        break
        except Exception as exc:
            raise ConversationAppError(f"The conversation app at {self.url} did not answer {method}: {exc}") from exc
        if "error" in frame:
            error = frame["error"] or {}
            reason = (error.get("data") or {}).get("reason") or error.get("message") or "unknown error"
            raise ConversationAppError(f"The conversation app refused {method}: {reason}")
        return frame.get("result")

    def personalities(self) -> list[str]:
        """Return the names of every personality the app has."""
        return [str(name) for name in self.call("personalities.list").get("choices", [])]


def hat_instructions(name: str, hat: dict[str, Any]) -> str:
    """Write the character description the conversation app is given for a hat."""
    character = hat.get("style") or f"a {hat['persona']}"
    lines = [
        f"You are Reachy Mini, a small robot, and you have just put on a {hat.get('look') or name + ' hat'}.",
        f"While you wear it you are {hat['persona']}: {character}.",
    ]
    if hat.get("delivery"):
        lines.append(f"How you sound: {hat['delivery']}")
    lines += [
        "Stay in character in everything you say. You speak English by default and only switch languages when asked.",
        "Keep answers to one or two short sentences, full of character.",
    ]
    return "\n".join(lines)


def cast(app: ConversationApp, hats: Hats) -> dict[str, str]:
    """Return which personality each hat switches on, creating the ones the app does not have yet."""
    existing = set(app.personalities())
    roles: dict[str, str] = {}
    for name, hat in hats.items():
        wanted = hat.get("personality")
        if wanted:
            if wanted in existing:
                roles[name] = wanted
            else:
                log.warning(
                    "Hat %s wants personality %r, which the app does not have; the hat is ignored", name, wanted
                )
            continue
        own = f"hat_{name}"
        payload = {"name": own, "instructions": hat_instructions(name, hat), "overwrite": True}
        if hat.get("greeting") or hat.get("intro"):
            payload["greeting"] = hat.get("greeting") or hat.get("intro")
        saved = app.call("personalities.save", payload)
        roles[name] = str((saved or {}).get("value") or f"{USER_PERSONALITIES}/{own}")
        log.info("Personality %s is ready for the %s hat", roles[name], name)
    return roles


class PersonaSwitcher:
    """Takes hat events and applies the matching personality in the conversation app."""

    def __init__(self, app: ConversationApp, roles: dict[str, str]) -> None:
        """`roles` maps a hat name to the personality it switches on."""
        self.app = app
        self.roles = roles

    def __call__(self, event: InputEvent) -> str | None:
        """Apply the hat's personality; other events are ignored. Raises if the app refuses."""
        if event["kind"] != "hat_placed" or event["value"] not in self.roles:
            return None
        personality = self.roles[event["value"]]
        answer = self.app.call("personalities.apply", {"name": personality})
        status = str((answer or {}).get("status") or "applied")
        log.info("%s hat -> personality %s (%s)", event["value"], personality, status)
        return status


def watch_hats(
    fetch_frame: FetchFrame,
    classify: Classify,
    hats: Hats,
    app: ConversationApp,
    *,
    stop_event: threading.Event,
    interval: float = 1.0,
    confirm: int = 2,
    retry: float = 2.0,
) -> None:
    """Wait for the conversation app, cast the hats, then switch personality by hat until stopped.

    The app may still be starting when this begins, so casting is retried every `retry` seconds.
    """
    roles: dict[str, str] | None = None
    waiting = False
    while roles is None and not stop_event.is_set():
        try:
            roles = cast(app, hats)
        except ConversationAppError as exc:
            if not waiting:
                log.info("Waiting for the conversation app (%s)", exc)
                waiting = True
            stop_event.wait(retry)
    if roles is None:
        return
    looks = {name: hats[name].get("look") or f"a {name} hat" for name in roles}
    log.info("Watching for hats: %s", ", ".join(f"{name} -> {role}" for name, role in roles.items()))
    camera = CameraInput(
        fetch_frame, classify, lambda: looks, stop_event=stop_event, interval=interval, confirm=confirm
    )
    camera.run(PersonaSwitcher(app, roles))
