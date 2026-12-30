"""Spike: can this ElevenLabs key list voices and return a WAV the robot can play? Costs a few credits.

Put ELEVENLABS_API_KEY in .env first.

    .venv/Scripts/python .claude/plans/spikes/elevenlabs_voice.py            # list voices
    .venv/Scripts/python .claude/plans/spikes/elevenlabs_voice.py <voice_id>  # speak

Good result: a list of voice ids, then a WAV with a sample rate, a length in seconds and a time under ~2s.
"""

import os
import sys
import time
import wave
import tempfile
from pathlib import Path

import httpx

from too_many_hats.config import load_env_file


load_env_file()  # keys may live in .env


API = "https://api.elevenlabs.io"
headers = {"xi-api-key": os.environ["ELEVENLABS_API_KEY"]}

if len(sys.argv) < 2:
    response = httpx.get(f"{API}/v2/voices", headers=headers, params={"page_size": 100}, timeout=30)
    print(response.status_code)
    for voice in response.json().get("voices", []):
        print(voice.get("voice_id"), "|", voice.get("name"), "|", voice.get("category"))
    sys.exit(0)

started = time.monotonic()
response = httpx.post(
    f"{API}/v1/text-to-speech/{sys.argv[1]}",
    params={"output_format": "wav_22050"},
    headers=headers,
    json={"text": "Howdy, partner! Now I know what Todd feels like.", "model_id": "eleven_flash_v2_5"},
    timeout=30,
)
elapsed = time.monotonic() - started
print(response.status_code, response.headers.get("content-type"), f"{len(response.content)} bytes in {elapsed:.2f}s")
if response.status_code != 200:
    print(response.text[:500])
    sys.exit(1)
path = Path(tempfile.gettempdir()) / "too_many_hats_voice.wav"
path.write_bytes(response.content)
with wave.open(str(path), "rb") as clip:
    seconds = clip.getnframes() / clip.getframerate()
    print(f"{clip.getframerate()} Hz, {clip.getnchannels()} channel(s), {seconds:.2f}s, saved to {path}")
