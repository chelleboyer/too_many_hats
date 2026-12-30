"""The Reachy output adapter, poses and speech, against a fake robot. No SDK needed."""

import sys
import wave
import threading

import pytest
from wardrobe import TEST_HATS, TEST_MODES

from too_many_hats.hub import SessionHub
from too_many_hats.graph import FINALE, build_graph
from too_many_hats.adapters import RESTING, GESTURES, POSTURES, OutputAdapter, make_player
from too_many_hats.robot.poses import POSES
from too_many_hats.robot.speech import Pyttsx3Speaker, wav_seconds
from too_many_hats.robot.reachy_output import BUSY_WAIT, ReachyOutput


class MoveBusyError(Exception):
    """Stands in for the SDK's error of the same name; the adapter matches it by name."""


class FakeMedia:
    def __init__(self):
        self.played = []

    def play_sound(self, path):
        self.played.append(path)


class FakeMini:
    def __init__(self, busy=0, error=None):
        self.moves = []
        self.media = FakeMedia()
        self.busy = busy
        self.error = error

    def goto_target(self, **kwargs):
        self.moves.append(kwargs)
        if self.error:
            raise self.error
        if self.busy:
            self.busy -= 1
            raise MoveBusyError("another move is running")


class FakeSpeaker:
    def __init__(self, error=None):
        self.spoken = []
        self.voices = []
        self.error = error

    def synthesize(self, text, voice=""):
        if self.error:
            raise self.error
        self.spoken.append(text)
        self.voices.append(voice)
        return f"/clips/{len(self.spoken)}.wav", 2.0


def make_output(mini=None, speaker=None):
    mini = mini or FakeMini()
    slept = []
    output = ReachyOutput(mini, speaker, head_pose=lambda **kwargs: kwargs, sleep=slept.append)
    return output, mini, slept


def test_there_is_a_pose_for_every_posture():
    assert set(POSES) == set(POSTURES)
    assert all(poses and all(pose.duration > 0 for pose in poses) for poses in POSES.values())


def test_resting_postures_are_one_keyframe_and_gestures_end_upright():
    assert all(len(POSES[name]) == 1 for name in RESTING)
    for gesture in GESTURES:
        assert len(POSES[gesture]) > 1
        last = POSES[gesture][-1]
        assert (last.pitch, last.roll, last.yaw, last.lift) == (0, 0, 0, 0)
        assert last.antennas == POSES["upright"][0].antennas


def test_every_keyframe_stays_well_inside_what_the_head_can_do():
    for poses in POSES.values():
        for pose in poses:
            assert abs(pose.pitch) <= 35 and abs(pose.roll) <= 20 and abs(pose.yaw) <= 30 and abs(pose.lift) <= 10
            assert all(abs(angle) <= 2.5 for angle in pose.antennas)


@pytest.mark.parametrize("posture", POSTURES)
def test_each_posture_is_one_goto_call_per_keyframe(posture):
    output, mini, slept = make_output()
    output.move(posture)
    assert mini.moves == [
        {
            "head": {
                "pitch": pose.pitch,
                "roll": pose.roll,
                "yaw": pose.yaw,
                "z": pose.lift,
                "mm": True,
                "degrees": True,
            },
            "antennas": list(pose.antennas),
            "duration": pose.duration,
        }
        for pose in POSES[posture]
    ]
    assert slept == []


def test_a_busy_keyframe_is_skipped_and_the_gesture_goes_on(caplog):
    output, mini, _ = make_output(FakeMini(busy=3))
    output.move("nod")
    assert len(mini.moves) == 3 + 1  # three tries at the first keyframe, then the second
    assert "still busy" in caplog.text


def test_unknown_posture_is_ignored(caplog):
    output, mini, _ = make_output()
    output.move("moonwalk")
    assert mini.moves == []
    assert "moonwalk" in caplog.text


def test_say_plays_the_clip_and_waits_for_it():
    speaker = FakeSpeaker()
    output, mini, slept = make_output(speaker=speaker)
    output.say("hello")
    assert speaker.spoken == ["hello"]
    assert mini.media.played == ["/clips/1.wav"]
    assert slept == [2.2]


def test_say_uses_the_voice_of_the_hat_that_is_speaking():
    speaker, hat = FakeSpeaker(), ["santa"]
    output = ReachyOutput(FakeMini(), speaker, voice=lambda: hat[0], sleep=lambda seconds: None)
    output.say("Ho, ho, ho!")
    hat[0] = ""
    output.say("Just me.")
    assert speaker.voices == ["santa", ""]


def test_say_with_speech_off_only_logs(caplog):
    output, mini, slept = make_output()
    with caplog.at_level("INFO", logger="too_many_hats.robot.reachy_output"):
        output.say("hello")
    assert mini.media.played == [] and slept == []
    assert "hello" in caplog.text


def test_pause_sleeps_for_its_value():
    output, _, slept = make_output()
    output.pause(3)
    assert slept == [3]


