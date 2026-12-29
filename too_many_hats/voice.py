"""Voices: turning a line into a WAV file with a cloud service, with a fallback when that fails.

`Speaker` is the interface every voice implements; the operating system's offline voice in
`robot/speech.py` is one. The two here are `OpenAISpeaker`, which can be told how to deliver
a line (a pirate's growl, a jolly Santa), and `ElevenLabsSpeaker`. This module needs no
robot, so the web app can serve the same clips to the browser. `httpx` is imported inside
functions, so the package works without the `voice` extra as long as no cloud voice is on.

`too-many-hats-voice` checks the voice from the command line:

    too-many-hats-voice voices             the voices that can be used, and which hat uses which
    too-many-hats-voice say "Hello" --hat santa
    too-many-hats-voice warm               synthesize every template line now, so a demo never waits
"""

import sys
import time
import wave
import hashlib
import logging
import argparse
import threading
from typing import Any, Protocol
from pathlib import Path
from collections.abc import Mapping, Callable, Sequence

from too_many_hats.hats import Modes
from too_many_hats.config import Settings


log = logging.getLogger(__name__)

ELEVENLABS_URL = "https://api.elevenlabs.io"
ELEVENLABS_FORMAT = "wav_22050"  # a real WAV file, available on every plan
OPENAI_URL = "https://api.openai.com"
OPENAI_RATE = 24000  # OpenAI's raw audio: 24 kHz, 16-bit, mono
OPENAI_VOICES = (
    "alloy",
    "ash",
    "ballad",
    "coral",
    "echo",
    "fable",
    "onyx",
    "nova",
    "sage",
    "shimmer",
    "verse",
    "marin",
    "cedar",
)
DEFAULT_DELIVERY = "A friendly, curious little robot."
MAX_STORY_HATS = 4  # beyond this, warming every order of a story would be hundreds of lines
RETRY_AFTER = 30.0  # seconds a failed cloud voice is left alone, so a dead network costs one wait, not one per line


class VoiceError(RuntimeError):
    """The voice service refused a request or answered with something that is not audio."""


class Speaker(Protocol):
    """Anything that can turn text into an audio file."""

    def synthesize(self, text: str, voice: str = "") -> tuple[Path, float]:
        """Return the path of a WAV file saying `text`, and its length in seconds.

        `voice` is the name of the hat that is speaking, or "" for none; a speaker may ignore it.
        """


def wav_seconds(path: Path) -> float:
    """Return the playing time of a WAV file."""
    with wave.open(str(path), "rb") as clip:
        return clip.getnframes() / float(clip.getframerate())


def _reason(response: Any) -> str:
    """Pull the human-readable message out of a service's error body."""
    try:
        body = response.json()
        detail = body.get("detail") or body.get("error")
    except Exception:
        detail = None
    if isinstance(detail, dict):
        detail = detail.get("message") or detail.get("code")
    return str(detail or response.text[:200] or "no details")


class CloudSpeaker:
    """A voice service behind an on-disk cache. Each line is synthesized once per voice and kept."""

    service = "The voice service"

    def __init__(
        self, base_url: str, headers: dict[str, str], directory: Path, timeout: float, transport: Any
    ) -> None:
        """Open one connection to the service and keep clips in `directory`."""
        import httpx  # imported here so the package works without the voice extra

        self.directory = directory.resolve()  # the robot's player needs an absolute path
        # One client for the life of the speaker: a fresh connection costs seconds, a reused one does not.
        self._client = httpx.Client(base_url=base_url, headers=headers, timeout=timeout, transport=transport)
        self._registry = threading.Lock()
        self._locks: dict[str, threading.Lock] = {}

    def _lock(self, key: str) -> threading.Lock:
        with self._registry:
            return self._locks.setdefault(key, threading.Lock())

    def _recipe(self, text: str, voice: str) -> str:
        """Return everything that decides how the clip sounds; a change in it means a new clip."""
        raise NotImplementedError

    def _fetch(self, text: str, voice: str, draft: Path) -> None:
        """Ask the service for `text` and write a WAV file to `draft`."""
        raise NotImplementedError

    def _check(self, response: Any) -> None:
        if response.status_code != 200:
            raise VoiceError(f"{self.service} answered {response.status_code}: {_reason(response)}")

    def synthesize(self, text: str, voice: str = "") -> tuple[Path, float]:
        """Return the cached clip for `text` in the hat's voice, asking the service for it first if needed."""
        key = hashlib.sha1(self._recipe(text, voice).encode()).hexdigest()
        path = self.directory / f"{key}.wav"
        with self._lock(key):  # per line: the same line is fetched once, different lines do not queue
            if path.exists():
                return path, wav_seconds(path)
            self.directory.mkdir(parents=True, exist_ok=True)
            draft = path.with_name(f"draft-{path.name}")
            try:
                self._fetch(text, voice, draft)
                try:
                    seconds = wav_seconds(draft)  # a reply that is not audio must not be cached
                except (wave.Error, EOFError) as exc:
                    raise VoiceError(f"{self.service} did not answer with a WAV file: {exc}") from None
                if seconds <= 0:
                    raise VoiceError(f"{self.service} answered with no audio")
                draft.replace(path)
            finally:
                draft.unlink(missing_ok=True)
            return path, seconds

    def close(self) -> None:
        """Close the connection to the service."""
        self._client.close()


