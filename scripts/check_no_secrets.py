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

    The .env file is parsed with python-dotenv, the same parser the engine uses,
    so quotes and inline comments are handled. In CI the value comes from the
    `X_HANDLE` repository secret. Pull requests from forks get no secrets, so for
    them the handle part of the check is skipped (the key checks still run).
    """
    value = os.environ.get("X_HANDLE")
    env_file = ROOT / ".env"
    if not value and env_file.is_file():
        try:
            from dotenv import dotenv_values
        except ImportError:  # pragma: no cover
            dotenv_values = None
        if dotenv_values is not None:
            value = dotenv_values(env_file, encoding="utf-8").get("X_HANDLE")
    value = (value or "").strip().strip("\"'").strip().lstrip("@").lower()
    return value or None


def staged_files() -> list[str]:
    """Files added, copied, modified or renamed in the index (what the next commit holds)."""
    out = subprocess.run(
        ["git", "diff", "--cached", "--name-only", "-z", "--diff-filter=ACMR"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout
    return sorted({p for p in out.split("\0") if p})


def staged_text(rel: str) -> str | None:
    """The staged (index) version of a file as UTF-8, or None if it is not readable text."""
    data = subprocess.run(["git", "show", f":{rel}"], cwd=ROOT,
                          capture_output=True, check=True).stdout
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return None


def scan_text(label: str, rel: str, text: str, handle: str | None, problems: list[str]) -> None:
    """Personal-template, handle and key-shape checks on one version of a file."""
    if rel in PERSONAL_TEMPLATES and FILLED_MARKER.search(text[:4000]):
        problems.append(
            f"{label}: marked `filled: yes` and not ignored. It holds personal "
            f"material; keep it in .gitignore.")

    # re.escape keeps the handle literal, so the pattern cannot backtrack badly.
    if handle and re.search(rf"(?<![A-Za-z0-9_]){re.escape(handle)}(?![A-Za-z0-9_])",
                            text, re.I):
        problems.append(f"{label}: contains your X handle (X_HANDLE). Keep it in .env only; "
                        "the repo is meant to be public.")

    for name, pattern in SECRET_PATTERNS:
        match = pattern.search(text)
        if match:
            line = text[:match.start()].count("\n") + 1
            problems.append(f"{label}:{line}: looks like a live {name}. If real, rotate it.")


def main() -> int:
    problems: list[str] = []
    files = candidate_files()
    handle = personal_handle()
    working: dict[str, str] = {}

    for rel in files:
        if FORBIDDEN_NAMES.search(rel) and not TEMPLATE_NAMES.search(rel):
            problems.append(
                f"{rel}: a .env file would be committed. Add it to .gitignore or "
                f"`git rm --cached {rel}`, then rotate anything it held.")

        path = ROOT / rel
        if path.suffix.lower() not in TEXT_SUFFIXES or not path.is_file():
            continue
        try:
            working[rel] = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        scan_text(rel, rel, working[rel], handle, problems)

    # The index can differ from the working tree: a secret or handle that was
    # staged and then removed only on disk would still be committed.
    for rel in staged_files():
        if Path(rel).suffix.lower() not in TEXT_SUFFIXES:
            continue
        text = staged_text(rel)
        if text is not None and text != working.get(rel):
            scan_text(f"{rel} (staged)", rel, text, handle, problems)

    if problems:
        print("Credential problems:\n" + "\n".join("  " + p for p in problems))
        return 1

    print(f"OK: {len(files)} committable files plus staged changes, no .env and no "
          "credential patterns.")
    return 0

if __name__ == "__main__":
    sys.exit(main())
