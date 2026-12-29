"""The OpenAI voice against a fake OpenAI: a character per hat, the cache, failures and the CLI."""

import json
import wave

import httpx
import pytest
from wardrobe import TEST_MODES

from too_many_hats import voice
from too_many_hats.hats import Mode, load_modes
from too_many_hats.voice import OPENAI_VOICES, DEFAULT_DELIVERY, VoiceError, OpenAISpeaker, build_cloud_speaker
from too_many_hats.config import Settings


PCM = b"\x01\x00" * 12000  # half a second at 24 kHz, 16-bit mono


class OpenAI:
    """A fake OpenAI speech endpoint: raw audio for every line unless told otherwise."""

    def __init__(self, status=200, body=PCM, error=None):
        self.status = status
        self.body = body
        self.error = error or {"error": {"message": "You exceeded your current quota"}}
        self.requests = []
        self.transport = httpx.MockTransport(self.handle)

    def handle(self, request):
        self.requests.append(request)
        if self.status != 200:
            return httpx.Response(self.status, json=self.error)
        return httpx.Response(200, content=self.body)

    def bodies(self):
        return [json.loads(request.read()) for request in self.requests]

    def speaker(self, tmp_path, **overrides):
        options = {
            "voices": {"pirate": "ash", "santa": "onyx"},
            "deliveries": {"pirate": "A gravelly pirate captain.", "santa": "A jolly Santa."},
            "directory": tmp_path / "clips",
            "transport": self.transport,
        }
        return OpenAISpeaker("the-key", "marin", **{**options, **overrides})


def test_a_line_is_asked_for_as_raw_audio_and_wrapped_into_a_sound_wav(tmp_path):
    service = OpenAI()
    path, seconds = service.speaker(tmp_path).synthesize("Hello")
    (request,) = service.requests
    assert (request.method, request.url.path) == ("POST", "/v1/audio/speech")
    assert request.headers["authorization"] == "Bearer the-key"
    assert service.bodies() == [
        {
            "model": "gpt-4o-mini-tts",
            "input": "Hello",
            "voice": "marin",
            "instructions": DEFAULT_DELIVERY,
            "response_format": "pcm",
        }
    ]
    assert seconds == 0.5 and path.is_absolute()
    with wave.open(str(path), "rb") as clip:
        assert (clip.getnchannels(), clip.getsampwidth(), clip.getframerate(), clip.getnframes()) == (
            1,
            2,
            24000,
            12000,
        )
        assert clip.readframes(12000) == PCM


def test_each_hat_is_its_own_character(tmp_path):
    service = OpenAI()
    speaker = service.speaker(tmp_path)
    pirate, _ = speaker.synthesize("I handle the budget.", "pirate")
    santa, _ = speaker.synthesize("I handle the budget.", "santa")
    plain, _ = speaker.synthesize("I handle the budget.", "crown")  # no character of its own
    cast = [(body["voice"], body["instructions"]) for body in service.bodies()]
    assert cast == [("ash", "A gravelly pirate captain."), ("onyx", "A jolly Santa."), ("marin", DEFAULT_DELIVERY)]
    assert len({pirate, santa, plain}) == 3


def test_a_repeated_line_is_free_and_a_new_delivery_is_a_new_clip(tmp_path):
    service = OpenAI()
    first = service.speaker(tmp_path).synthesize("Arr.", "pirate")
    assert service.speaker(tmp_path).synthesize("Arr.", "pirate") == first
    assert len(service.requests) == 1
    changed = service.speaker(tmp_path, deliveries={"pirate": "A whispering pirate."}).synthesize("Arr.", "pirate")
    assert changed[0] != first[0] and len(service.requests) == 2


@pytest.mark.parametrize(
    "status, error, said",
    [
        (401, {"error": {"message": "Incorrect API key provided"}}, "OpenAI answered 401: Incorrect API key"),
        (429, {"error": {"message": "You exceeded your current quota"}}, "429: You exceeded"),
        (404, {"error": {"code": "model_not_found"}}, "404: model_not_found"),
    ],
)
def test_a_refusal_says_why_and_caches_nothing(tmp_path, status, error, said):
    service = OpenAI(status=status, error=error)
    with pytest.raises(VoiceError, match=said):
        service.speaker(tmp_path).synthesize("Hello")
    assert list((tmp_path / "clips").iterdir()) == []


