"""What each posture means on a real Reachy Mini: head angles, antenna angles and how long to take.

One entry per `adapters.POSTURES` member; a test enforces the match. Tune the numbers here.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Pose:
    """A head and antenna target."""

    pitch: float  # degrees; meant to look down when positive (check in the 3D simulator, negate if not)
    roll: float  # degrees; leans the head sideways
    antennas: tuple[float, float]  # radians, (right, left)
    duration: float  # seconds the move takes


POSES: dict[str, Pose] = {
    "upright": Pose(0, 0, (-0.17, 0.17), 0.8),
    "head_tilt": Pose(0, 15, (0.5, 0.5), 0.8),
    "droop": Pose(20, 0, (-1.5, 1.5), 1.0),
    "lower_head": Pose(35, 0, (-2.5, 2.5), 1.5),
}
