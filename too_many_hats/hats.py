"""Hat wardrobe loading and validation.

`hats.json` is the only place hats are defined. This module reads it and rejects a
malformed wardrobe at startup; it knows nothing about the graph or the robot.
"""

import json
from typing import Any
from pathlib import Path


RESERVED = frozenset({"remove", "status", "reset", "quit", "ask"})
HATS_FILE = Path(__file__).parent / "hats.json"

Hats = dict[str, dict[str, Any]]


def validate_hats(hats: Any) -> Hats:
    """Return `hats` unchanged, or raise ValueError naming the offending hat and rule."""
    if not isinstance(hats, dict) or not hats:
        raise ValueError("hats must be a non-empty mapping of hat name to persona")
    for name, hat in hats.items():
        if not isinstance(name, str) or not name or name != name.strip().casefold() or len(name.split()) != 1:
            raise ValueError(f"hat {name!r}: use a single lowercase word")
        if name in RESERVED:
            raise ValueError(f"hat {name!r}: clashes with a simulator command")
        if not isinstance(hat, dict):
            raise ValueError(f"hat {name!r}: must be an object with persona and capabilities")
        persona = hat.get("persona")
        if not isinstance(persona, str) or not persona.strip():
            raise ValueError(f"hat {name!r}: persona must be a non-blank string")
        caps = hat.get("capabilities")
        if not isinstance(caps, list) or not caps or not all(isinstance(c, str) and c.strip() for c in caps):
            raise ValueError(f"hat {name!r}: capabilities must be a non-empty list of non-blank strings")
    return hats


def load_hats(path: Path | None = None) -> Hats:
    """Read and validate a wardrobe file; the packaged `hats.json` by default."""
    path = path or HATS_FILE
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise ValueError(f"{path} is not valid JSON: {exc}") from exc
    try:
        return validate_hats(data)
    except ValueError as exc:
        raise ValueError(f"{path}: {exc}") from exc
