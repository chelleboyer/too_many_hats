"""The terminal entry point."""

import runpy

import pytest

from too_many_hats import cli


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    for name in ("HATS_MODEL", "HATS_THRESHOLD", "HATS_LOG_LEVEL", "HATS_INPUT", "HATS_OUTPUT", "HATS_PORT"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(cli, "configure_logging", lambda level: None)


def type_lines(monkeypatch, lines):
    typed = iter(lines)
    monkeypatch.setattr("builtins.input", lambda _prompt: next(typed))


def test_the_terminal_app_plays_a_hat_and_reports_status(monkeypatch, capsys):
    type_lines(monkeypatch, ["crown", "status", "remove", "quit"])
    cli.main()
    out = capsys.readouterr().out
    assert "[regal]\n[upright]\nI am the Executive!" in out
    assert "Persona: Executive\nResponsibilities: Strategic planning, Decision making, Delegation\nFatigue: 1" in out
    assert "Hat removed." in out


def test_end_of_input_ends_the_app(monkeypatch, capsys):
    type_lines(monkeypatch, [])
    monkeypatch.setattr("builtins.input", lambda _prompt: (_ for _ in ()).throw(EOFError))
    cli.main()
    assert "Use ask <question>" in capsys.readouterr().out


def test_python_dash_m_runs_the_terminal_app(monkeypatch, capsys):
    type_lines(monkeypatch, ["quit"])
    runpy.run_module("too_many_hats", run_name="__main__")
    assert "Use ask <question>" in capsys.readouterr().out


def test_a_bad_setting_exits_2_with_one_line(monkeypatch, capsys):
    monkeypatch.setenv("HATS_THRESHOLD", "zero")
    with pytest.raises(SystemExit) as exit_info:
        cli.main()
    assert exit_info.value.code == 2
    assert capsys.readouterr().err.strip().startswith("HATS_THRESHOLD must be")
