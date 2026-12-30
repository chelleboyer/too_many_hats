"""Input adapter for real hats: polls the Reachy Mini daemon's NFC reader and reports hats on and off.

The daemon owns the reader; this module only asks it what tag is present. A hat's tag
carries the hat's name as text (written with `too-many-hats-tags write <hat>`).
"""

import logging
import threading
from typing import Any
from collections.abc import Callable, Collection

from too_many_hats.adapters import Dispatch
from too_many_hats.keyword_simulator import InputEvent


log = logging.getLogger(__name__)

FETCH_TIMEOUT = 2.0

FetchTag = Callable[[], dict[str, Any]]


class TagTracker:
    """Turns a stream of tag readings into hat events. Pure logic, no I/O."""

    def __init__(self, hats: Collection[str], absent_polls: int = 3) -> None:
        """Track hats named in `hats`; a hat is off after `absent_polls` empty readings in a row."""
        self.hats = hats
        self.absent_polls = absent_polls
        self.current = ""
        self._absent = 0
        self._warned: set[str] = set()

    def update(self, tag: dict[str, Any]) -> InputEvent | None:
        """Take one reading; return the event it causes, if any."""
        if not tag.get("present"):
            self._absent += 1
            if self.current and self._absent >= self.absent_polls:
                self.current = ""
                return {"kind": "hat_removed", "value": ""}
            return None

        self._absent = 0
        content = tag.get("content")
        name = content.strip().casefold() if isinstance(content, str) else ""
        if name not in self.hats:
            # An unknown tag never removes the current hat.
            uid = str(tag.get("uid"))
            if uid not in self._warned:
                self._warned.add(uid)
                log.warning(
                    "Ignoring NFC tag %s: content %r is not a known hat (reader says: %s)",
                    uid,
                    content,
                    tag.get("error") or "no error",
                )
            return None
        if name == self.current:
            return None
        self.current = name
        return {"kind": "hat_placed", "value": name}

    def forget(self) -> None:
        """Forget the current hat, so a hat still on the reader is reported as placed again."""
        self.current = ""
        self._absent = 0


class NfcInput:
    """Polls a tag source until told to stop, dispatching hat events as they happen."""

    def __init__(
        self,
        hats: Collection[str],
        fetch_tag: FetchTag,
        *,
        stop_event: threading.Event,
        interval: float = 0.25,
        absent_polls: int = 3,
        sleep: Callable[[float], Any] | None = None,
    ) -> None:
        """Poll `fetch_tag` every `interval` seconds until `stop_event` is set."""
        self.tracker = TagTracker(hats, absent_polls)
        self.fetch_tag = fetch_tag
        self.stop_event = stop_event
        self.interval = interval
        self._sleep = sleep or stop_event.wait  # waiting on the event makes stopping immediate

    def run(self, dispatch: Dispatch) -> None:
        """Poll until the stop event is set. A reader outage is logged once and waited out."""
        down = False
        undelivered = False
        while not self.stop_event.is_set():
            try:
                tag = self.fetch_tag()
            except Exception as exc:
                # Neither present nor absent: an outage must not take the hat off.
                if not down:
                    log.warning("NFC reader unreachable (%s); retrying", exc)
                    down = True
            else:
                if down:
                    log.info("NFC reader is back")
                    down = False
                before = self.tracker.current
                event = self.tracker.update(tag) if isinstance(tag, dict) else None
                if event is not None:
                    try:
                        dispatch(event)
                    except Exception:
                        # Put the tracker back so the next poll sends the event again.
                        self.tracker.current = before
                        if not undelivered:
                            log.exception("Could not deliver %s; retrying", event["kind"])
                            undelivered = True
                    else:
                        undelivered = False
            self._sleep(self.interval)


def daemon_tag_fetcher(daemon_url: str, *, transport: Any = None) -> FetchTag:
    """Return a function that asks the daemon which tag is on the reader."""
    import httpx  # imported here so the web app works without the robot extra

    client = httpx.Client(base_url=daemon_url, timeout=FETCH_TIMEOUT, transport=transport)

    def fetch() -> dict[str, Any]:
        response = client.get("/api/nfc/tag")
        response.raise_for_status()
        tag: dict[str, Any] = response.json()
        return tag

    return fetch


def nfc_status(daemon_url: str, *, transport: Any = None) -> dict[str, Any]:
    """Ask the daemon whether an NFC reader is connected and switched on."""
    import httpx

    with httpx.Client(base_url=daemon_url, timeout=FETCH_TIMEOUT, transport=transport) as client:
        response = client.get("/api/nfc/status")
        response.raise_for_status()
        status: dict[str, Any] = response.json()
        return status
