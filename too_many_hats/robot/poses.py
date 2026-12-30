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
    yaw: float = 0.0  # degrees; turns the head left and right
    lift: float = 0.0  # millimetres; raises the head


REST = (-0.17, 0.17)  # antennas at rest
UPRIGHT = Pose(0, 0, REST, 0.8)
HOME = Pose(0, 0, REST, 0.5)  # back to upright at the end of a gesture
CHEER_LEFT = Pose(-5, 15, (1.0, -1.0), 0.5)
CHEER_RIGHT = Pose(-5, -15, (-1.0, 1.0), 0.5)
LAUGH_UP = Pose(-12, 0, (0.5, -0.5), 0.2, lift=6)
LAUGH_DOWN = Pose(-3, 0, REST, 0.2, lift=-4)

POSES: dict[str, tuple[Pose, ...]] = {
    "upright": (UPRIGHT,),
    "head_tilt": (Pose(0, 15, (0.5, 0.5), 0.8),),
    "droop": (Pose(20, 0, (-1.5, 1.5), 1.0),),
    "lower_head": (Pose(35, 0, (-2.5, 2.5), 1.5),),
    "nod": (Pose(15, 0, REST, 0.4), HOME),
    "celebrate": (CHEER_LEFT, CHEER_RIGHT, CHEER_LEFT, CHEER_RIGHT, CHEER_LEFT, CHEER_RIGHT, UPRIGHT),
    # Crown: chin up, a slow look over the court from one side to the other.
    "regal": (Pose(-12, 0, (0.4, -0.4), 0.7, yaw=18), Pose(-12, 0, (0.4, -0.4), 1.1, yaw=-18), HOME),
    # Pirate: a rolling, side-to-side swagger.
    "swagger": (
        Pose(0, 14, (0.7, 0.7), 0.5, yaw=12),
        Pose(0, -14, (-0.7, -0.7), 0.6, yaw=-12),
        Pose(0, 14, (0.7, 0.7), 0.6, yaw=12),
        HOME,
    ),
    # Chef: head thrown back and to the side, a quick dip, like a chef's kiss.
    "flourish": (Pose(-14, 10, (0.9, -0.9), 0.4), Pose(6, -6, REST, 0.35), HOME),
    # Cowboy: a slow tip of the hat, held for a beat.
    "tip_hat": (Pose(18, 8, REST, 0.45), Pose(18, 8, REST, 0.3), HOME),
    # Engineer: look the site over, left then right, and a short nod of approval.
    "inspect": (Pose(8, 0, REST, 0.6, yaw=25), Pose(8, 0, REST, 0.8, yaw=-25), Pose(14, 0, REST, 0.3), HOME),
    # Santa: head back, shaking with a belly laugh.
    "belly_laugh": (LAUGH_UP, LAUGH_DOWN, LAUGH_UP, LAUGH_DOWN, LAUGH_UP, LAUGH_DOWN, HOME),
    # Default: a little perk-up, antennas out.
    "perk_up": (Pose(-6, 0, (0.5, -0.5), 0.3, lift=8), HOME),
}
