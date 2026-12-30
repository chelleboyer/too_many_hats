"""The cloud voice against a fake ElevenLabs: requests, the cache, failures, the page's clips and the CLI."""

import io
import sys
import time
import wave
import threading
from pathlib import Path

import httpx
import pytest
from wardrobe import TEST_MODES
from fastapi.testclient import TestClient

from too_many_hats import voice
from too_many_hats.hats import Mode
from too_many_hats.graph import FINALE
from too_many_hats.voice import (
    VoiceError,
    FallbackSpeaker,
    ElevenLabsSpeaker,
    fixed_lines,
    wav_seconds,
    build_cloud_speaker,
)
from too_many_hats.config import Settings
from too_many_hats.web.app import create_app


def wav_bytes(seconds=0.5, rate=8000):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as clip:
        clip.setnchannels(1)
        clip.setsampwidth(2)
        clip.setframerate(rate)
        clip.writeframes(b"\x00\x00" * int(rate * seconds))
    return buffer.getvalue()


class ElevenLabs:
    """A fake ElevenLabs: a WAV for every line unless told otherwise, and a record of every request."""

    def __init__(self, status=200, body=None, delay=0.0, voices=None):
        self.status = status
        self.body = body
        self.delay = delay
        self.voices = voices or [{"voice_id": "v-default", "name": "Reachy"}, {"voice_id": "v-santa", "name": "Nick"}]
        self.requests = []
        self.transport = httpx.MockTransport(self.handle)

    def handle(self, request):
        self.requests.append(request)
        time.sleep(self.delay)
        if request.url.path == "/v2/voices" and self.status == 200:
            return httpx.Response(200, json={"voices": self.voices})
        if self.status != 200:
            return httpx.Response(self.status, json=self.body or {"detail": {"message": "quota exceeded"}})
        return httpx.Response(200, content=self.body if self.body is not None else wav_bytes())

    def speaker(self, tmp_path, **overrides):
        options = {"voices": {"santa": "v-santa"}, "directory": tmp_path / "clips", "transport": self.transport}
        return ElevenLabsSpeaker("the-key", "v-default", **{**options, **overrides})


class FakeSpeaker:
    def __init__(self, path, error=None):
        self.path = path
        self.error = error
        self.asked = []

    def synthesize(self, text, voice=""):
        self.asked.append((text, voice))
        if self.error:
            raise self.error
        return self.path, 0.5


@pytest.fixture
def clip(tmp_path):
    path = tmp_path / "clip.wav"
    path.write_bytes(wav_bytes())
    return path


VOICE_ON = {"HATS_VOICE": "elevenlabs", "ELEVENLABS_API_KEY": "the-key", "HATS_VOICE_ID": "v-default"}


# The speaker


def test_one_request_per_line_with_the_key_the_format_and_the_model(tmp_path):
    service = ElevenLabs()
    speaker = service.speaker(tmp_path, model_id="eleven_v4")
    path, seconds = speaker.synthesize("Howdy, partner!")
    assert path.parent == tmp_path / "clips" and path.suffix == ".wav" and seconds == 0.5
    (request,) = service.requests
    assert (request.method, request.url.path) == ("POST", "/v1/text-to-speech/v-default")
    assert request.url.params["output_format"] == "wav_22050"
    assert request.headers["xi-api-key"] == "the-key"
    assert request.read() == b'{"text":"Howdy, partner!","model_id":"eleven_v4"}'


def test_a_repeated_line_makes_no_second_request(tmp_path):
    service = ElevenLabs()
    speaker = service.speaker(tmp_path)
    first = speaker.synthesize("Ho, ho, ho!")
    assert speaker.synthesize("Ho, ho, ho!") == first
    assert service.speaker(tmp_path).synthesize("Ho, ho, ho!") == first  # the cache outlives the speaker
    assert len(service.requests) == 1


def test_a_hat_with_its_own_voice_uses_it_and_is_cached_apart(tmp_path):
    service = ElevenLabs()
    speaker = service.speaker(tmp_path)
    default, _ = speaker.synthesize("Hello")
    santa, _ = speaker.synthesize("Hello", "santa")
    plain, _ = speaker.synthesize("Hello", "crown")  # no voice of its own
    assert [request.url.path.rsplit("/", 1)[1] for request in service.requests] == ["v-default", "v-santa"]
    assert default != santa and plain == default


def test_clips_have_absolute_paths_even_for_a_relative_cache_folder(tmp_path, monkeypatch):
    # The robot's player turns the path into a file:// address, which a relative path breaks silently.
    monkeypatch.chdir(tmp_path)
    service = ElevenLabs()
    speaker = ElevenLabsSpeaker("k", "v", directory=Path(".hats_voice"), transport=service.transport)
    path, _ = speaker.synthesize("Hello")
    assert path.is_absolute() and path.parent == tmp_path / ".hats_voice" and path.exists()


