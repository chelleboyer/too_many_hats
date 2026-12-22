"""What each posture means on a real Reachy Mini: head angles, antenna angles and how long to take.

One entry per `adapters.POSTURES` member; a test enforces the match. Each entry is one or more
keyframes played in order: a resting posture has one, a gesture has several and ends upright.
Tune the numbers here.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Pose:
    """A head and antenna target."""

    pitch: float  # degrees; meant to look down when positive (check in the 3D simulator, negate if not)
    roll: float  # degrees; leans the head sideways
    antennas: tuple[float, float]  # radians, (right, left)
    duration: float  # seconds the move takes


UPRIGHT = Pose(0, 0, (-0.17, 0.17), 0.8)
CHEER_LEFT = Pose(-5, 15, (1.0, -1.0), 0.5)
CHEER_RIGHT = Pose(-5, -15, (-1.0, 1.0), 0.5)

POSES: dict[str, tuple[Pose, ...]] = {
    "upright": (UPRIGHT,),
    "head_tilt": (Pose(0, 15, (0.5, 0.5), 0.8),),
    "droop": (Pose(20, 0, (-1.5, 1.5), 1.0),),
    "lower_head": (Pose(35, 0, (-2.5, 2.5), 1.5),),
    "nod": (Pose(15, 0, (-0.17, 0.17), 0.4), Pose(0, 0, (-0.17, 0.17), 0.5)),
    "celebrate": (CHEER_LEFT, CHEER_RIGHT, CHEER_LEFT, CHEER_RIGHT, CHEER_LEFT, CHEER_RIGHT, UPRIGHT),
}
