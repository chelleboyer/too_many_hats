"""Too Many Hats as a Reachy Mini app: real hats in, robot motion and speech out, same web UI.

This is the only module that imports the Reachy Mini SDK. It runs unchanged against
the simulator daemon and the real robot.
"""

import sys
import logging
import threading
from typing import Any

from reachy_mini import ReachyMini, ReachyMiniApp

from too_many_hats.hub import Result
from too_many_hats.hats import all_hats
from too_many_hats.graph import MODES
from too_many_hats.voice import Speaker, FallbackSpeaker, build_cloud_speaker
from too_many_hats.config import Settings, build_model, configure_logging
from too_many_hats.vision import make_classifier, build_vision_model
from too_many_hats.web.app import make_router, build_runtime
from too_many_hats.adapters import make_player
from too_many_hats.personas import ConversationApp, watch_hats
from too_many_hats.robot.speech import Pyttsx3Speaker
from too_many_hats.robot.nfc_input import NfcInput, nfc_status, daemon_tag_fetcher
from too_many_hats.keyword_simulator import InputEvent
from too_many_hats.robot.reachy_output import ReachyOutput


log = logging.getLogger(__name__)

RESET: InputEvent = {"kind": "reset", "value": ""}


class TooManyHats(ReachyMiniApp):  # type: ignore[misc]
    """The hub with the robot attached: NFC hats drive it, the browser mirrors and can drive it too."""

    # The base class serves too_many_hats/static/ here; the API routes are added to the same server.
    custom_app_url = "http://0.0.0.0:8765/"
    dont_start_webserver = False

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        """Build the hub and add the API to the app's web server."""
        super().__init__(*args, **kwargs)
        self.settings = Settings.from_env(robot=True)
        self.cloud_voice = build_cloud_speaker(self.settings, MODES)
        self.runtime = build_runtime(self.settings, model=build_model(self.settings), speaker=self.cloud_voice)
        assert self.settings_app is not None
        self.settings_app.include_router(make_router(self.runtime, default_session=self.settings.robot_session))

    def run(self, reachy_mini: ReachyMini, stop_event: threading.Event) -> None:
        """Attach the robot to its session and serve until the dashboard stops the app."""
        hub, session = self.runtime.hub, self.settings.robot_session
        speaker: Speaker | None = None
        if self.settings.speech == "robot":
            # The offline voice is always there to fall back on.
            speaker = Pyttsx3Speaker()
            if self.cloud_voice is not None:
                speaker = FallbackSpeaker(self.cloud_voice, speaker)
        try:
            # State is saved before output plays, so the active hat is the one that is speaking.
            output = ReachyOutput(reachy_mini, speaker, voice=lambda: str(hub.status(session)["active_hat"]))
            hub.attach_output(session, make_player(output))
            if speaker is not None:
                self._wobble(reachy_mini, True)  # the head moves with the robot's own voice
            hub.dispatch(session, RESET)  # every robot run starts with a clean slate, standing upright
            self._start_nfc(stop_event)
            stop_event.wait()
        finally:
            self._wobble(reachy_mini, False)
            self.runtime.close()

    @staticmethod
    def _wobble(reachy_mini: ReachyMini, on: bool) -> None:
        try:
            reachy_mini.enable_wobbling() if on else reachy_mini.disable_wobbling()
        except Exception as exc:  # cosmetic: the demo runs without it
            log.warning("Could not switch the talking head motion %s: %s", "on" if on else "off", exc)

    def _start_nfc(self, stop_event: threading.Event) -> None:
        settings = self.settings
        try:
            status = nfc_status(settings.daemon_url)
        except Exception as exc:
            status = {"error": str(exc)}
        if not (status.get("connected") and status.get("enabled")):
            log.warning(
                "NFC reader not available (%s): use the web UI to place hats", status.get("error") or "not connected"
            )
            return
        log.info("NFC reader connected on %s", status.get("port"))
        reader = NfcInput(
            all_hats(self.runtime.modes),
            daemon_tag_fetcher(settings.daemon_url),
            stop_event=stop_event,
            interval=settings.nfc_interval,
            absent_polls=settings.nfc_absent_polls,
        )

        def forget_on_reset(result: Result) -> None:
            # A reset or a new mode from the browser: the hat still on the reader is offered again.
            if result.kind in ("reset", "mode_selected") and result.session_id == settings.robot_session:
                reader.tracker.forget()

        self.runtime.hub.subscribe(forget_on_reset)
        dispatch = self.runtime.hub.dispatcher(settings.robot_session)
        threading.Thread(target=reader.run, args=(dispatch,), name="hats-nfc", daemon=True).start()


def spot() -> None:
    """`too-many-hats-spotter`: watch the camera and switch the conversation app's personality by hat.

    This is a companion to Reachy Mini's own conversation app, not an app of its own: it only
    reads the camera and never moves the robot. Start the conversation app first.
    """
    try:
        settings = Settings.from_env(robot=True)
        configure_logging(settings.log_level)
        classify = make_classifier(build_vision_model(settings))
    except (ValueError, RuntimeError) as exc:
        print(exc, file=sys.stderr)
        sys.exit(2)
    stop_event = threading.Event()
    with ReachyMini() as reachy_mini:
        watcher = threading.Thread(
            target=watch_hats,
            args=(
                reachy_mini.media.get_frame_jpeg,
                classify,
                all_hats(MODES),
                ConversationApp(settings.conversation_url),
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
        try:
            while watcher.is_alive():
                watcher.join(0.5)  # short waits, so Ctrl+C is noticed
        except KeyboardInterrupt:
            pass
        finally:
            stop_event.set()


def main() -> None:
    """Run the app from the command line."""
    try:
        app = TooManyHats()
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
