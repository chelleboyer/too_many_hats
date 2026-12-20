"""Text to speech for the robot: turn a line into a WAV file the robot's speaker can play.

Offline only. `Speaker` is the seam for swapping in a better voice later.
"""

import wave
import hashlib
import tempfile
import threading
from typing import Protocol
from pathlib import Path


class Speaker(Protocol):
    """Anything that can turn text into an audio file."""

    def synthesize(self, text: str) -> tuple[Path, float]:
        """Return the path of a WAV file saying `text`, and its length in seconds."""


def wav_seconds(path: Path) -> float:
    """Return the playing time of a WAV file."""
    with wave.open(str(path), "rb") as clip:
        return clip.getnframes() / float(clip.getframerate())


class Pyttsx3Speaker:
    """The operating system's offline voice, through `pyttsx3`. Each line is synthesized once and cached."""

    def __init__(self, directory: Path | None = None) -> None:
        """Keep clips in `directory`, or in a fresh temporary folder."""
        self.directory = directory or Path(tempfile.mkdtemp(prefix="too_many_hats_speech_"))
        self._lock = threading.Lock()

    def synthesize(self, text: str) -> tuple[Path, float]:
        """Return the cached clip for `text`, synthesizing it first if needed."""
        path = self.directory / f"{hashlib.sha1(text.encode('utf-8')).hexdigest()}.wav"
        with self._lock:
            if path.exists():
                return path, wav_seconds(path)
            import pyttsx3  # imported here so the web app and CI work without the robot extra

            draft = path.with_name(f"draft-{path.name}")
            try:
                # A fresh engine per call: a reused engine hangs when called from a second thread.
                engine = pyttsx3.init()
                engine.save_to_file(text, str(draft))
                engine.runAndWait()
                engine.stop()
                seconds = wav_seconds(draft)  # a clip that cannot be read must not be cached
                draft.replace(path)
            finally:
                draft.unlink(missing_ok=True)
            return path, seconds
