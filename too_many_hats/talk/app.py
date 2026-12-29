"""Hat Talk as a Reachy Mini app: a spoken conversation whose personality follows the hat.

This runs Reachy Mini's own conversation app inside one dashboard tile and adds a hat watcher
to it: the robot's camera is checked for a hat, and the hat's personality is switched on in
the conversation. Besides `too_many_hats/main.py`, this is the only module that imports the
Reachy Mini SDK, and the only one that imports the conversation app.
"""

import os
import sys
import asyncio
import logging
import threading
from typing import Any
from pathlib import Path

from too_many_hats.hats import all_hats
from too_many_hats.graph import MODES
from too_many_hats.config import Settings, load_env_file, configure_logging
from too_many_hats.vision import make_classifier, build_vision_model
from too_many_hats.personas import ConversationApp, watch_hats


load_env_file()  # before the conversation app is imported: it reads the environment at import
# Without this the conversation app searches upward for any .env and lets it override ours.
os.environ.setdefault("REACHY_MINI_SKIP_DOTENV", "1")

from reachy_mini import ReachyMini, ReachyMiniApp  # noqa: E402
from reachy_mini_conversation_app.main import run as run_conversation, start_import_warmup  # noqa: E402
from reachy_mini_conversation_app.utils import parse_args  # noqa: E402


log = logging.getLogger(__name__)

PORT = 7860


def instance_dir() -> Path:
    """Return this app's own settings folder, kept apart from the stock conversation app's."""
    target = Path(os.environ.get("HATS_TALK_DIR", "").strip() or Path.home() / ".too_many_hats" / "talk")
    target.mkdir(parents=True, exist_ok=True)
    return target


class HatTalk(ReachyMiniApp):  # type: ignore[misc]
    """The conversation app, with the robot's camera watching for hats."""

    # The conversation app serves its own page on this server.
    custom_app_url = f"http://0.0.0.0:{PORT}/"
    dont_start_webserver = False

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        """Read the settings and start preloading the conversation app's heavy imports."""
        start_import_warmup()
        super().__init__(*args, **kwargs)
        self.settings = Settings.from_env(robot=True)
        self.classify = make_classifier(build_vision_model(self.settings))

    def run(self, reachy_mini: ReachyMini, stop_event: threading.Event) -> None:
        """Hold the conversation until the dashboard stops the app, watching for hats alongside."""
        asyncio.set_event_loop(asyncio.new_event_loop())
        args, _ = parse_args()
        settings = self.settings
        watcher = threading.Thread(
            target=watch_hats,
            args=(
                reachy_mini.media.get_frame_jpeg,
                self.classify,
                all_hats(MODES),
                ConversationApp(f"ws://127.0.0.1:{PORT}/rpc"),
            ),
            kwargs={
                "stop_event": stop_event,
                "interval": settings.camera_interval,
                "confirm": settings.camera_confirm,
            },
            name="hats-camera",
            daemon=True,
        )
        watcher.start()
        run_conversation(
            args,
            robot=reachy_mini,
            app_stop_event=stop_event,
            settings_app=self.settings_app,
            instance_path=str(instance_dir()),
        )


def main() -> None:
    """Run the app from the command line."""
    try:
        app = HatTalk()
    except (ValueError, RuntimeError) as exc:
        print(exc, file=sys.stderr)
        sys.exit(2)
    configure_logging(app.settings.log_level)
    try:
        app.wrapped_run()
    except KeyboardInterrupt:
        app.stop()


if __name__ == "__main__":
    main()
