"""Planning spike: offline speech synthesis from non-main threads (passed 2026-12-20, pyttsx3 2.99, Windows 11).

Run with the repo venv:  .venv/Scripts/python .claude/plans/spikes/tts_from_threads.py
Result at planning time: no thread hung; durations [2.29, 2.22, 2.16] seconds; 22050 Hz WAV files.
"""

import os
import tempfile
import threading
import wave

import pyttsx3

d = tempfile.mkdtemp()
out = []


def synth(i):
    p = os.path.join(d, f"{i}.wav")
    e = pyttsx3.init()
    e.save_to_file(f"I'm the Executive, take {i}.", p)
    e.runAndWait()
    e.stop()
    w = wave.open(p)
    out.append(round(w.getnframes() / w.getframerate(), 2))


for i in range(3):
    t = threading.Thread(target=synth, args=(i,))
    t.start()
    t.join(20)
    print("thread", i, "alive(hung):", t.is_alive())
print("durations", out)
