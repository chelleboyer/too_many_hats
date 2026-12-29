"""Hats shown to the camera: the classifier, the spotter, the loop and the conversation app's personalities."""

import sys
import json
import base64
import threading

import pytest
from wardrobe import TEST_MODES
from langchain_core.runnables import RunnableLambda

from too_many_hats.hub import SessionHub
from too_many_hats.graph import MODES, build_graph
from too_many_hats.config import Settings
from too_many_hats.vision import hat_prompt, make_classifier, build_vision_model
from too_many_hats.personas import (
    ConversationApp,
    PersonaSwitcher,
    ConversationAppError,
    cast,
    hat_instructions,
)
from too_many_hats.robot.camera_input import HatSpotter, CameraInput


LOOKS = {"santa": "a red Santa hat", "cap": "a baseball cap"}
PLACED_SANTA = {"kind": "hat_placed", "value": "santa"}


# The classifier


class FakeVisionModel:
    """Stands in for a chat model: records what it was asked and answers from a list."""

    def __init__(self, answers):
        self.answers = list(answers)
        self.schemas = []
        self.messages = []

    def with_structured_output(self, schema, method=None):
        self.schemas.append((schema, method))

        def answer(messages):
            self.messages.append(messages)
            reply = self.answers.pop(0)
            if isinstance(reply, Exception):
                raise reply
            return reply

        return RunnableLambda(answer)


def test_the_model_must_answer_with_a_listed_hat_or_none_and_is_shown_the_picture():
    model = FakeVisionModel([{"hat": "santa"}])
    assert make_classifier(model)(b"jpeg-bytes", LOOKS) == "santa"
    schema, method = model.schemas[0]
    assert method == "json_schema" and schema["properties"]["hat"]["enum"] == ["santa", "cap", "none"]
    text, picture = model.messages[0][0].content
    assert "- santa: a red Santa hat" in text["text"] and "phone" in text["text"]
    assert picture == {"type": "image", "base64": base64.b64encode(b"jpeg-bytes").decode(), "mime_type": "image/jpeg"}


@pytest.mark.parametrize("answer", [{"hat": "none"}, {"hat": "sombrero"}, {}, "santa", None])
def test_anything_but_a_listed_hat_is_no_hat(answer):
    assert make_classifier(FakeVisionModel([answer]))(b"x", LOOKS) == ""


def test_the_answer_is_case_folded_and_the_constrained_model_is_reused_per_set_of_hats():
    model = FakeVisionModel([{"hat": " Santa "}, {"hat": "cap"}, {"hat": "cap"}])
    classify = make_classifier(model)
    assert [classify(b"x", LOOKS), classify(b"x", LOOKS)] == ["santa", "cap"]
    assert len(model.schemas) == 1
    assert classify(b"x", {"cap": "a baseball cap"}) == "cap" and len(model.schemas) == 2


def test_a_model_error_reaches_the_caller():
    with pytest.raises(TimeoutError):
        make_classifier(FakeVisionModel([TimeoutError("slow")]))(b"x", LOOKS)


def test_the_prompt_says_to_answer_none_when_unsure():
    assert "Answer none" in hat_prompt(LOOKS)


def test_the_vision_model_is_built_like_the_chat_model(monkeypatch):
    import types

    calls = []
    fake = types.ModuleType("langchain.chat_models")
    fake.init_chat_model = lambda model, **kwargs: calls.append((model, kwargs)) or "the model"
    monkeypatch.setitem(sys.modules, "langchain.chat_models", fake)
    assert build_vision_model(Settings(vision_model="openai:tiny", model_timeout=4.0)) == "the model"
    assert calls == [("openai:tiny", {"timeout": 4.0, "max_retries": 0})]

    def missing_provider(model, **kwargs):
        raise ImportError("No module named 'langchain_openai'")

    fake.init_chat_model = missing_provider
    with pytest.raises(RuntimeError, match="HATS_VISION_MODEL=openai:tiny"):
        build_vision_model(Settings(vision_model="openai:tiny"))
    monkeypatch.setitem(sys.modules, "langchain.chat_models", None)
    with pytest.raises(RuntimeError, match=r"too-many-hats\[llm\]"):
        build_vision_model(Settings())


