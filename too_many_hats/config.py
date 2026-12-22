"""Settings read from `HATS_*` environment variables, the optional chat model, and logging setup.

Everything is validated here, once, at startup. Nothing else in the package reads the environment.
Variables may also be kept in a `.env` file, which is where API keys belong.
"""

import os
import re
import logging
from typing import Any
from pathlib import Path
from dataclasses import dataclass
from collections.abc import Mapping


SESSION_ID_PATTERN = r"^[A-Za-z0-9_-]{1,64}$"
LOG_LEVELS = ("CRITICAL", "ERROR", "WARNING", "INFO", "DEBUG")
PROJECT_ENV_FILE = Path(__file__).resolve().parent.parent / ".env"  # beside pyproject.toml in a checkout


def load_env_file(environ: Any = None) -> Path | None:
    """Copy `KEY=value` lines from a `.env` file into the environment; return the file used, if any.

    The file is `HATS_ENV_FILE` if set (`off` reads none), else `.env` in the folder the program was
    started from, else `.env` in the project folder, so the dashboard tile finds it too. A variable
    that is already set wins, and a line with no value is skipped. Other libraries read their API
    keys from the environment, which is why the values are copied rather than returned.
    """
    if environ is None:
        environ = os.environ
    chosen = environ.get("HATS_ENV_FILE", "").strip()
    if chosen.casefold() == "off":
        return None
    candidates = [Path(chosen)] if chosen else [Path.cwd() / ".env", PROJECT_ENV_FILE]
    path = next((candidate for candidate in candidates if candidate.is_file()), None)
    if path is None:
        if chosen:
            raise ValueError(f"HATS_ENV_FILE names a file that does not exist: {chosen!r}")
        return None
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip().removeprefix("export ").strip()
        name, equals, value = line.partition("=")
        name, value = name.strip(), value.strip()
        if not equals or not name or name.startswith("#"):
            continue
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if value and not environ.get(name):
            environ[name] = value
    return path


def _integer(environ: Mapping[str, str], name: str, default: int, minimum: int, maximum: int | None = None) -> int:
    limits = f"an integer >= {minimum}" if maximum is None else f"an integer from {minimum} to {maximum}"
    raw = environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError:
        raise ValueError(f"{name} must be {limits}, got {raw!r}") from None
    if value < minimum or (maximum is not None and value > maximum):
        raise ValueError(f"{name} must be {limits}, got {raw!r}")
    return value


def _positive(environ: Mapping[str, str], name: str, default: float) -> float:
    raw = environ.get(name, "").strip()
    if not raw:
        return default
    try:
        value = float(raw)
    except ValueError:
        value = 0.0
    if not 0 < value < float("inf"):
        raise ValueError(f"{name} must be a number > 0, got {raw!r}")
    return value


def _choice(environ: Mapping[str, str], name: str, default: str, choices: tuple[str, ...]) -> str:
    value = environ.get(name, "").strip() or default
    if value not in choices:
        raise ValueError(f"{name} must be one of {', '.join(choices)}, got {value!r}")
    return value


@dataclass(frozen=True)
class Settings:
    """Validated configuration. Build it with `from_env`, or directly in tests."""

    threshold: int = 3
    mode: str | None = None  # None means the first mode in hats.json
    model: str | None = None
    model_timeout: float = 10.0
    db_path: str = "hats.sqlite3"
    host: str = "127.0.0.1"
    port: int = 8765
    log_level: str = "INFO"
    input: str = "none"
    output: str = "none"
    robot_session: str = "robot"
    daemon_url: str = "http://127.0.0.1:8000"
    speech: str = "robot"
    nfc_interval: float = 0.25
    nfc_absent_polls: int = 3

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None, *, robot: bool = False) -> "Settings":
        """Read settings from a mapping (the process environment by default).

        `robot=True` applies the robot app's defaults: session memory is not kept between runs.
        Raises ValueError naming the offending variable.
        """
        from too_many_hats.hats import load_modes
        from too_many_hats.adapters import (
            INPUTS,
            OUTPUTS,
        )  # imported here: adapters must not be needed to import config

        if environ is None:
            load_env_file()  # only for the real environment: a mapping passed in is used as it is
            environ = os.environ

        mode = environ.get("HATS_MODE", "").strip().casefold() or None
        if mode is not None:
            _choice({"HATS_MODE": mode}, "HATS_MODE", mode, tuple(load_modes()))

        robot_session = environ.get("HATS_ROBOT_SESSION", "").strip() or "robot"
        if not re.fullmatch(SESSION_ID_PATTERN, robot_session):
            raise ValueError(f"HATS_ROBOT_SESSION must be 1-64 letters, digits, '_' or '-', got {robot_session!r}")

        log_level = environ.get("HATS_LOG_LEVEL", "").strip().upper()

        daemon_url = (environ.get("HATS_DAEMON_URL", "").strip() or "http://127.0.0.1:8000").rstrip("/")
        if not daemon_url.startswith(("http://", "https://")):
            raise ValueError(f"HATS_DAEMON_URL must start with http:// or https://, got {daemon_url!r}")

        return cls(
            threshold=_integer(environ, "HATS_THRESHOLD", 3, 1),
            mode=mode,
            model=environ.get("HATS_MODEL", "").strip() or None,
            model_timeout=_positive(environ, "HATS_MODEL_TIMEOUT", 10.0),
            db_path=environ.get("HATS_DB", "").strip() or (":memory:" if robot else "hats.sqlite3"),
            host=environ.get("HATS_HOST", "").strip() or "127.0.0.1",
            port=_integer(environ, "HATS_PORT", 8765, 1, 65535),
            log_level=_choice({"HATS_LOG_LEVEL": log_level}, "HATS_LOG_LEVEL", "INFO", LOG_LEVELS),
            input=_choice(environ, "HATS_INPUT", "none", tuple(INPUTS)),
            output=_choice(environ, "HATS_OUTPUT", "none", tuple(OUTPUTS)),
            robot_session=robot_session,
            daemon_url=daemon_url,
            speech=_choice(environ, "HATS_SPEECH", "robot", ("robot", "off")),
            nfc_interval=_positive(environ, "HATS_NFC_INTERVAL", 0.25),
            nfc_absent_polls=_integer(environ, "HATS_NFC_ABSENT_POLLS", 3, 1),
        )


def configure_logging(level: str) -> None:
    """Set up stdlib logging once, from an entry point."""
    logging.basicConfig(level=level, format="%(asctime)s %(levelname)s %(name)s %(message)s")


def build_model(settings: Settings) -> Any:
    """Return the configured chat model, or None when templates write the speech."""
    if settings.model is None:
        return None
    try:
        from langchain.chat_models import init_chat_model
    except ImportError:
        raise RuntimeError(
            'HATS_MODEL is set but langchain is not installed. Run: pip install "too-many-hats[llm]"'
        ) from None
    try:
        return init_chat_model(settings.model, timeout=settings.model_timeout, max_retries=1)
    except ImportError as exc:
        raise RuntimeError(f"HATS_MODEL={settings.model} needs a package that is not installed: {exc}") from None
