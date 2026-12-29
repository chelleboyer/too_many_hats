"""Output adapter for a Reachy Mini: postures become head and antenna moves, lines become speech.

Works the same against the real robot and the SDK's simulator daemon.
"""

import time
import logging
from typing import Any
from collections.abc import Callable

from too_many_hats.robot.poses import POSES, Pose
from too_many_hats.robot.speech import Speaker


log = logging.getLogger(__name__)

MOVE_ATTEMPTS = 3
BUSY_WAIT = 0.3  # seconds between attempts while another move is running
SPEECH_TAIL = 0.2  # seconds of silence after a clip, so lines do not run together


def _sdk_head_pose(**kwargs: Any) -> Any:
    from reachy_mini.utils import create_head_pose

    return create_head_pose(**kwargs)


class ReachyOutput:
    """Performs actions on a `ReachyMini`. Every method blocks until the action is finished."""

    def __init__(
        self,
        mini: Any,
        speaker: Speaker | None,
        *,
        voice: Callable[[], str] | None = None,
        head_pose: Callable[..., Any] | None = None,
        sleep: Callable[[float], Any] = time.sleep,
    ) -> None:
        """Wrap a connected robot. `speaker=None` turns speech off.

        `voice` returns the hat that is speaking, for speakers with a voice per hat; the other
        arguments are for tests.
        """
        self.mini = mini
        self.speaker = speaker
        self._voice = voice or (lambda: "")
        self._head_pose = head_pose or _sdk_head_pose
        self._sleep = sleep

    def move(self, posture: str) -> None:
        """Play a posture's keyframes on the head and antennas, waiting for each to finish."""
        poses = POSES.get(posture)
        if poses is None:
            log.warning("Unknown posture %r ignored", posture)
            return
        for pose in poses:
            self._goto(pose, posture)  # a keyframe skipped because the robot is busy does not stop the rest

    def _goto(self, pose: Pose, posture: str) -> None:
        head = self._head_pose(pitch=pose.pitch, roll=pose.roll, yaw=pose.yaw, z=pose.lift, mm=True, degrees=True)
        for attempt in range(1, MOVE_ATTEMPTS + 1):
            try:
                self.mini.goto_target(head=head, antennas=list(pose.antennas), duration=pose.duration)
                return
            except Exception as exc:
                # Matched by name so this module never has to import the SDK.
                if type(exc).__name__ != "MoveBusyError":
                    raise
                if attempt == MOVE_ATTEMPTS:
                    log.warning("Robot still busy after %d attempts; skipped posture %s", MOVE_ATTEMPTS, posture)
                    return
                self._sleep(BUSY_WAIT)

    def say(self, text: str) -> None:
        """Speak a line through the robot's speaker and wait for it to end."""
        if self.speaker is None:
            log.info("Speech is off; would say: %s", text)
            return
        path, seconds = self.speaker.synthesize(text, self._voice())
        self.mini.media.play_sound(str(path))  # returns at once, so wait out the clip ourselves
        self._sleep(seconds + SPEECH_TAIL)

    def pause(self, seconds: float) -> None:
        """Hold still."""
        self._sleep(seconds)
