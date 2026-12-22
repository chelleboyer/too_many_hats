"""The NFC input adapter against scripted tag readings. No network, no reader."""

import json
import threading
from pathlib import Path

import httpx
import pytest
from wardrobe import TEST_HATS, TEST_MODES

from too_many_hats.hub import SessionHub
from too_many_hats.graph import FINALE, build_graph
from too_many_hats.adapters import InputAdapter, RecordingOutput, make_player
from too_many_hats.robot.nfc_input import NfcInput, TagTracker, nfc_status, daemon_tag_fetcher


CAPTURED = json.loads((Path(__file__).parent / "fixtures" / "daemon_responses.json").read_text(encoding="utf-8"))
EMPTY = CAPTURED["GET /api/nfc/tag"]["nfc_tag_empty"]
PRESENT = CAPTURED["GET /api/nfc/tag"]["nfc_tag_present_example"]
DISABLED = CAPTURED["GET /api/nfc/status"]["reader_disabled"]


def tag(content, uid="04AA", **extra):
    return {**PRESENT, "uid": uid, "content": content, **extra}


def placed(name):
    return {"kind": "hat_placed", "value": name}


REMOVED = {"kind": "hat_removed", "value": ""}


def poll(readings, hats=TEST_HATS, absent_polls=3, dispatch=None):
    """Run NfcInput over a fixed sequence of readings (an Exception instance is raised)."""
    stop = threading.Event()
    script = list(readings)
    events = []

    def fetch():
        reading = script.pop(0)
        if not script:
            stop.set()  # this is the last reading
        if isinstance(reading, Exception):
            raise reading
        return reading

    reader = NfcInput(hats, fetch, stop_event=stop, interval=0.25, absent_polls=absent_polls, sleep=lambda s: None)
    reader.run(dispatch or events.append)
    return events


def test_empty_reader_produces_nothing():
    assert poll([EMPTY] * 10) == []


def test_a_hat_is_placed_once_however_long_it_stays():
    assert poll([EMPTY, tag("crown"), tag("crown"), tag("crown")]) == [placed("crown")]


def test_tag_text_is_normalised():
    assert poll([tag("  Crown\n")]) == [placed("crown")]


def test_a_tag_present_on_the_first_poll_is_placed():
    assert poll([PRESENT]) == [placed("crown")]


def test_a_brief_gap_is_debounced():
    assert poll([tag("crown"), EMPTY, EMPTY, tag("crown"), EMPTY, EMPTY]) == [placed("crown")]


def test_three_empty_polls_remove_the_hat():
    assert poll([tag("crown"), EMPTY, EMPTY, EMPTY, EMPTY, EMPTY]) == [placed("crown"), REMOVED]


def test_the_debounce_length_is_configurable():
    assert poll([tag("crown"), EMPTY], absent_polls=1) == [placed("crown"), REMOVED]


def test_swapping_hats_without_a_gap_is_just_a_new_hat():
    assert poll([tag("crown"), tag("pirate", uid="04BB")]) == [placed("crown"), placed("pirate")]


@pytest.mark.parametrize(
    "stranger",
    [
        tag("sombrero", uid="04CC"),
        tag("", uid="04CC"),
        tag(None, uid="04CC", blank=True),
        tag(None, uid="04CC", readable=False, error="not NDEF"),
    ],
)
def test_unknown_tags_are_ignored_and_never_remove_the_hat(stranger, caplog):
    events = poll([tag("crown"), stranger, stranger, stranger, stranger, tag("crown")])
    assert events == [placed("crown")]
    assert caplog.text.count("Ignoring NFC tag 04CC") == 1


def test_an_outage_loses_nothing_and_is_logged_once(caplog):
    down = httpx.ConnectError("daemon is down")
    with caplog.at_level("INFO", logger="too_many_hats.robot.nfc_input"):
        events = poll([tag("crown"), down, down, down, down, tag("crown"), tag("pirate")])
    assert events == [placed("crown"), placed("pirate")]
    assert caplog.text.count("NFC reader unreachable") == 1
    assert caplog.text.count("NFC reader is back") == 1


