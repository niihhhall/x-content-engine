"""Load non-secret settings from config/settings.yaml, and the owner's X handle."""
from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

from ._env import WORKSPACE_ROOT, load_env

SETTINGS_PATH = WORKSPACE_ROOT / "config" / "settings.yaml"
HANDLE_ENV = "X_HANDLE"


@lru_cache(maxsize=1)
def load_settings(path: Path = SETTINGS_PATH) -> dict[str, Any]:
    with open(path, encoding="utf-8") as fh:
        data = yaml.safe_load(fh) or {}
    if not isinstance(data, dict):
        raise ValueError(f"{path} must hold a mapping at the top level")
    return data


def my_handle() -> str:
    """The owner's X handle, without @.

    Read from X_HANDLE in the environment or .env first, so the handle never has
    to be committed. `me.handle` in settings.yaml is a fallback for local use.
    """
    load_env()
    handle = (os.environ.get(HANDLE_ENV) or (load_settings().get("me") or {}).get("handle") or "")
    handle = str(handle).strip().lstrip("@")
    if not handle:
        raise SystemExit(f"Set {HANDLE_ENV} in .env (your X handle, without @)")
    return handle