def test_camera_settings():
    settings = Settings.from_env({})
    assert (settings.vision_model, settings.camera_interval, settings.camera_confirm) == ("openai:gpt-6-luna", 1.0, 2)
    assert settings.conversation_url == "ws://127.0.0.1:7860/rpc"
    custom = {
        "HATS_VISION_MODEL": "openai:other",
        "HATS_CAMERA_INTERVAL": "0.5",
        "HATS_CAMERA_CONFIRM": "1",
        "HATS_CONVERSATION_URL": "ws://reachy.local:7860/rpc",
    }
    settings = Settings.from_env(custom)
    assert (settings.vision_model, settings.camera_interval, settings.camera_confirm) == ("openai:other", 0.5, 1)
    assert settings.conversation_url == "ws://reachy.local:7860/rpc"
    for name, value in (
        ("HATS_CAMERA_INTERVAL", "0"),
        ("HATS_CAMERA_CONFIRM", "0"),
        ("HATS_CONVERSATION_URL", "http://x"),
    ):
        with pytest.raises(ValueError, match=name):
            Settings.from_env({name: value})


# The spotter


def spot(looks, confirm=2):
    spotter = HatSpotter(confirm)
    return [(event or {}).get("value") for event in map(spotter.update, looks)]


def test_one_look_is_not_enough_and_two_are():
    assert spot(["santa"]) == [None]
    assert spot(["santa", "santa"]) == [None, "santa"]


def test_a_held_picture_is_reported_once():
    assert spot(["santa"] * 6) == [None, "santa", None, None, None, None]


def test_a_gap_or_another_hat_starts_the_count_again():
    assert spot(["santa", "", "santa", "santa"]) == [None, None, None, "santa"]
    assert spot(["santa", "cap", "santa", "santa"]) == [None, None, None, "santa"]
    assert spot(["santa", "santa", "cap", "cap"]) == [None, "santa", None, "cap"]


def test_the_number_of_looks_is_configurable():
    assert spot(["santa", "santa"], confirm=1) == ["santa", None]
    assert spot(["santa"] * 4, confirm=3) == [None, None, "santa", None]


def test_forget_and_retry_report_a_hat_still_in_view_again():
    spotter = HatSpotter()
    assert [spotter.update("santa"), spotter.update("santa")] == [None, PLACED_SANTA]
    spotter.retry()
    assert spotter.update("santa") == PLACED_SANTA
    spotter.forget()
    assert [spotter.update("santa"), spotter.update("santa")] == [None, PLACED_SANTA]


# The loop


def watch(looks, *, frames=None, dispatch=None, confirm=2, wardrobe=lambda: LOOKS):
    """Run the camera loop over scripted frames and classifier answers; return (events, classifier calls)."""
    stop = threading.Event()
    events, calls = [], []
    frames = list(frames if frames is not None else [b"frame"] * len(looks))
    looks = list(looks)

    def fetch():
        frame = frames.pop(0)
        if not frames:
            stop.set()
        if isinstance(frame, Exception):
            raise frame
        return frame

    def classify(frame, hats):
        calls.append(dict(hats))
        seen = looks.pop(0)
        if isinstance(seen, Exception):
            raise seen
        return seen

    camera = CameraInput(fetch, classify, wardrobe, stop_event=stop, confirm=confirm, sleep=lambda seconds: None)
    camera.run(dispatch or (lambda event: events.append(event)))
    return events, calls


def test_a_confirmed_hat_is_dispatched_once(caplog):
    with caplog.at_level("INFO", logger="too_many_hats.robot.camera_input"):
        events, calls = watch(["", "santa", "santa", "santa", ""])
    assert events == [PLACED_SANTA] and len(calls) == 5 and calls[0] == LOOKS
    assert "camera confirmed santa" in caplog.text


def test_a_camera_gap_is_not_a_look_and_is_logged_once(caplog):
    with caplog.at_level("INFO", logger="too_many_hats.robot.camera_input"):
        events, calls = watch(["santa", "santa"], frames=[b"f", None, OSError("usb"), None, b"f"])
    assert events == [PLACED_SANTA] and len(calls) == 2  # the gap did not break the streak
    assert caplog.text.count("has no picture") == 1 and "camera is back" in caplog.text


