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
# Binary files are skipped by content (a NUL byte), not by suffix, so any new
# text type (.html, .ts, .css, ...) is scanned without editing this list.
BINARY_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".ico", ".pdf", ".zip",
                   ".gz", ".woff", ".woff2", ".ttf", ".otf", ".mp4", ".mp3", ".wav"}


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


def read_text(path: Path) -> str | None:
    """The file as UTF-8 text, or None if it is binary. Raises on a text file that is not UTF-8."""
    data = path.read_bytes()
    if b"\0" in data[:8192]:
        return None
    return data.decode("utf-8")


def main() -> int:
    problems: list[str] = []
    files = candidate_files()
    scanned = 0
    for rel in files:
        path = ROOT / rel
        if path.suffix.lower() in BINARY_SUFFIXES or not path.is_file():
            continue
        try:
            text = read_text(path)
        except (UnicodeDecodeError, OSError) as exc:
            # a text file we cannot read could hide a dash, so it fails the check
            problems.append(f"{rel}: could not be read as UTF-8 ({type(exc).__name__}); save it as UTF-8")
            continue
        if text is None:
            print(f"skipped binary file: {rel}", file=sys.stderr)
            continue
        scanned += 1
        for line_no, col, name in find_dashes(text):
            problems.append(f"{rel}:{line_no}:{col}: {name}")

    if problems:
        print("Dash problems (use a comma, colon, 'to' or a plain hyphen instead):\n"
              + "\n".join("  " + p for p in problems))
        return 1

    print(f"OK: {scanned} text files scanned of {len(files)} committable files, "
          "no em dashes or en dashes.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
