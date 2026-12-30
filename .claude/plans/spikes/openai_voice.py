"""Spike: does OpenAI speech still answer with this key, does `instructions` steer it, and is its WAV sound?

Needs OPENAI_API_KEY in .env. Costs well under a cent.

    .venv/Scripts/python .claude/plans/spikes/openai_voice.py
"""

import os
import time
import wave
import tempfile
from pathlib import Path

import httpx

from too_many_hats.config import load_env_file


load_env_file()

LINES = [
    ("pirate", "ash", "A gravelly, swaggering pirate captain with a thick pirate accent. Roll the R's.", "Arr, I handle the budget."),
    ("santa", "onyx", "Santa Claus: deep, warm and jolly, with a booming belly laugh.", "Ho, ho, ho!"),
]
headers = {"Authorization": f"Bearer {os.environ['OPENAI_API_KEY']}"}
with httpx.Client(base_url="https://api.openai.com", headers=headers, timeout=30) as client:
    for hat, voice, instructions, text in LINES:
        for fmt in ("wav", "pcm"):
            started = time.monotonic()
            body = {"model": "gpt-4o-mini-tts", "input": text, "voice": voice, "instructions": instructions}
            response = client.post("/v1/audio/speech", json={**body, "response_format": fmt})
            took = time.monotonic() - started
            print(hat, fmt, response.status_code, response.headers.get("content-type"), len(response.content), f"{took:.2f}s")
            if response.status_code != 200:
                print(response.text[:400])
                continue
            path = Path(tempfile.gettempdir()) / f"too_many_hats_openai_{hat}.{fmt}"
            path.write_bytes(response.content)
            if fmt == "wav":
                with wave.open(str(path), "rb") as clip:
                    frames, rate = clip.getnframes(), clip.getframerate()
                    real = (len(response.content) - 44) / (clip.getsampwidth() * clip.getnchannels())
                    print(f"  header says {frames} frames at {rate} Hz, {clip.getnchannels()} ch; data holds {real:.0f} frames")
            else:
                print(f"  pcm: {len(response.content) / 2 / 24000:.2f}s at 24 kHz 16-bit mono")