def test_a_classifier_outage_changes_nothing_and_is_logged_once(caplog):
    with caplog.at_level("INFO", logger="too_many_hats.robot.camera_input"):
        events, _ = watch(["santa", TimeoutError("slow"), TimeoutError("slow"), "santa"])
    assert events == [PLACED_SANTA]
    assert caplog.text.count("Could not recognise") == 1 and "working again" in caplog.text


def test_a_failed_dispatch_is_retried_on_the_next_look(caplog):
    attempts = []

    def flaky(event):
        attempts.append(event)
        if len(attempts) < 3:
            raise RuntimeError("the app is restarting")

    watch(["santa"] * 5, dispatch=flaky)
    assert attempts == [PLACED_SANTA] * 3  # failed twice, delivered once, then quiet
    assert caplog.text.count("Could not deliver santa") == 1


def test_the_stop_event_ends_the_loop_and_the_default_wait_is_on_it():
    stop = threading.Event()
    camera = CameraInput(
        lambda: (stop.set(), b"f")[1], lambda frame, hats: "", lambda: LOOKS, stop_event=stop, interval=30
    )
    camera.run(lambda event: None)  # returns at once: waiting on a set event does not block


def test_the_wardrobe_is_asked_on_every_look():
    current = [{"santa": "a red Santa hat"}]

    def wardrobe():
        return current[0]

    stop = threading.Event()
    seen = []

    def classify(frame, hats):
        seen.append(list(hats))
        current[0] = {"cap": "a baseball cap"}
        if len(seen) == 2:
            stop.set()
        return ""

    CameraInput(lambda: b"f", classify, wardrobe, stop_event=stop, sleep=lambda seconds: None).run(lambda event: None)
    assert seen == [["santa"], ["cap"]]


def test_a_hat_shown_to_the_camera_activates_its_persona_through_the_hub():
    hub = SessionHub(build_graph(modes=TEST_MODES, default_mode="personas"), threshold=3, default_mode="personas")
    watch(["santa", "santa", "santa", "cap", "cap"], dispatch=hub.dispatcher("robot"))
    status = hub.status("robot")
    assert (status["active_persona"], status["hat_history"]) == ("Default", ["santa", "cap"])


# The conversation app's personalities


class FakeSocket:
    def __init__(self, server):
        self.server = server
        self.queue = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def send(self, raw):
        request = json.loads(raw)
        self.server.requests.append((request["method"], request["params"]))
        self.queue.append({"jsonrpc": "2.0", "method": "conversation.level", "params": {"rms": 0.1}})  # noise
        self.queue.append({"jsonrpc": "2.0", "id": request["id"], **self.server.answer(request)})

    def recv(self, timeout=None):
        return json.dumps(self.queue.pop(0))


class FakeConversationApp:
    """The conversation app's `/rpc`: a list of personalities, and a record of every request."""

    def __init__(self, choices=("default", "captain_circuit"), refuse=None, down=False):
        self.choices = list(choices)
        self.refuse = refuse
        self.down = down
        self.requests = []
        self.urls = []

    def connect(self, url):
        self.urls.append(url)
        if self.down:
            raise ConnectionRefusedError("nothing is listening")
        return FakeSocket(self)

    def answer(self, request):
        method, params = request["method"], request["params"]
        if method == self.refuse:
            return {"error": {"code": -32000, "message": "nope", "data": {"reason": "profile_locked"}}}
        if method == "personalities.list":
            return {"result": {"choices": self.choices, "current": "default"}}
        if method == "personalities.save":
            value = f"user_personalities/{params['name']}"
            self.choices.append(value)
            return {"result": {"ok": True, "value": value}}
        return {"result": {"ok": True, "status": "Applied personality and restarting backend."}}

    def client(self):
        return ConversationApp("ws://test/rpc", connect=self.connect)


HATS = {
    "pirate": {"persona": "Finance Manager", "personality": "captain_circuit"},
    "santa": {
        "persona": "Santa",
        "style": "a jolly Santa Claus",
        "greeting": "Ho, ho, ho!",
        "look": "a red Santa hat",
        "delivery": "Deep and jolly.",
    },
    "ghost": {"persona": "Ghost", "personality": "not_installed"},
}


