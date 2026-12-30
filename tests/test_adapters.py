"""Adapters: the fake robot and fake reader behave like the real interfaces."""

import time

from wardrobe import TEST_HATS

from too_many_hats.adapters import (
    INPUTS,
    OUTPUTS,
    InputAdapter,
    KeyboardInput,
    OutputAdapter,
    ScriptedInput,
    TerminalOutput,
    RecordingOutput,
    make_player,
)


ACTIONS = [("move", "droop"), ("say", "hello"), ("pause", 3), ("say", "bye")]


def test_recording_output_plays_in_order_without_waiting():
    output = RecordingOutput()
    started = time.monotonic()
    make_player(output)(ACTIONS)
    assert output.played == ACTIONS
    assert time.monotonic() - started < 1


def test_actions_may_be_lists():
    output = RecordingOutput()
    make_player(output)([list(action) for action in ACTIONS])
    assert output.played == ACTIONS


def test_unknown_kind_is_skipped_with_a_warning(caplog):
    output = RecordingOutput()
    with caplog.at_level("WARNING", logger="too_many_hats.adapters"):
        make_player(output)([("dance", "macarena"), ("say", "hello")])
    assert output.played == [("say", "hello")]
    assert "dance" in caplog.text


def test_a_failed_action_does_not_skip_the_rest(caplog):
    class MuteOutput(RecordingOutput):
        def say(self, text):
            raise RuntimeError("speaker unplugged")

    output = MuteOutput()
    make_player(output)(ACTIONS)
    assert output.played == [("move", "droop"), ("pause", 3)]
    assert "speaker unplugged" in caplog.text


def test_terminal_output_prints_what_the_old_play_printed(capsys, monkeypatch):
    slept = []
    monkeypatch.setattr(time, "sleep", slept.append)
    make_player(TerminalOutput())(ACTIONS)
    assert capsys.readouterr().out == "[droop]\nhello\nbye\n"
    assert slept == [3]


def test_scripted_input_dispatches_in_order():
    events = [{"kind": "hat_placed", "value": "crown"}, {"kind": "hat_removed", "value": ""}]
    seen = []
    ScriptedInput(events).run(seen.append)
    assert seen == events


def test_keyboard_input_dispatches_only_valid_commands(monkeypatch, capsys):
    typed = iter(["crown", "nonsense", "quit"])
    monkeypatch.setattr("builtins.input", lambda _prompt: next(typed))
    seen = []
    KeyboardInput(TEST_HATS).run(lambda event: seen.append(event))
    assert seen == [{"kind": "hat_placed", "value": "crown"}]
    assert "Unknown command" in capsys.readouterr().out


def test_fakes_and_rehearsal_devices_satisfy_the_interfaces():
    outputs: list[OutputAdapter] = [RecordingOutput(), TerminalOutput()]
    inputs: list[InputAdapter] = [KeyboardInput(TEST_HATS), ScriptedInput([])]
    assert outputs and inputs
    assert INPUTS == {"none": None, "keyboard": KeyboardInput}
    assert OUTPUTS == {"none": None, "terminal": TerminalOutput}
