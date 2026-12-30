"""`too-many-hats-tags`: prepare and check the NFC tags that go inside the real hats.

Talks to the Reachy Mini daemon named by HATS_DAEMON_URL (default http://127.0.0.1:8000).

    too-many-hats-tags list          hat names that can be written
    too-many-hats-tags status        is the reader connected and switched on
    too-many-hats-tags read          what is on the tag that is on the reader
    too-many-hats-tags write crown   write a hat name to the tag and verify it
"""

import sys
import time
import argparse
from typing import Any
from collections.abc import Sequence

from too_many_hats.hats import all_hats, load_modes
from too_many_hats.config import Settings


WRITE_TIMEOUT = 30.0
READ_BACK_ATTEMPTS = 8
READ_BACK_WAIT = 0.4

READER_OFF = "The NFC reader is off or not fitted. Run: too-many-hats-tags status"
NO_NFC_ROUTES = (
    "The daemon answered HTTP {code} for {path}. The NFC routes need Reachy Mini daemon 1.16 or newer: "
    "update Reachy Mini Control."
)


def make_client(daemon_url: str) -> Any:
    """Build the HTTP client for the daemon. Tests replace this."""
    import httpx  # imported here so the web app works without the robot extra

    return httpx.Client(base_url=daemon_url, timeout=WRITE_TIMEOUT)


def _hat_of(tag: dict[str, Any]) -> str:
    content = tag.get("content")
    return content.strip().casefold() if isinstance(content, str) else ""


def _list(hats: dict[str, Any]) -> int:
    for name, hat in hats.items():
        print(f"{name}  ({hat['persona']})")
    return 0


def _status(client: Any) -> int:
    response = client.get("/api/nfc/status")
    if response.status_code != 200:
        print(NO_NFC_ROUTES.format(code=response.status_code, path="/api/nfc/status"))
        return 1
    status = response.json()
    for key in ("connected", "enabled", "port"):
        print(f"{key}: {str(status.get(key)).lower() if isinstance(status.get(key), bool) else status.get(key)}")
    if status.get("error"):
        print(f"error: {status['error']} ({status.get('error_code')})")
    return 0 if status.get("connected") and status.get("enabled") else 1


def _read(client: Any, hats: dict[str, Any]) -> int:
    response = client.get("/api/nfc/tag")
    if response.status_code == 503:
        print(READER_OFF)
        return 1
    if response.status_code != 200:
        print(NO_NFC_ROUTES.format(code=response.status_code, path="/api/nfc/tag"))
        return 1
    tag = response.json()
    if not tag.get("present"):
        print("No tag on the reader.")
        return 1
    print(f"uid: {tag.get('uid')}")
    print(f"model: {tag.get('model')}")
    print(f"content: {tag.get('content')!r}")
    if tag.get("error"):
        print(f"error: {tag['error']}")
    known = _hat_of(tag) in hats
    print(f"known hat: {'yes' if known else 'no'}")
    return 0 if known else 1


def _write(client: Any, hat: str) -> int:
    print("Hold the tag on the reader...")
    response = client.post("/api/nfc/write", json={"text": hat})
    if response.status_code == 503:
        print(READER_OFF)
        return 1
    if response.status_code != 200:
        print(f"The daemon refused the write (HTTP {response.status_code}): {response.text[:200]}")
        return 1
    result = response.json()
    if not result.get("success"):
        print(f"Write failed: {result.get('error')} ({result.get('detail') or 'no detail'})")
        return 1
    found = ""
    for attempt in range(READ_BACK_ATTEMPTS):
        if attempt:
            time.sleep(READ_BACK_WAIT)
        found = _hat_of(client.get("/api/nfc/tag").json())
        if found == hat:
            print(f"Wrote {hat!r}: verified.")
            return 0
    print(f"Wrote {hat!r} but the tag reads back as {found!r}. Try again.")
    return 1


def run(argv: Sequence[str] | None = None) -> int:
    """Run one subcommand; returns the exit code (0 success, 1 failure)."""
    parser = argparse.ArgumentParser(prog="too-many-hats-tags", description="Prepare and check NFC hat tags.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="hat names that can be written")
    commands.add_parser("status", help="is the reader connected and switched on")
    commands.add_parser("read", help="what is on the tag that is on the reader")
    commands.add_parser("write", help="write a hat name to the tag and verify it").add_argument("hat")
    args = parser.parse_args(argv)

    try:
        hats = all_hats(load_modes())
        settings = Settings.from_env()
    except ValueError as exc:
        print(exc, file=sys.stderr)
        return 2
    if args.command == "list":
        return _list(hats)
    hat = args.hat.strip().casefold() if args.command == "write" else ""
    if args.command == "write" and hat not in hats:
        print(f"{hat!r} is not a hat. Choose from: {', '.join(hats)}")
        return 1  # refused before any request is made

    client = make_client(settings.daemon_url)
    try:
        if args.command == "status":
            return _status(client)
        if args.command == "read":
            return _read(client, hats)
        return _write(client, hat)
    except Exception as exc:
        print(f"Could not reach the Reachy Mini daemon at {settings.daemon_url}: {exc}")
        return 1
    finally:
        client.close()


def main() -> None:
    """Command-line entry point."""
    sys.exit(run())
