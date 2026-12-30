import time
from reachy_mini import ReachyMini
from reachy_mini.utils import create_head_pose
with ReachyMini(port=8011, connection_mode="localhost_only", media_backend="no_media") as mini:
    for name, pitch, roll, ant in [("upright", 0, 0, [-0.17, 0.17]), ("head_tilt", 0, 15, [0.5, 0.5]), ("droop", 20, 0, [-1.5, 1.5]), ("lower_head", 35, 0, [-2.5, 2.5])]:
        t = time.time(); mini.goto_target(head=create_head_pose(pitch=pitch, roll=roll), antennas=ant, duration=0.8)
        print(name, "blocked for", round(time.time() - t, 2), "s")