class OpenAISpeaker(CloudSpeaker):
    """An OpenAI voice that is told how to deliver each line, so every hat can be its own character."""

    service = "OpenAI"

    def __init__(
        self,
        api_key: str,
        voice: str = "ash",
        *,
        voices: Mapping[str, str] | None = None,
        deliveries: Mapping[str, str] | None = None,
        model: str = "gpt-4o-mini-tts",
        directory: Path = Path(".hats_voice"),
        timeout: float = 8.0,
        transport: Any = None,
    ) -> None:
        """Speak as `voice`, or as `voices[hat]`, delivering a hat's lines the way `deliveries[hat]` says."""
        super().__init__(OPENAI_URL, {"Authorization": f"Bearer {api_key}"}, directory, timeout, transport)
        self.voice = voice
        self.voices = dict(voices or {})
        self.deliveries = dict(deliveries or {})
        self.model = model

    def _cast(self, hat: str) -> tuple[str, str]:
        return self.voices.get(hat) or self.voice, self.deliveries.get(hat) or DEFAULT_DELIVERY

    def _recipe(self, text: str, voice: str) -> str:
        return "|".join((self.model, *self._cast(voice), text))

    def _fetch(self, text: str, voice: str, draft: Path) -> None:
        name, delivery = self._cast(voice)
        body = {"model": self.model, "input": text, "voice": name, "instructions": delivery, "response_format": "pcm"}
        response = self._client.post("/v1/audio/speech", json=body)
        self._check(response)
        # Raw audio, wrapped here: the WAV file OpenAI sends has a placeholder for its length.
        with wave.open(str(draft), "wb") as clip:
            clip.setnchannels(1)
            clip.setsampwidth(2)
            clip.setframerate(OPENAI_RATE)
            clip.writeframes(response.content)

    def list_voices(self) -> list[tuple[str, str]]:
        """Return `(voice, description)` for every OpenAI voice."""
        return [(name, "OpenAI voice") for name in OPENAI_VOICES]


class ElevenLabsSpeaker(CloudSpeaker):
    """An ElevenLabs voice."""

    service = "ElevenLabs"

    def __init__(
        self,
        api_key: str,
        voice_id: str,
        *,
        voices: Mapping[str, str] | None = None,
        model_id: str = "eleven_flash_v2_5",
        directory: Path = Path(".hats_voice"),
        timeout: float = 8.0,
        transport: Any = None,
    ) -> None:
        """Speak with `voice_id`, or with `voices[hat]` for a hat that has a voice of its own."""
        super().__init__(ELEVENLABS_URL, {"xi-api-key": api_key}, directory, timeout, transport)
        self.voice = voice_id
        self.voices = dict(voices or {})
        self.model_id = model_id

    def _recipe(self, text: str, voice: str) -> str:
        return f"{self.model_id}|{self.voices.get(voice) or self.voice}|{text}"

    def _fetch(self, text: str, voice: str, draft: Path) -> None:
        response = self._client.post(
            f"/v1/text-to-speech/{self.voices.get(voice) or self.voice}",
            params={"output_format": ELEVENLABS_FORMAT},
            json={"text": text, "model_id": self.model_id},
        )
        self._check(response)
        draft.write_bytes(response.content)

    def list_voices(self) -> list[tuple[str, str]]:
        """Return `(voice id, name)` for every voice the account can use."""
        response = self._client.get("/v2/voices", params={"page_size": 100})
        self._check(response)
        return [(str(voice.get("voice_id")), str(voice.get("name"))) for voice in response.json().get("voices", [])]