def test_a_different_model_is_cached_apart(tmp_path):
    service = ElevenLabs()
    service.speaker(tmp_path).synthesize("Hello")
    service.speaker(tmp_path, model_id="eleven_v4").synthesize("Hello")
    assert len(service.requests) == 2


@pytest.mark.parametrize(
    "status, body, said",
    [
        (401, {"detail": {"message": "Invalid API key"}}, "401: Invalid API key"),
        (402, {"detail": {"code": "insufficient_credits"}}, "402: insufficient_credits"),
        (429, {"detail": "slow down"}, "429: slow down"),
        (500, {}, "500"),
    ],
)
def test_a_refusal_says_why_and_caches_nothing(tmp_path, status, body, said):
    service = ElevenLabs(status=status, body=body)
    with pytest.raises(VoiceError, match=said):
        service.speaker(tmp_path).synthesize("Hello")
    assert not list((tmp_path / "clips").glob("*")) if (tmp_path / "clips").exists() else True


def test_a_reply_that_is_not_json_still_gives_a_reason(tmp_path):
    transport = httpx.MockTransport(lambda request: httpx.Response(502, text="Bad Gateway"))
    with pytest.raises(VoiceError, match="502: Bad Gateway"):
        ElevenLabsSpeaker("k", "v", directory=tmp_path, transport=transport).synthesize("Hello")


def test_a_reply_that_is_not_a_wav_is_not_cached(tmp_path):
    service = ElevenLabs(body=b"<html>sorry</html>")
    with pytest.raises(VoiceError, match="WAV"):
        service.speaker(tmp_path).synthesize("Hello")
    assert list((tmp_path / "clips").iterdir()) == []


