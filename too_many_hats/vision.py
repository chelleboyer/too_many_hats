"""Recognising a hat in a camera picture with a vision model.

A classifier takes one JPEG and the hats it may answer with, and names one of them or none.
The model is any vision-capable LangChain chat model, chosen with `HATS_VISION_MODEL`.
"""

import base64
import logging
from typing import Any
from collections.abc import Mapping, Callable

from too_many_hats.config import Settings


log = logging.getLogger(__name__)

NONE = "none"
Classify = Callable[[bytes, Mapping[str, str]], str]


def build_vision_model(settings: Settings) -> Any:
    """Return the chat model that looks at camera pictures."""
    try:
        from langchain.chat_models import init_chat_model
    except ImportError:
        raise RuntimeError(
            'Recognising hats needs langchain, which is not installed. Run: pip install "too-many-hats[llm]"'
        ) from None
    try:
        return init_chat_model(settings.vision_model, timeout=settings.model_timeout, max_retries=0)
    except ImportError as exc:
        raise RuntimeError(
            f"HATS_VISION_MODEL={settings.vision_model} needs a package that is not installed: {exc}"
        ) from None


def hat_prompt(hats: Mapping[str, str]) -> str:
    """Return the instructions for one look: the hats that count and what each looks like."""
    listed = "\n".join(f"- {name}: {look}" for name, look in hats.items())
    return (
        "Someone may be showing a hat to the camera, or wearing one. A photo or drawing of a hat on a "
        "phone, tablet or card counts.\n"
        f"{listed}\n"
        f"Answer with the one listed hat that is clearly shown. Answer {NONE} if no listed hat is clearly shown, "
        "if you are unsure, or if more than one is shown."
    )


def make_classifier(model: Any) -> Classify:
    """Return a function that names the hat in a JPEG, or "" when it sees none of them.

    The model must answer with exactly one of the hat names or `none`; anything else counts as none.
    Errors from the model are raised to the caller, which decides whether to carry on.
    """
    from langchain_core.messages import HumanMessage

    constrained: dict[tuple[str, ...], Any] = {}  # one constrained model per set of hats

    def classify(jpeg: bytes, hats: Mapping[str, str]) -> str:
        names = tuple(hats)
        if names not in constrained:
            schema = {
                "title": "seen_hat",
                "description": "The one listed hat shown to the camera, or none.",
                "type": "object",
                "properties": {"hat": {"type": "string", "enum": [*names, NONE]}},
                "required": ["hat"],
                "additionalProperties": False,
            }
            constrained[names] = model.with_structured_output(schema, method="json_schema")
        picture = {"type": "image", "base64": base64.b64encode(jpeg).decode("ascii"), "mime_type": "image/jpeg"}
        answer = constrained[names].invoke(
            [HumanMessage(content=[{"type": "text", "text": hat_prompt(hats)}, picture])]
        )
        seen = str(answer.get("hat", "")).strip().casefold() if isinstance(answer, dict) else ""
        return seen if seen in hats else ""

    return classify
