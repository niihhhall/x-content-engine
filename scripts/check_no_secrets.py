#!/usr/bin/env python3
"""Fail if a credential, or a file that holds one, is (or is about to be) committed.

`.gitignore` only stops *untracked* files from being added. Renaming a tracked
`.env.example` to `.env` commits a real `.env` straight past it, and removing it
in a later commit leaves the blob reachable in history. So this scans what git
would commit: tracked files plus untracked files that are not ignored.

Usage: python scripts/check_no_secrets.py
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Files that hold credentials by definition, wherever they sit in the tree.
FORBIDDEN_NAMES = re.compile(r"(^|/)\.env(\.[^/]*)?$")
# The documented templates carry no secrets.
TEMPLATE_NAMES = re.compile(r"(^|/)\.env\.(example|sample|template)$")

# Real key shapes, with enough trailing entropy to skip doc placeholders.
SECRET_PATTERNS = [
    ("Anthropic key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}")),
    ("OpenAI key", re.compile(r"\bsk-(proj-)?[A-Za-z0-9_-]{40,}")),
    ("Slack bot token", re.compile(r"\bxoxb-[0-9]{6,}-[0-9]{6,}-[A-Za-z0-9]{16,}")),
    ("Slack app token", re.compile(r"\bxapp-[0-9]-[A-Z0-9]{6,}-[0-9]{6,}-[A-Za-z0-9]{16,}")),
    ("Apify token", re.compile(r"\bapify_api_[A-Za-z0-9]{30,}")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Private key block", re.compile(r"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----")),
]

TEXT_SUFFIXES = {".md", ".py", ".json", ".yml", ".yaml", ".txt", ".sh", ".toml",
                 ".cfg", ".ini", ".env", ".example", ".sql", ""}

# Personal templates: they must never be committed once filled.
PERSONAL_TEMPLATES = {".kiro/steering/voice-profile.md", ".kiro/steering/story-bank.md"}
FILLED_MARKER = re.compile(r"^\s*[-*]?\s*filled:\s*yes\b", re.M | re.I)


def candidate_files() -> list[str]:
    """Tracked files plus untracked-but-not-ignored ones (works before the first commit)."""
    out = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout
    return sorted({p for p in out.split("\0") if p})


def personal_handle() -> str | None:
    """The owner's X handle from X_HANDLE (environment or the local .env), lowercased.

    CI has no .env, so this check only runs on the owner's machine, which is
    where a handle would be typed into a file in the first place.
    """
    value = os.environ.get("X_HANDLE")
    env_file = ROOT / ".env"
    if not value and env_file.is_file():
        match = re.search(r"^X_HANDLE=(.*)$", env_file.read_text(encoding="utf-8"), re.M)
        value = match.group(1).split("#")[0] if match else None
    value = (value or "").strip().lstrip("@").lower()
    return value or None


def main() -> int:
    problems: list[str] = []
    files = candidate_files()
    handle = personal_handle()

    for rel in files:
        if FORBIDDEN_NAMES.search(rel) and not TEMPLATE_NAMES.search(rel):
            problems.append(
                f"{rel}: a .env file would be committed. Add it to .gitignore or "
                f"`git rm --cached {rel}`, then rotate anything it held.")

        path = ROOT / rel
        if path.suffix.lower() not in TEXT_SUFFIXES or not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue

        if rel in PERSONAL_TEMPLATES and FILLED_MARKER.search(text[:4000]):
            problems.append(
                f"{rel}: marked `filled: yes` and not ignored. It holds personal "
                f"material; keep it in .gitignore.")

        if handle and re.search(rf"(?<![A-Za-z0-9_]){re.escape(handle)}(?![A-Za-z0-9_])",
                                text, re.I):
            problems.append(f"{rel}: contains your X handle (X_HANDLE). Keep it in .env only; "
                            "the repo is meant to be public.")

        for label, pattern in SECRET_PATTERNS:
            match = pattern.search(text)
            if match:
                line = text[:match.start()].count("\n") + 1
                problems.append(f"{rel}:{line}: looks like a live {label}. If real, rotate it.")

    if problems:
        print("Credential problems:\n" + "\n".join("  " + p for p in problems))
        return 1

    print(f"OK: {len(files)} committable files, no .env and no credential patterns.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
