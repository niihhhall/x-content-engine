#!/usr/bin/env python3
"""Fail if any committable text file contains an em dash or an en dash.

Nihal's rule (.kiro/steering/no-dashes.md): this project never writes U+2014
(em dash) or U+2013 (en dash), in docs, skills, code, config or anything else.
This scans what git would commit: tracked files and untracked files that are
not ignored (working tree), plus the staged version of every staged file.
Vendored upstream copies listed in VENDORED.md are skipped: they stay
byte-identical to upstream, and no draft text comes from them. Gitignored private files (voice profile, story bank, data/) are
not scanned.

Usage: python scripts/check_no_dashes.py
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _vendored import is_vendored  # noqa: E402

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
    return sorted({p for p in out.split("\0") if p and not is_vendored(p)})


def find_dashes(text: str) -> list[tuple[int, int, str]]:
    """(line, column, name) for every em dash or en dash in the text. Both are 1-based."""
    hits = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        for col, ch in enumerate(line, start=1):
            if ch in DASHES:
                hits.append((line_no, col, DASHES[ch]))
    return hits


def staged_files() -> list[str]:
    """Files added, copied, modified or renamed in the index (what the next commit holds)."""
    out = subprocess.run(
        ["git", "diff", "--cached", "--name-only", "-z", "--diff-filter=ACMR"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout
    return sorted({p for p in out.split("\0") if p and not is_vendored(p)})


def staged_bytes(rel: str) -> bytes:
    """The staged (index) version of a file."""
    return subprocess.run(["git", "show", f":{rel}"], cwd=ROOT,
                          capture_output=True, check=True).stdout


def decode(data: bytes) -> str | None:
    """Bytes as UTF-8 text, or None if they are binary. Raises on text that is not UTF-8."""
    if b"\0" in data[:8192]:
        return None
    return data.decode("utf-8")


def read_utf8(path: Path) -> str | None:
    """The file as UTF-8 text, or None if it is binary. Raises on a text file that is not UTF-8."""
    return decode(path.read_bytes())


def scan(label: str, data: bytes, problems: list[str]) -> bool:
    """Add every dash in `data` to `problems`. Returns True if the bytes were text and got scanned."""
    try:
        text = decode(data)
    except UnicodeDecodeError:
        # a text file we cannot read could hide a dash, so it fails the check
        problems.append(f"{label}: could not be read as UTF-8; save it as UTF-8")
        return False
    if text is None:
        print(f"skipped binary file: {label}", file=sys.stderr)
        return False
    for line_no, col, name in find_dashes(text):
        problems.append(f"{label}:{line_no}:{col}: {name}")
    return True


def main() -> int:
    problems: list[str] = []
    files = candidate_files()
    scanned = 0
    working: dict[str, bytes] = {}
    for rel in files:
        path = ROOT / rel
        if path.suffix.lower() in BINARY_SUFFIXES or not path.is_file():
            continue
        try:
            working[rel] = path.read_bytes()
        except OSError as exc:
            problems.append(f"{rel}: could not be read ({type(exc).__name__})")
            continue
        scanned += scan(rel, working[rel], problems)

    # The index can differ from the working tree: a dash that was staged and
    # then removed only on disk would still be committed.
    for rel in staged_files():
        if Path(rel).suffix.lower() in BINARY_SUFFIXES:
            continue
        data = staged_bytes(rel)
        if data != working.get(rel):
            scanned += scan(f"{rel} (staged)", data, problems)

    if problems:
        print("Dash problems (use a comma, colon, 'to' or a plain hyphen instead):\n"
              + "\n".join("  " + p for p in problems))
        return 1

    print(f"OK: {scanned} text versions scanned ({len(files)} committable files plus staged "
          "changes), no em dashes or en dashes.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