class FallbackSpeaker:
    """Use one speaker, and a second one whenever the first fails, so a demo never goes silent."""

    def __init__(
        self,
        primary: Speaker,
        fallback: Speaker,
        *,
        retry_after: float = RETRY_AFTER,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """After a failure `primary` is skipped for `retry_after` seconds."""
        self.primary = primary
        self.fallback = fallback
        self.retry_after = retry_after
        self._clock = clock
        self._skip_until = 0.0

    def synthesize(self, text: str, voice: str = "") -> tuple[Path, float]:
        """Return the primary speaker's clip, or the fallback's when the primary cannot make one."""
        if self._clock() >= self._skip_until:
            try:
                return self.primary.synthesize(text, voice)
            except Exception as exc:
                self._skip_until = self._clock() + self.retry_after
                log.warning("Voice failed (%s); using the fallback voice for %.0fs", exc, self.retry_after)
        return self.fallback.synthesize(text, voice)


def _per_hat(modes: Modes, key: str) -> dict[str, str]:
    return {name: hat[key] for mode in modes.values() for name, hat in mode.hats.items() if hat.get(key)}


def build_cloud_speaker(
    settings: Settings, modes: Modes, *, transport: Any = None
) -> OpenAISpeaker | ElevenLabsSpeaker | None:
    """Return the configured cloud voice, or None when the offline voice is in use."""
    if settings.voice == "system":
        return None
    try:
        import httpx  # noqa: F401
    except ImportError:
        raise RuntimeError(
            f'HATS_VOICE={settings.voice} needs httpx, which is not installed. Run: pip install "too-many-hats[voice]"'
        ) from None
    common: dict[str, Any] = {
        "directory": Path(settings.voice_cache),
        "timeout": settings.voice_timeout,
        "transport": transport,
    }
    if settings.voice == "openai":
        assert settings.openai_key  # Settings.from_env checked it
        return OpenAISpeaker(
            settings.openai_key,
            settings.openai_voice,
            voices=_per_hat(modes, "openai_voice"),
            deliveries=_per_hat(modes, "delivery"),
            **common,
        )
    assert settings.elevenlabs_key and settings.voice_id  # Settings.from_env checked both
    return ElevenLabsSpeaker(
        settings.elevenlabs_key,
        settings.voice_id,
        voices=_per_hat(modes, "voice"),
        model_id=settings.voice_model,
        **common,
    )


def fixed_lines(modes: Modes, threshold: int = 3) -> list[tuple[str, str]]:
    """Return `(line, hat)` for every line the templates can produce: greetings, and whole stories.

    A story is played here in every order of its hats (up to `MAX_STORY_HATS` of them), because what a
    hat says depends on the hats before it. Lines a model would write cannot be known ahead of time.
    """
    from itertools import permutations

    from too_many_hats.graph import step, build_graph  # imported here: the graph is not needed to speak

    lines: dict[tuple[str, str], None] = {}  # a dict keeps the order and drops repeats
    for mode in modes.values():
        if mode.rules == "persona":
            lines.update({(hat["greeting"], name): None for name, hat in mode.hats.items()})
            continue
        graph = build_graph(threshold=threshold, modes=modes, default_mode=mode.name)
        orders = list(permutations(mode.hats)) if len(mode.hats) <= MAX_STORY_HATS else [tuple(mode.hats)]
        for number, order in enumerate(orders):
            for name in order:
                actions = step(graph, f"warm-{mode.name}-{number}", tag=name)["actions"]
                lines.update({(str(value), name): None for kind, value in actions if kind == "say"})
    return list(lines)


def run(argv: Sequence[str] | None = None, *, transport: Any = None) -> int:
    """Run one subcommand; returns the exit code (0 success, 1 failure, 2 bad configuration)."""
    from too_many_hats.hats import load_modes

    parser = argparse.ArgumentParser(prog="too-many-hats-voice", description="Check and prepare the cloud voice.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("voices", help="the voices that can be used, and which hat uses which")
    say = commands.add_parser("say", help="synthesize one line and print where the clip is")
    say.add_argument("text")
    say.add_argument("--hat", default="", help="speak in this hat's voice")
    commands.add_parser("warm", help="synthesize every fixed line now, so a demo never waits")
    args = parser.parse_args(argv)

    try:
        settings = Settings.from_env()
        modes = load_modes()
        speaker = build_cloud_speaker(settings, modes, transport=transport)
    except (ValueError, RuntimeError) as exc:
        print(exc, file=sys.stderr)
        return 2
    if speaker is None:
        print("The cloud voice is off. Set HATS_VOICE=openai (with OPENAI_API_KEY) or HATS_VOICE=elevenlabs.")
        return 2
    try:
        if args.command == "voices":
            for voice, name in speaker.list_voices():
                marks = [hat for hat, used in speaker.voices.items() if used == voice]
                marks += ["default"] if voice == speaker.voice else []
                print(f"{voice}  {name}" + (f"  <- {', '.join(marks)}" if marks else ""))
            return 0
        lines = [(args.text, args.hat)] if args.command == "say" else fixed_lines(modes, settings.threshold)
        for text, hat in lines:
            path, seconds = speaker.synthesize(text, hat)
            if args.command == "warm":
                print(f"{seconds:.1f}s  {hat or 'default'}: {text}")
            else:
                print(f"{path}  ({seconds:.1f}s)")
        return 0
    except Exception as exc:
        print(f"The voice did not work: {exc}")
        return 1
    finally:
        speaker.close()


def main() -> None:
    """Command-line entry point."""
    sys.exit(run())
