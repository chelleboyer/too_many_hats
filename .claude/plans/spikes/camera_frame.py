"""Spike: does the robot's camera give a JPEG once a second? Sends no motion commands.

Needs Reachy Mini Control (the daemon) already running. Never start a second daemon for this.

    .venv/Scripts/python .claude/plans/spikes/camera_frame.py

Good result: five non-zero sizes, each in well under a second, and a viewable frame.jpg.
"""

import time
import tempfile
from pathlib import Path

from reachy_mini import ReachyMini


with ReachyMini() as mini:
    jpeg = None
    for look in range(5):
        started = time.monotonic()
        jpeg = mini.media.get_frame_jpeg()
        print(f"look {look + 1}: {len(jpeg) if jpeg else 0} bytes in {time.monotonic() - started:.2f}s")
        time.sleep(1)
    if jpeg:
        path = Path(tempfile.gettempdir()) / "too_many_hats_frame.jpg"
        path.write_bytes(jpeg)
        print(f"last frame saved to {path}")
    else:
        print("NO FRAME: the camera adapter cannot work this way; tell the planner")
