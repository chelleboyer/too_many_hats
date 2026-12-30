"""The story on a simulated Reachy Mini. Needs a simulator daemon already running.

reachy-mini-daemon --mockup-sim --no-nfc --no-media --headless --fastapi-port 8011
HATS_SIM_PORT=8011 python -m pytest -m sim -q --no-cov
"""

import os
import time

import pytest
from wardrobe import TEST_HATS, TEST_MODES

from too_many_hats.hub import SessionHub
from too_many_hats.graph import build_graph
from too_many_hats.adapters import make_player
from too_many_hats.robot.poses import POSES
from too_many_hats.robot.reachy_output import ReachyOutput


pytestmark = pytest.mark.sim


@pytest.fixture
def mini():
    port = os.environ.get("HATS_SIM_PORT")
    if not port:
        pytest.skip("HATS_SIM_PORT is not set")
    httpx = pytest.importorskip("httpx")
    reachy_mini = pytest.importorskip("reachy_mini")
    try:
        httpx.get(f"http://127.0.0.1:{port}/api/daemon/status", timeout=2).raise_for_status()
    except httpx.HTTPError:
        pytest.skip(f"no simulator daemon answers on port {port}")
    with reachy_mini.ReachyMini(port=int(port), connection_mode="localhost_only", media_backend="no_media") as mini:
        yield mini


def test_the_story_plays_on_the_simulator(mini, caplog):
    pauses = []
    output = ReachyOutput(mini, speaker=None)
    output.pause = pauses.append  # the three-second pause is not what is being measured
    hub = SessionHub(build_graph(modes=TEST_MODES), threshold=3)
    hub.attach_output("robot", make_player(output))

    started = time.monotonic()
    with caplog.at_level("WARNING"):
        for hat in TEST_HATS:
            hub.dispatch("robot", {"kind": "hat_placed", "value": hat})
    elapsed = time.monotonic() - started

    assert pauses == [3]
    assert [record for record in caplog.records if record.name.startswith("too_many_hats")] == []
    # The moves really ran and each one blocked until it finished.
    assert elapsed >= 0.9 * sum(POSES[name][0].duration for name in ("upright", "head_tilt", "droop", "lower_head"))