def test_two_threads_asking_for_one_line_make_one_request(tmp_path):
    service = ElevenLabs(delay=0.05)
    speaker = service.speaker(tmp_path)
    results = []
    threads = [threading.Thread(target=lambda: results.append(speaker.synthesize("Same line"))) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(5)
    assert len(service.requests) == 1 and len(set(results)) == 1 and len(results) == 4


def test_the_account_voices_can_be_listed_and_a_missing_permission_is_explained(tmp_path):
    assert ElevenLabs().speaker(tmp_path).list_voices() == [("v-default", "Reachy"), ("v-santa", "Nick")]
    refused = ElevenLabs(status=401, body={"detail": {"message": "missing the permission voices_read"}})
    with pytest.raises(VoiceError, match="voices_read"):
        refused.speaker(tmp_path).list_voices()


def test_wav_seconds_is_exported_where_the_robot_code_expects_it():
    from too_many_hats.robot import speech

    assert speech.wav_seconds is wav_seconds and speech.Speaker is voice.Speaker


# The fallback


def test_the_fallback_is_used_when_the_first_voice_fails_and_says_so_once_per_outage(clip, caplog):
    now = [100.0]
    primary, backup = FakeSpeaker(clip, error=VoiceError("quota exceeded")), FakeSpeaker(clip)
    speaker = FallbackSpeaker(primary, backup, retry_after=30, clock=lambda: now[0])
    assert speaker.synthesize("One", "santa") == (clip, 0.5)
    assert speaker.synthesize("Two") == (clip, 0.5)  # still inside the cool-off: the first voice is not tried
    assert primary.asked == [("One", "santa")] and backup.asked == [("One", "santa"), ("Two", "")]
    assert caplog.text.count("quota exceeded") == 1

    now[0] += 31
    primary.error = None
    speaker.synthesize("Three")
    assert primary.asked[-1] == ("Three", "") and len(backup.asked) == 2


def test_a_working_voice_never_touches_the_fallback(clip):
    primary, backup = FakeSpeaker(clip), FakeSpeaker(clip)
    FallbackSpeaker(primary, backup).synthesize("Hello", "santa")
    assert primary.asked == [("Hello", "santa")] and backup.asked == []


# Settings and construction


def test_voice_settings_have_defaults_and_overrides():
    settings = Settings.from_env({})
    assert (settings.voice, settings.elevenlabs_key, settings.voice_id) == ("system", None, None)
    assert (settings.voice_model, settings.voice_cache, settings.voice_timeout) == (
        "eleven_flash_v2_5",
        ".hats_voice",
        8.0,
    )
    extra = {"HATS_VOICE_MODEL": "eleven_v4", "HATS_VOICE_CACHE": "clips", "HATS_VOICE_TIMEOUT": "2.5"}
    settings = Settings.from_env({**VOICE_ON, **extra})
    assert (settings.voice, settings.elevenlabs_key, settings.voice_id) == ("elevenlabs", "the-key", "v-default")
    assert (settings.voice_model, settings.voice_cache, settings.voice_timeout) == ("eleven_v4", "clips", 2.5)
    assert "the-key" not in repr(settings)


@pytest.mark.parametrize(
    "environ, named",
    [
        ({"HATS_VOICE": "karaoke"}, "HATS_VOICE"),
        ({"HATS_VOICE": "elevenlabs", "HATS_VOICE_ID": "v"}, "ELEVENLABS_API_KEY"),
        ({"HATS_VOICE": "elevenlabs", "ELEVENLABS_API_KEY": "k"}, "HATS_VOICE_ID"),
        ({"HATS_VOICE_TIMEOUT": "never"}, "HATS_VOICE_TIMEOUT"),
    ],
)
def test_a_bad_voice_setting_names_the_variable(environ, named):
    with pytest.raises(ValueError, match=named):
        Settings.from_env(environ)


def test_the_cloud_speaker_is_built_from_the_settings_and_the_hats(tmp_path):
    assert build_cloud_speaker(Settings(), TEST_MODES) is None
    modes = {
        "p": Mode("p", "P", "persona", {"santa": {"persona": "Santa", "voice": "v-santa"}, "cap": {"persona": "Me"}})
    }
    settings = Settings(voice="elevenlabs", elevenlabs_key="k", voice_id="v-default", voice_cache=str(tmp_path))
    speaker = build_cloud_speaker(settings, modes, transport=ElevenLabs().transport)
    assert (speaker.voice, speaker.voices, speaker.model_id) == (
        "v-default",
        {"santa": "v-santa"},
        "eleven_flash_v2_5",
    )
    assert speaker.directory == tmp_path
    speaker.close()


def test_the_cloud_voice_without_httpx_explains_the_fix(monkeypatch):
    monkeypatch.setitem(sys.modules, "httpx", None)
    with pytest.raises(RuntimeError, match=r"too-many-hats\[voice\]"):
        build_cloud_speaker(Settings(voice="elevenlabs", elevenlabs_key="k", voice_id="v"), TEST_MODES)


def test_fixed_lines_are_every_greeting_and_every_line_of_every_story_order():
    lines = fixed_lines(TEST_MODES)
    assert ("Ho, ho, ho!", "santa") in lines and (FINALE, "crown") in lines
    assert ("I'm the Executive. I handle strategic planning, decision making and delegation.", "crown") in lines
    second = "I'm the Finance Manager. I handle budget management and cost control. Apparently, I'm still responsible"
    assert (
        sum(text.startswith(second) for text, hat in lines if hat == "pirate") == 2
    )  # after the crown, after the chef
    assert len(lines) == len(set(lines)) == 3 + 18  # three greetings; per story hat: 1 + 2 + 2 lines and a finale
    assert (FINALE, "crown") not in fixed_lines(TEST_MODES, threshold=9)


def test_a_big_story_is_warmed_in_one_order_only(monkeypatch):
    hats = {f"hat{n}": {"persona": f"Job {n}", "capabilities": [f"Task {n}"]} for n in "abcde"}
    lines = fixed_lines({"big": Mode("big", "Big", "story", hats)}, threshold=5)
    assert len(lines) == 5 + 1  # one line per hat and the finale


# The page's clips


def post(client, sid, kind, value=""):
    return client.post(f"/api/sessions/{sid}/events", json={"kind": kind, "value": value}).json()


@pytest.fixture
def spoken(clip):
    speaker = FakeSpeaker(clip)
    app = create_app(Settings(db_path=":memory:", mode="personas"), modes=TEST_MODES, speaker=speaker)
    with TestClient(app) as client:
        yield client, speaker


def wait_for(condition, seconds=5.0):
    deadline = time.monotonic() + seconds
    while not condition():
        if time.monotonic() > deadline:
            return False
        time.sleep(0.01)
    return True


def test_the_page_is_told_whether_there_is_a_voice(spoken):
    client, _ = spoken
    assert client.get("/api/hats").json()["voice"] is True
    with TestClient(create_app(Settings(db_path=":memory:"), modes=TEST_MODES)) as silent:
        assert silent.get("/api/hats").json()["voice"] is False
        event = post(silent, "a", "hat_placed", "crown")
        assert silent.get(f"/api/sessions/a/speech/{event['event_id']}/1").status_code == 404


def test_a_spoken_line_can_be_fetched_in_the_hats_voice_and_was_already_being_prepared(spoken, clip):
    client, speaker = spoken
    event = post(client, "a", "hat_placed", "santa")  # actions: move, say
    assert wait_for(lambda: speaker.asked == [("Ho, ho, ho!", "santa")])  # prepared before anyone asked
    response = client.get(f"/api/sessions/a/speech/{event['event_id']}/1")
    assert response.status_code == 200 and response.headers["content-type"] == "audio/wav"
    assert response.content == clip.read_bytes()
    assert speaker.asked[-1] == ("Ho, ho, ho!", "santa")


@pytest.mark.parametrize("path", ["{event}/0", "{event}/2", "{event}/-1", "nonsense/1"])
def test_only_lines_the_server_spoke_can_be_fetched(spoken, path):
    client, _ = spoken
    event = post(client, "a", "hat_placed", "santa")
    assert client.get(f"/api/sessions/a/speech/{path.format(event=event['event_id'])}").status_code == 404


def test_a_line_belongs_to_its_session_and_a_result_without_speech_is_not_kept(spoken):
    client, speaker = spoken
    event = post(client, "a", "hat_placed", "santa")
    assert client.get(f"/api/sessions/b/speech/{event['event_id']}/1").status_code == 404
    reset = post(client, "a", "reset")  # only a move
    assert client.get(f"/api/sessions/a/speech/{reset['event_id']}/0").status_code == 404
    assert client.get("/api/sessions/bad id!/speech/x/1").status_code == 422


def test_old_results_are_forgotten(spoken, monkeypatch):
    client, _ = spoken
    monkeypatch.setattr("too_many_hats.web.app.REMEMBERED_RESULTS", 2)
    first = post(client, "a", "hat_placed", "santa")
    post(client, "a", "hat_placed", "grad")
    post(client, "a", "hat_placed", "cap")
    assert client.get(f"/api/sessions/a/speech/{first['event_id']}/1").status_code == 404


def test_a_voice_failure_is_a_503_so_the_page_uses_its_own_voice(clip, caplog):
    speaker = FakeSpeaker(clip, error=VoiceError("quota exceeded"))
    app = create_app(Settings(db_path=":memory:", mode="personas"), modes=TEST_MODES, speaker=speaker)
    with TestClient(app) as client:
        event = post(client, "a", "hat_placed", "santa")
        assert event["actions"][1]["value"] == "Ho, ho, ho!"  # the event itself is unharmed
        assert client.get(f"/api/sessions/a/speech/{event['event_id']}/1").status_code == 503
    assert "quota exceeded" in caplog.text


# The command line


@pytest.fixture
def cli(monkeypatch, tmp_path):
    for name, value in {**VOICE_ON, "HATS_VOICE_CACHE": str(tmp_path / "clips")}.items():
        monkeypatch.setenv(name, value)
    for name in ("HATS_MODE", "HATS_VOICE_MODEL", "HATS_VOICE_TIMEOUT", "HATS_THRESHOLD", "HATS_PORT"):
        monkeypatch.delenv(name, raising=False)


def test_voices_lists_the_account_and_marks_the_default(cli, capsys):
    assert voice.run(["voices"], transport=ElevenLabs().transport) == 0
    out = capsys.readouterr().out
    assert "v-default  Reachy  <- default" in out and "v-santa  Nick\n" in out


def test_say_prints_the_clip_and_its_length(cli, capsys, tmp_path):
    service = ElevenLabs()
    assert voice.run(["say", "Hello there", "--hat", "santa"], transport=service.transport) == 0
    out = capsys.readouterr().out
    assert str(tmp_path / "clips") in out and "(0.5s)" in out
    assert service.requests[0].read() == b'{"text":"Hello there","model_id":"eleven_flash_v2_5"}'


def test_warm_prepares_every_fixed_line(cli, capsys):
    service = ElevenLabs()
    assert voice.run(["warm"], transport=service.transport) == 0
    out = capsys.readouterr().out
    assert "santa: Ho, ho, ho!" in out and f"crown: {FINALE}" in out
    # Five greetings, and the story's 15 different lines plus the finale: one voice, so each text is made once.
    assert len(service.requests) == 5 + 16


def test_a_failure_is_reported_with_exit_code_1(cli, capsys):
    refused = ElevenLabs(status=401, body={"detail": {"message": "missing the permission voices_read"}})
    assert voice.run(["voices"], transport=refused.transport) == 1
    assert "voices_read" in capsys.readouterr().out


def test_the_cli_needs_the_cloud_voice_switched_on(cli, monkeypatch, capsys):
    monkeypatch.setenv("HATS_VOICE", "system")
    assert voice.run(["voices"]) == 2
    assert "HATS_VOICE=elevenlabs" in capsys.readouterr().out
    monkeypatch.setenv("HATS_VOICE", "elevenlabs")
    monkeypatch.delenv("HATS_VOICE_ID")
    assert voice.run(["voices"]) == 2
    assert "HATS_VOICE_ID" in capsys.readouterr().err


def test_main_exits_with_the_code(cli, monkeypatch):
    monkeypatch.setattr(voice, "run", lambda: 7)
    with pytest.raises(SystemExit) as exit_info:
        voice.main()
    assert exit_info.value.code == 7
