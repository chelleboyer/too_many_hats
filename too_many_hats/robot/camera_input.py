"""Input adapter for hats shown to the camera: looks at a frame, asks a classifier, reports hats.

Shaped like the NFC adapter: `HatSpotter` is the pure logic, `CameraInput` is the loop. The
frame source and the classifier are passed in, so this module needs neither the robot nor a
model to be tested. A hat seen by the camera is never "removed": whatever it switched on stays
until another hat is shown.
"""

import time
import logging
import threading
from typing import Any
from collections.abc import Mapping, Callable

from too_many_hats.vision import Classify
from too_many_hats.adapters import Dispatch
from too_many_hats.keyword_simulator import InputEvent


log = logging.getLogger(__name__)

FetchFrame = Callable[[], bytes | None]


class HatSpotter:
    """Turns a stream of looks into hat events. Pure logic, no I/O."""

    def __init__(self, confirm: int = 2) -> None:
        """Report a hat once it has been seen `confirm` times in a row."""
        self.confirm = confirm
        self._candidate = ""
        self._count = 0

    def update(self, seen: str) -> InputEvent | None:
        """Take one look ("" for no hat); return the event it causes, if any."""
        if not seen:
            self._candidate, self._count = "", 0
            return None
        self._count = self._count + 1 if seen == self._candidate else 1
        self._candidate = seen
        # Exactly at the count, so a hat held in view is reported once and not again.
        return {"kind": "hat_placed", "value": seen} if self._count == self.confirm else None

    def forget(self) -> None:
        """Start counting again, so a hat still in view is reported once more."""
        self._candidate, self._count = "", 0

    def retry(self) -> None:
        """Step back one look, so the next look at the same hat reports it again."""
        self._count = max(0, self.confirm - 1)


class CameraInput:
    """Looks at the camera until told to stop, dispatching a hat event when a hat is confirmed."""

    def __init__(
        self,
        fetch_frame: FetchFrame,
        classify: Classify,
        wardrobe: Callable[[], Mapping[str, str]],
        *,
        stop_event: threading.Event,
        interval: float = 1.0,
        confirm: int = 2,
        sleep: Callable[[float], Any] | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """Look every `interval` seconds; `wardrobe` returns the hats that count right now and their looks."""
        self.spotter = HatSpotter(confirm)
        self.fetch_frame = fetch_frame
        self.classify = classify
        self.wardrobe = wardrobe
        self.stop_event = stop_event
        self.interval = interval
        self._sleep = sleep or stop_event.wait  # waiting on the event makes stopping immediate
        self._clock = clock

    def run(self, dispatch: Dispatch) -> None:
        """Look until the stop event is set. One look at a time, so requests never overlap."""
        blind = False  # no frame from the camera
        failing = False  # the classifier is not answering
        undelivered = False
        while not self.stop_event.is_set():
            frame = None
            try:
                frame = self.fetch_frame()
            except Exception as exc:
                log.debug("Camera read failed: %s", exc)
            if frame is None:
                # Neither a hat nor no hat: a camera gap changes nothing.
                if not blind:
                    log.warning("The camera has no picture; still trying")
                    blind = True
                self._sleep(self.interval)
                continue
            if blind:
                log.info("The camera is back")
                blind = False

            started = self._clock()
            try:
                seen = self.classify(frame, self.wardrobe())
            except Exception as exc:
                if not failing:
                    log.warning("Could not recognise the picture (%s); still trying", exc)
                    failing = True
                self._sleep(self.interval)
                continue
            took = self._clock() - started
            if failing:
                log.info("Recognition is working again")
                failing = False
            log.debug("camera saw %s in %.2fs", seen or "no hat", took)

            event = self.spotter.update(seen)
            if event is not None:
                log.info("camera confirmed %s (last look took %.2fs)", seen, took)
                try:
                    dispatch(event)
                except Exception:
                    self.spotter.retry()  # the next look at the same hat sends it again
                    if not undelivered:
                        log.exception("Could not deliver %s; retrying", event["value"])
                        undelivered = True
                else:
                    undelivered = False
            self._sleep(self.interval)