def test_an_empty_reply_is_not_cached(tmp_path):
    service = OpenAI(body=b"")
    with pytest.raises(VoiceError, match="no audio"):
        service.speaker(tmp_path).synthesize("Hello")
    assert list((tmp_path / "clips").iterdir()) == []


def test_openai_settings():
    settings = Settings.from_env({"HATS_VOICE": "openai", "OPENAI_API_KEY": "the-key"})
    assert (settings.voice, settings.openai_key, settings.openai_voice) == ("openai", "the-key", "ash")
    assert Settings.from_env({"HATS_OPENAI_VOICE": " Cedar "}).openai_voice == "cedar"
    assert "the-key" not in repr(settings)
    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        Settings.from_env({"HATS_VOICE": "openai"})


def test_the_openai_speaker_is_built_from_the_settings_and_the_hats(tmp_path):
    hats = {
        "pirate": {"persona": "Pirate", "openai_voice": "ash", "delivery": "Growl."},
        "cap": {"persona": "Me", "delivery": "Be yourself."},
    }
    settings = Settings(voice="openai", openai_key="k", openai_voice="marin", voice_cache=str(tmp_path))
    speaker = build_cloud_speaker(settings, {"p": Mode("p", "P", "persona", hats)}, transport=OpenAI().transport)
    assert isinstance(speaker, OpenAISpeaker)
    assert (speaker.voice, speaker.voices) == ("marin", {"pirate": "ash"})
    assert speaker.deliveries == {"pirate": "Growl.", "cap": "Be yourself."}
    speaker.close()


def test_every_packaged_hat_has_a_real_openai_voice_and_a_delivery():
    for mode in load_modes().values():
        for name, hat in mode.hats.items():
            assert hat.get("openai_voice") in OPENAI_VOICES, name
            assert hat.get("delivery", "").strip(), name
    deliveries = [hat["delivery"] for mode in load_modes().values() for hat in mode.hats.values()]
    assert len(set(deliveries)) == len(deliveries)  # no two hats sound alike


@pytest.fixture
def cli(monkeypatch, tmp_path):
    monkeypatch.setenv("HATS_VOICE", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "the-key")
    monkeypatch.setenv("HATS_VOICE_CACHE", str(tmp_path / "clips"))
    for name in ("HATS_MODE", "HATS_OPENAI_VOICE", "HATS_VOICE_TIMEOUT", "HATS_THRESHOLD", "HATS_PORT"):
        monkeypatch.delenv(name, raising=False)


def test_voices_lists_openai_voices_and_who_uses_them(cli, capsys):
    assert voice.run(["voices"], transport=OpenAI().transport) == 0
    out = capsys.readouterr().out
    assert "ash  OpenAI voice  <- pirate, default" in out and "onyx  OpenAI voice  <- santa" in out
    assert len(out.splitlines()) == len(OPENAI_VOICES)


def test_warm_makes_every_fixed_line_in_character(cli, capsys):
    service = OpenAI()
    assert voice.run(["warm"], transport=service.transport) == 0
    bodies = service.bodies()
    assert len(bodies) == 5 + 18  # five greetings; per story hat, in its own voice: 1 + 2 + 2 lines and the finale
    santa = next(body for body in bodies if body["input"].startswith("Ho, ho, ho!"))
    assert santa["voice"] == "onyx" and "jolly" in santa["instructions"]
    assert "santa: Ho, ho, ho!" in capsys.readouterr().out


def test_the_cloud_voice_without_httpx_names_the_provider(monkeypatch):
    import sys

    monkeypatch.setitem(sys.modules, "httpx", None)
    with pytest.raises(RuntimeError, match="HATS_VOICE=openai needs httpx"):
        build_cloud_speaker(Settings(voice="openai", openai_key="k"), TEST_MODES)
