"""Spike: does an enum-constrained vision call work through LangChain, and how long does it take?

Needs `pip install -e ".[llm]"` and OPENAI_API_KEY in .env. Costs a fraction of a cent per image.

    .venv/Scripts/python .claude/plans/spikes/vision_classify.py photo.jpg [more.jpg ...]

The model is HATS_VISION_MODEL if set, else OpenAI's small model.

Use photos of hats shown on a phone, and at least one photo with no hat. Use the frame saved by
camera_frame.py too, so the robot's real camera quality is tested.
Good result: the right hat (or "none") each time, each call under ~1.5s after the first.
"""

import os
import sys
import time
import base64
from pathlib import Path

from langchain.chat_models import init_chat_model
from langchain_core.messages import HumanMessage

from too_many_hats.config import load_env_file


load_env_file()  # keys may live in .env


HATS = {
    "cowboy": "a wide-brimmed cowboy hat",
    "graduation": "a square graduation cap (mortarboard) with a tassel",
    "hardhat": "a construction hard hat",
    "santa": "a red Santa hat with white trim and a pom-pom",
    "cap": "a baseball cap",
}
SCHEMA = {
    "title": "seen_hat",
    "description": "The one listed hat shown to the camera, or none.",
    "type": "object",
    "properties": {"hat": {"type": "string", "enum": [*HATS, "none"]}},
    "required": ["hat"],
    "additionalProperties": False,
}
PROMPT = (
    "Someone may be showing a hat to the camera. A photo or drawing of a hat on a phone, tablet or card counts.\n"
    + "\n".join(f"- {name}: {look}" for name, look in HATS.items())
    + "\nAnswer with the one listed hat that is clearly shown. Answer none if no listed hat is clearly shown."
)

model_id = os.environ.get("HATS_VISION_MODEL") or "openai:gpt-6-luna"
model = init_chat_model(model_id, timeout=20, max_retries=0).with_structured_output(SCHEMA, method="json_schema")
print("model:", model_id)
for name in sys.argv[1:]:
    data = base64.b64encode(Path(name).read_bytes()).decode("ascii")
    message = HumanMessage(
        content=[{"type": "text", "text": PROMPT}, {"type": "image", "base64": data, "mime_type": "image/jpeg"}]
    )
    started = time.monotonic()
    answer = model.invoke([message])
    print(f"{name}: {answer} in {time.monotonic() - started:.2f}s")
