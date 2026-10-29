#!/usr/bin/env python3
"""Fail if any committable text file contains an em dash or an en dash.

Nihal's rule (.kiro/steering/no-dashes.md): this project never writes U+2014
(em dash) or U+2013 (en dash), in docs, skills, code, config or anything else.
This scans what git would commit: tracked files plus untracked files that are
not ignored. Gitignored private files (voice profile, story bank, data/) are
not scanned.

Usage: python scripts/check_no_dashes.py
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

DASHES = {"\u2014": "em dash", "\u2013": "en dash"}
TEXT_SUFFIXES = {".md", ".py", ".json", ".yml", ".yaml", ".txt", ".sh", ".toml",
                 ".cfg", ".ini", ".example", ".sql", ".ps1", ""}


def candidate_files() -> list[str]:
    """Tracked files plus untracked-but-not-ignored ones."""
    out = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout
    return sorted({p for p in out.split("\0") if p})


def find_dashes(text: str) -> list[tuple[int, int, str]]:
    """(line, column, name) for every em dash or en dash in the text. Both are 1-based."""
    hits = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        for col, ch in enumerate(line, start=1):
            if ch in DASHES:
                hits.append((line_no, col, DASHES[ch]))
    return hits


def main() -> int:
    problems: list[str] = []
    files = candidate_files()
    for rel in files:
        path = ROOT / rel
        if path.suffix.lower() not in TEXT_SUFFIXES or not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for line_no, col, name in find_dashes(text):
            problems.append(f"{rel}:{line_no}:{col}: {name}")

    if problems:
        print("Dash problems (use a comma, colon, 'to' or a plain hyphen instead):\n"
              + "\n".join("  " + p for p in problems))
        return 1

    print(f"OK: {len(files)} committable files, no em dashes or en dashes.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
