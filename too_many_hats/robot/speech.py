"""Text to speech for the robot: turn a line into a WAV file the robot's speaker can play.

This is the offline voice. The `Speaker` interface and the cloud voice are in `too_many_hats.voice`.
"""

import hashlib
import tempfile
import threading
from pathlib import Path

from too_many_hats.voice import Speaker, wav_seconds


__all__ = ["Pyttsx3Speaker", "Speaker", "wav_seconds"]


class Pyttsx3Speaker:
    """The operating system's offline voice, through `pyttsx3`. Each line is synthesized once and cached."""

    def __init__(self, directory: Path | None = None) -> None:
        """Keep clips in `directory`, or in a fresh temporary folder."""
        self.directory = directory or Path(tempfile.mkdtemp(prefix="too_many_hats_speech_"))
        self._lock = threading.Lock()

    def synthesize(self, text: str, voice: str = "") -> tuple[Path, float]:
        """Return the cached clip for `text`, synthesizing it first if needed. There is one voice for every hat."""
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