def test_a_reading_that_is_not_an_object_is_skipped():
    assert poll([["not", "a", "tag"], tag("crown")]) == [placed("crown")]


def test_tracker_remembers_the_current_hat():
    tracker = TagTracker(TEST_HATS)
    assert tracker.update(tag("chef")) == placed("chef")
    assert tracker.current == "chef"
    assert [tracker.update(EMPTY) for _ in range(3)] == [None, None, REMOVED]
    assert tracker.current == ""
    assert tracker.update(EMPTY) is None


def test_stop_event_ends_the_loop_and_default_sleep_waits_on_it():
    stop = threading.Event()
    reader = NfcInput(TEST_HATS, lambda: (stop.set(), EMPTY)[1], stop_event=stop, interval=30)
    adapter: InputAdapter = reader
    thread = threading.Thread(target=adapter.run, args=(lambda event: None,))
    thread.start()
    thread.join(5)
    assert not thread.is_alive()


def test_daemon_fetcher_and_status_read_the_daemon_routes():
    seen = []

    def handler(request):
        seen.append(request.url.path)
        if request.url.path == "/api/nfc/tag":
            return httpx.Response(200, json=EMPTY if len(seen) == 1 else PRESENT)
        return httpx.Response(200, json=DISABLED)

    transport = httpx.MockTransport(handler)
    fetch = daemon_tag_fetcher("http://daemon.test", transport=transport)
    assert fetch() == EMPTY
    assert fetch()["content"] == "crown"
    assert nfc_status("http://daemon.test", transport=transport)["error_code"] == "DISABLED"
    assert seen == ["/api/nfc/tag", "/api/nfc/tag", "/api/nfc/status"]


def test_daemon_fetcher_raises_on_an_error_status():
    fetch = daemon_tag_fetcher("http://daemon.test", transport=httpx.MockTransport(lambda r: httpx.Response(503)))
    with pytest.raises(httpx.HTTPStatusError):
        fetch()


def test_real_hats_reach_the_finale_through_the_hub():
    hub = SessionHub(build_graph(modes=TEST_MODES), threshold=3)
    robot = RecordingOutput()
    hub.attach_output("robot", make_player(robot))
    gap = [EMPTY] * 3
    readings = [tag("crown"), tag("crown"), *gap, tag("pirate", uid="04BB"), *gap, tag("chef", uid="04DD")]
    poll(readings, dispatch=hub.dispatcher("robot"))
    assert robot.played[-1] == ("say", FINALE)
    status = hub.status("robot")
    assert status["fatigue_level"] == 3
    assert status["hat_history"] == ["crown", "pirate", "chef"]


def test_a_failed_dispatch_is_retried_and_does_not_stop_the_reader(caplog):
    delivered, failures = [], [RuntimeError("database is locked"), RuntimeError("database is locked")]

    def flaky(event):
        if failures:
            raise failures.pop()
        delivered.append(event)

    poll([tag("crown")] * 4, dispatch=flaky)
    assert delivered == [placed("crown")]
    assert caplog.text.count("Could not deliver") == 1


def test_a_failed_removal_is_retried():
    delivered, failures = [], [RuntimeError("database is locked")]

    def flaky(event):
        if event["kind"] == "hat_removed" and failures:
            raise failures.pop()
        delivered.append(event)

    poll([tag("crown"), EMPTY, EMPTY, EMPTY, EMPTY], dispatch=flaky)
    assert delivered == [placed("crown"), REMOVED]


def test_a_forgotten_hat_is_placed_again():
    tracker = TagTracker(TEST_HATS)
    assert tracker.update(tag("chef")) == placed("chef")
    assert tracker.update(tag("chef")) is None
    tracker.forget()
    assert tracker.current == ""
    assert tracker.update(tag("chef")) == placed("chef")
