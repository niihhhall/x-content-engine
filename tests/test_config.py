"""The owner's handle comes from X_HANDLE, never from a committed file."""
import pytest

from engine import config


def test_handle_from_env_strips_at(monkeypatch):
    monkeypatch.setenv("X_HANDLE", " @example_user ")
    assert config.my_handle() == "example_user"


def test_missing_handle_stops_with_a_clear_message(monkeypatch):
    monkeypatch.setenv("X_HANDLE", "")
    monkeypatch.setattr(config, "load_settings", lambda: {"me": {"handle": ""}})
    with pytest.raises(SystemExit, match="X_HANDLE"):
        config.my_handle()


def test_committed_settings_hold_no_handle():
    config.load_settings.cache_clear()
    assert not (config.load_settings().get("me") or {}).get("handle")
