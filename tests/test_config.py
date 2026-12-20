"""Settings: defaults, overrides, and rejection of bad values by name. Never touches os.environ."""

import sys
import types

import pytest

from too_many_hats.config import Settings, build_model, configure_logging


def test_defaults():
    settings = Settings.from_env({})
    assert settings == Settings()
    assert (settings.threshold, settings.model, settings.model_timeout) == (3, None, 10.0)
    assert (settings.db_path, settings.host, settings.port) == ("hats.sqlite3", "127.0.0.1", 8765)
    assert (settings.log_level, settings.input, settings.output) == ("INFO", "none", "none")
    assert (settings.robot_session, settings.daemon_url, settings.speech) == (
        "robot",
        "http://127.0.0.1:8000",
        "robot",
    )
    assert (settings.nfc_interval, settings.nfc_absent_polls) == (0.25, 3)


def test_every_override():
    settings = Settings.from_env(
        {
            "HATS_THRESHOLD": "5",
            "HATS_MODEL": "anthropic:some-model",
            "HATS_MODEL_TIMEOUT": "2.5",
            "HATS_DB": ":memory:",
            "HATS_HOST": "0.0.0.0",
            "HATS_PORT": "9000",
            "HATS_LOG_LEVEL": "debug",
            "HATS_INPUT": "keyboard",
            "HATS_OUTPUT": "terminal",
            "HATS_ROBOT_SESSION": "stage-1",
            "HATS_DAEMON_URL": "http://reachy.local:8000/",
            "HATS_SPEECH": "off",
            "HATS_NFC_INTERVAL": "0.5",
            "HATS_NFC_ABSENT_POLLS": "6",
        }
    )
    assert settings == Settings(
        threshold=5,
        model="anthropic:some-model",
        model_timeout=2.5,
        db_path=":memory:",
        host="0.0.0.0",
        port=9000,
        log_level="DEBUG",
        input="keyboard",
        output="terminal",
        robot_session="stage-1",
        daemon_url="http://reachy.local:8000",
        speech="off",
        nfc_interval=0.5,
        nfc_absent_polls=6,
    )


@pytest.mark.parametrize(
    "name, value",
    [
        ("HATS_THRESHOLD", "0"),
        ("HATS_THRESHOLD", "abc"),
        ("HATS_PORT", "70000"),
        ("HATS_PORT", "0"),
        ("HATS_PORT", "abc"),
        ("HATS_MODEL_TIMEOUT", "0"),
        ("HATS_MODEL_TIMEOUT", "soon"),
        ("HATS_ROBOT_SESSION", "bad id!"),
        ("HATS_LOG_LEVEL", "LOUD"),
        ("HATS_INPUT", "telepathy"),
        ("HATS_OUTPUT", "hologram"),
        ("HATS_DAEMON_URL", "reachy.local:8000"),
        ("HATS_SPEECH", "loud"),
        ("HATS_NFC_INTERVAL", "0"),
        ("HATS_NFC_INTERVAL", "nan"),
        ("HATS_NFC_ABSENT_POLLS", "0"),
    ],
)
def test_invalid_value_names_the_variable(name, value):
    with pytest.raises(ValueError, match=name):
        Settings.from_env({name: value})


def test_empty_model_means_no_model():
    assert Settings.from_env({"HATS_MODEL": ""}).model is None
    assert build_model(Settings()) is None


def test_robot_defaults_keep_memory_in_process():
    assert Settings.from_env({}, robot=True).db_path == ":memory:"
    assert Settings.from_env({"HATS_DB": "robot.sqlite3"}, robot=True).db_path == "robot.sqlite3"


def test_model_without_langchain_explains_the_fix(monkeypatch):
    monkeypatch.setitem(sys.modules, "langchain.chat_models", None)
    with pytest.raises(RuntimeError, match=r"too-many-hats\[llm\]"):
        build_model(Settings(model="anthropic:some-model"))


def test_model_is_built_with_timeout_and_one_retry(monkeypatch):
    calls = []
    fake = types.ModuleType("langchain.chat_models")
    fake.init_chat_model = lambda name, **kwargs: calls.append((name, kwargs)) or "the model"
    monkeypatch.setitem(sys.modules, "langchain", types.ModuleType("langchain"))
    monkeypatch.setitem(sys.modules, "langchain.chat_models", fake)
    assert build_model(Settings(model="anthropic:some-model", model_timeout=4.0)) == "the model"
    assert calls == [("anthropic:some-model", {"timeout": 4.0, "max_retries": 1})]


def test_configure_logging_sets_the_level(monkeypatch):
    seen = {}
    monkeypatch.setattr("logging.basicConfig", lambda **kwargs: seen.update(kwargs))
    configure_logging("DEBUG")
    assert seen["level"] == "DEBUG"


def test_model_without_its_provider_package_explains_the_fix(monkeypatch):
    def init_chat_model(model, **kwargs):
        raise ImportError("Unable to import langchain_openai")

    fake = types.ModuleType("langchain.chat_models")
    fake.init_chat_model = init_chat_model
    monkeypatch.setitem(sys.modules, "langchain", types.ModuleType("langchain"))
    monkeypatch.setitem(sys.modules, "langchain.chat_models", fake)
    with pytest.raises(RuntimeError, match="HATS_MODEL.*langchain_openai"):
        build_model(Settings(model="openai:some-model"))