def test_busy_twice_then_success_makes_three_calls():
    output, mini, slept = make_output(FakeMini(busy=2))
    output.move("droop")
    assert len(mini.moves) == 3
    assert slept == [BUSY_WAIT, BUSY_WAIT]


def test_busy_three_times_gives_up_quietly(caplog):
    output, mini, _ = make_output(FakeMini(busy=3))
    output.move("droop")
    assert len(mini.moves) == 3
    assert "still busy" in caplog.text


def test_other_move_errors_are_not_retried():
    output, mini, _ = make_output(FakeMini(error=RuntimeError("motor fault")))
    with pytest.raises(RuntimeError):
        output.move("droop")
    assert len(mini.moves) == 1


def test_a_failing_speaker_is_logged_and_the_rest_still_plays(caplog):
    output, mini, slept = make_output(speaker=FakeSpeaker(error=RuntimeError("no voice")))
    make_player(output)([("move", "droop"), ("say", "hello"), ("move", "lower_head"), ("pause", 3)])
    assert len(mini.moves) == 2
    assert slept == [3]
    assert "no voice" in caplog.text


def test_reachy_output_is_an_output_adapter():
    adapter: OutputAdapter = make_output()[0]
    assert adapter


def test_the_whole_story_through_the_hub():
    speaker = FakeSpeaker()
    output, mini, slept = make_output(speaker=speaker)
    hub = SessionHub(build_graph(modes=TEST_MODES), threshold=3)
    hub.attach_output("robot", make_player(output))
    for hat in TEST_HATS:
        hub.dispatch("robot", {"kind": "hat_placed", "value": hat})
    expected = [POSES[name][0] for name in ("upright", "head_tilt", "droop", "lower_head")]
    assert [move["duration"] for move in mini.moves] == [pose.duration for pose in expected]
    assert [move["antennas"] for move in mini.moves] == [list(pose.antennas) for pose in expected]
    assert speaker.spoken[-1] == FINALE
    assert len(mini.media.played) == 4
    assert slept == [2.2, 2.2, 2.2, 3, 2.2]


def test_speaker_reuses_a_cached_clip(tmp_path, monkeypatch):
    made = []

    class FakeEngine:
        def save_to_file(self, text, path):
            made.append(text)
            with wave.open(path, "wb") as clip:
                clip.setnchannels(1)
                clip.setsampwidth(2)
                clip.setframerate(8000)
                clip.writeframes(b"\x00\x00" * 4000)

        def runAndWait(self):
            pass

        def stop(self):
            pass

    import types

    fake = types.ModuleType("pyttsx3")
    fake.init = FakeEngine
    monkeypatch.setitem(sys.modules, "pyttsx3", fake)
    speaker = Pyttsx3Speaker(tmp_path)
    path, seconds = speaker.synthesize("hello")
    assert path.parent == tmp_path and seconds == 0.5
    assert speaker.synthesize("hello") == (path, 0.5)
    assert speaker.synthesize("goodbye")[0] != path
    assert made == ["hello", "goodbye"]
    assert Pyttsx3Speaker().directory.is_dir()


@pytest.mark.tts
def test_real_speech_synthesis_from_a_worker_thread(tmp_path):
    if sys.platform != "win32":
        pytest.skip("the offline voice is only checked on Windows")
    pytest.importorskip("pyttsx3")
    speaker = Pyttsx3Speaker(tmp_path)
    results = []
    thread = threading.Thread(target=lambda: results.append(speaker.synthesize("hello")))
    thread.start()
    thread.join(60)
    assert results, "synthesis did not finish"
    path, seconds = results[0]
    assert path.exists() and seconds > 0
    assert wav_seconds(path) == seconds
    assert speaker.synthesize("hello") == (path, seconds)


def test_a_broken_clip_is_not_cached(tmp_path, monkeypatch):
    import types

    attempts = []

    class FlakyEngine:
        def save_to_file(self, text, path):
            attempts.append(text)
            if len(attempts) == 1:
                with open(path, "wb") as clip:
                    clip.write(b"not a wav file")
                return
            with wave.open(path, "wb") as clip:
                clip.setnchannels(1)
                clip.setsampwidth(2)
                clip.setframerate(8000)
                clip.writeframes(b"\x00\x00" * 4000)

        def runAndWait(self):
            pass

        def stop(self):
            pass

    fake = types.ModuleType("pyttsx3")
    fake.init = FlakyEngine
    monkeypatch.setitem(sys.modules, "pyttsx3", fake)
    speaker = Pyttsx3Speaker(tmp_path)
    with pytest.raises(wave.Error):
        speaker.synthesize("hello")
    assert list(tmp_path.iterdir()) == []
    path, seconds = speaker.synthesize("hello")
    assert seconds == 0.5 and list(tmp_path.iterdir()) == [path]
    assert attempts == ["hello", "hello"]
