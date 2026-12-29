"""Mode and hat loading and validation.

`hats.json` is the only place modes and hats are defined. A mode is one demo: a title, the
rules it plays by and its own wardrobe. This module reads the file and rejects a malformed
one at startup; apart from the posture names a gesture may use, it knows nothing about the
graph or the robot.
"""

import json
from typing import Any
from pathlib import Path
from dataclasses import dataclass

from too_many_hats.adapters import POSTURES


RESERVED = frozenset({"remove", "status", "eval", "reset", "quit", "ask", "mode"})
RULES = ("story", "persona")  # story: jobs pile up to a finale; persona: each hat is a character
# look: what the camera should see. style: how a model should answer. voice: an ElevenLabs voice id.
# openai_voice and delivery: which OpenAI voice speaks, and how it should sound.
# intro: a story hat's own way of introducing itself, used word for word.
# personality: the conversation app's personality this hat switches on (see personas.py).
OPTIONAL_TEXT = ("look", "style", "voice", "openai_voice", "delivery", "intro", "personality")
HATS_FILE = Path(__file__).parent / "hats.json"

Hats = dict[str, dict[str, Any]]


@dataclass(frozen=True)
class Mode:
    """One demo: its name, what the UI calls it, the rules it plays by and its hats."""

    name: str
    title: str
    rules: str
    hats: Hats


Modes = dict[str, Mode]


def _is_name(name: Any) -> bool:
    return isinstance(name, str) and bool(name) and name == name.strip().casefold() and len(name.split()) == 1


def _is_text(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def validate_hats(hats: Any, rules: str = "story") -> Hats:
    """Return `hats` unchanged, or raise ValueError naming the offending hat and rule."""
    if not isinstance(hats, dict) or not hats:
        raise ValueError("hats must be a non-empty mapping of hat name to persona")
    for name, hat in hats.items():
        if not _is_name(name):
            raise ValueError(f"hat {name!r}: use a single lowercase word")
        if name in RESERVED:
            raise ValueError(f"hat {name!r}: clashes with a simulator command")
        if not isinstance(hat, dict):
            raise ValueError(f"hat {name!r}: must be an object")
        if not _is_text(hat.get("persona")):
            raise ValueError(f"hat {name!r}: persona must be a non-blank string")
        for key in OPTIONAL_TEXT:
            if key in hat and not _is_text(hat[key]):
                raise ValueError(f"hat {name!r}: {key} must be a non-blank string")
        if rules == "story":
            caps = hat.get("capabilities")
            if not isinstance(caps, list) or not caps or not all(_is_text(c) for c in caps):
                raise ValueError(f"hat {name!r}: capabilities must be a non-empty list of non-blank strings")
            if "gesture" in hat and hat["gesture"] not in POSTURES:
                raise ValueError(f"hat {name!r}: gesture must be one of {', '.join(POSTURES)}")
        else:
            if not _is_text(hat.get("greeting")):
                raise ValueError(f"hat {name!r}: greeting must be a non-blank string")
            if hat.get("gesture") not in POSTURES:
                raise ValueError(f"hat {name!r}: gesture must be one of {', '.join(POSTURES)}")
    return hats


def validate_modes(data: Any) -> Modes:
    """Turn the contents of a modes file into `Mode`s, or raise ValueError naming the mode, hat and rule."""
    if not isinstance(data, dict) or not data:
        raise ValueError("modes must be a non-empty mapping of mode name to mode")
    modes: Modes = {}
    owner: dict[str, str] = {}
    for name, mode in data.items():
        if not _is_name(name):
            raise ValueError(f"mode {name!r}: use a single lowercase word")
        if name in RESERVED:
            raise ValueError(f"mode {name!r}: clashes with a simulator command")
        if not isinstance(mode, dict):
            raise ValueError(f"mode {name!r}: must be an object with title, rules and hats")
        if not _is_text(mode.get("title")):
            raise ValueError(f"mode {name!r}: title must be a non-blank string")
        rules = mode.get("rules")
        if rules not in RULES:
            raise ValueError(f"mode {name!r}: rules must be one of {', '.join(RULES)}")
        try:
            hats = validate_hats(mode.get("hats"), rules)
        except ValueError as exc:
            raise ValueError(f"mode {name!r}: {exc}") from None
        for hat in hats:
            if hat in owner:
                raise ValueError(f"mode {name!r}: hat {hat!r}: already used by mode {owner[hat]!r}")
            owner[hat] = name
        modes[name] = Mode(name, mode["title"], rules, hats)
    return modes


def load_modes(path: Path | None = None) -> Modes:
    """Read and validate a modes file; the packaged `hats.json` by default."""
    path = path or HATS_FILE
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"{path} is not valid JSON: {exc}") from exc
    try:
        return validate_modes(data)
    except ValueError as exc:
        raise ValueError(f"{path}: {exc}") from exc


def all_hats(modes: Modes) -> Hats:
    """Return every hat of every mode; names are unique across modes."""
    return {name: hat for mode in modes.values() for name, hat in mode.hats.items()}
