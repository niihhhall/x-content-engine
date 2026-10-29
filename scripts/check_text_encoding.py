#!/usr/bin/env python3
"""Text I/O must state its encoding, so the engine behaves the same on Windows.

Python's default text encoding is the locale's. On Linux and macOS that is
UTF-8, so a `read_text()` without `encoding=` works and nobody notices. On
Windows it is usually cp1252: the same call misreads curly quotes and emoji in
scraped tweets, or fails on a byte cp1252 does not define. This project runs on
Windows, so the check matters here.

Static (AST) check, so a Linux CI run catches a new unencoded call. Adapted from
sergebulaev/x-skills (MIT). Vendored folders (VENDORED.md) are skipped.

Usage: python scripts/check_text_encoding.py
"""
from __future__ import annotations

import ast
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _vendored import is_vendored  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SKIP_DIRS = {"venv", "node_modules", "data", "__pycache__"}
MODE_CHARS = set("rwxabt+")


def sources() -> list[Path]:
    found = []
    for folder, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and (not d.startswith(".") or d == ".kiro")]
        for name in files:
            path = Path(folder, name)
            if name.endswith(".py") and not is_vendored(path.relative_to(ROOT).as_posix()):
                found.append(path)
    return sorted(found)


def unencoded_text_io(tree: ast.AST):
    """(line, call) for each text-mode open / read_text / write_text with no `encoding=`."""
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or any(k.arg == "encoding" for k in node.keywords):
            continue
        func = node.func
        name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", None)
        if name in ("read_text", "write_text"):
            yield node.lineno, name
        elif name == "open":
            # open(path, mode) for the builtin, path.open(mode) for pathlib. An
            # attribute call whose first argument is not a mode (webbrowser.open,
            # urlopen) is something else and is left alone.
            builtin = isinstance(func, ast.Name)
            args = node.args[1:] if builtin else node.args
            mode = args[0] if args else next(
                (k.value for k in node.keywords if k.arg == "mode"), None)
            if mode is None:
                # builtin open(path) is text mode. A bare attribute call with no
                # arguments at all, like path.open(), is pathlib's text mode too;
                # webbrowser.open(url) and urlopen(req) always pass an argument.
                if builtin or (not node.args and not node.keywords):
                    yield node.lineno, "open"
            elif isinstance(mode, ast.Constant) and isinstance(mode.value, str) \
                    and set(mode.value) <= MODE_CHARS and "b" not in mode.value:
                yield node.lineno, "open"


def main() -> int:
    problems = []
    scanned = 0
    for path in sources():
        rel = path.relative_to(ROOT).as_posix()
        try:
            tree = ast.parse(path.read_text(encoding="utf-8"))
        except (SyntaxError, UnicodeDecodeError) as exc:
            problems.append(f"{rel}: will not parse: {exc}")
            continue
        scanned += 1
        for line, call in unencoded_text_io(tree):
            problems.append(f"{rel}:{line}: {call}() without `encoding=`. "
                            "Pass encoding=\"utf-8\"; the locale default is cp1252 on Windows.")

    if problems:
        print("Text I/O without an encoding:\n" + "\n".join("  " + p for p in problems))
        return 1
    print(f"OK: {scanned} Python files, every text-mode read and write names its encoding.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