def test_hats_are_cast_as_the_apps_own_personalities_or_get_one_made(caplog):
    server = FakeConversationApp()
    roles = cast(server.client(), HATS)
    assert roles == {"pirate": "captain_circuit", "santa": "user_personalities/hat_santa"}
    assert "not_installed" in caplog.text  # the ghost hat is left out, and says why
    (saved,) = [params for method, params in server.requests if method == "personalities.save"]
    assert (saved["name"], saved["greeting"], saved["overwrite"]) == ("hat_santa", "Ho, ho, ho!", True)
    assert "you are Santa: a jolly Santa Claus" in saved["instructions"] and "Deep and jolly." in saved["instructions"]
    assert server.urls == ["ws://test/rpc"] * 2


def test_instructions_work_for_a_hat_with_nothing_but_a_persona():
    text = hat_instructions("visor", {"persona": "Clerk"})
    assert "put on a visor hat" in text and "you are Clerk: a Clerk." in text and "How you sound" not in text


def test_a_hat_event_applies_its_personality_and_other_events_do_nothing():
    server = FakeConversationApp()
    switch = PersonaSwitcher(server.client(), {"pirate": "captain_circuit"})
    assert switch({"kind": "hat_placed", "value": "pirate"}) == "Applied personality and restarting backend."
    assert switch({"kind": "hat_placed", "value": "sombrero"}) is None
    assert switch({"kind": "hat_removed", "value": ""}) is None
    assert server.requests == [("personalities.apply", {"name": "captain_circuit"})]


def test_a_refusal_or_a_missing_app_is_an_error_that_names_the_method():
    with pytest.raises(ConversationAppError, match="refused personalities.apply: profile_locked"):
        PersonaSwitcher(FakeConversationApp(refuse="personalities.apply").client(), {"pirate": "x"})(
            {"kind": "hat_placed", "value": "pirate"}
        )
    with pytest.raises(ConversationAppError, match="did not answer personalities.list"):
        FakeConversationApp(down=True).client().personalities()


def test_the_real_connection_uses_the_websockets_client(monkeypatch):
    import websockets.sync.client

    seen = []
    monkeypatch.setattr(
        websockets.sync.client, "connect", lambda url, **kwargs: seen.append((url, kwargs)) or "socket"
    )
    from too_many_hats.personas import _connect

    assert _connect("ws://x/rpc") == "socket" and seen == [("ws://x/rpc", {"open_timeout": 5})]


def test_every_packaged_hat_can_be_cast_and_has_a_look_for_the_camera():
    hats = {name: hat for mode in MODES.values() for name, hat in mode.hats.items()}
    builtin = ("default", "captain_circuit", "chef_bot_appetit", "queen_antennette")
    roles = cast(FakeConversationApp(choices=builtin).client(), hats)
    assert set(roles) == set(hats) and all(hat.get("look") for hat in hats.values())
    assert roles["pirate"] == "captain_circuit" and roles["santa"] == "user_personalities/hat_santa"


# Watching for hats beside the conversation app


def test_watching_waits_for_the_app_then_casts_and_switches(caplog):
    from too_many_hats.personas import watch_hats

    server = FakeConversationApp()
    server.down = True
    stop = threading.Event()
    looks = iter(["pirate", "pirate"])
    waits = []

    def wait(seconds):
        waits.append(seconds)
        server.down = False  # the app comes up while we wait
        return False

    stop.wait = wait  # type: ignore[method-assign]

    def classify(frame, hats):
        assert set(hats) == {"pirate", "santa"}  # the ghost hat's personality does not exist
        seen = next(looks, None)
        if seen is None:
            stop.set()
            return ""
        return seen

    with caplog.at_level("INFO", logger="too_many_hats.personas"):
        watch_hats(lambda: b"frame", classify, HATS, server.client(), stop_event=stop, retry=0.5)
    assert waits[0] == 0.5 and "Waiting for the conversation app" in caplog.text
    assert ("personalities.apply", {"name": "captain_circuit"}) in server.requests
    assert "Watching for hats: pirate -> captain_circuit" in caplog.text


def test_watching_gives_up_quietly_when_stopped_before_the_app_appears():
    from too_many_hats.personas import watch_hats

    stop = threading.Event()
    stop.set()
    server = FakeConversationApp(down=True)
    watch_hats(lambda: b"frame", lambda frame, hats: "", HATS, server.client(), stop_event=stop)
    assert server.requests == []
