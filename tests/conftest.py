"""Shared test setup."""

import pytest


@pytest.fixture(autouse=True)
def no_env_file(monkeypatch):
    """Keep a developer's own `.env` (API keys, a chosen mode) out of every test."""
    monkeypatch.setenv("HATS_ENV_FILE", "off")
