"""Load the workspace .env when python-dotenv is available."""
from __future__ import annotations

from pathlib import Path

# src/engine/_env.py -> parents[2] is the workspace root.
WORKSPACE_ROOT = Path(__file__).resolve().parents[2]

_ENV_LOADED = False


def load_env(force: bool = False) -> None:
    """Load environment variables from <workspace>/.env if python-dotenv is installed.

    Safe no-op if python-dotenv is missing or .env does not exist. Existing
    environment variables are preserved (never overridden).
    """
    global _ENV_LOADED
    if _ENV_LOADED and not force:
        return

    try:
        from dotenv import load_dotenv

        env_file = WORKSPACE_ROOT / ".env"
        if env_file.is_file():
            load_dotenv(env_file, override=False)
    except ImportError:
        pass

    _ENV_LOADED = True
