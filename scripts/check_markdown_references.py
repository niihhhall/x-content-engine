#!/usr/bin/env python3
"""Check backticked Markdown references resolve.

Every backticked path ending in ``.md`` in ``.kiro/skills``, ``.kiro/steering``,
``references/`` and ``docs/`` must resolve either relative to the citing file
(``references/X.md``, ``../../../references/X.md``) or relative to the
repository root (``docs/PRD.md``, ``.kiro/steering/voice-profile.md``).

Usage: python scripts/check_markdown_references.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _vendored import is_vendored  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SCAN = [ROOT / ".kiro" / "skills", ROOT / ".kiro" / "steering", ROOT / "references", ROOT / "docs"]
REFERENCE = re.compile(r"`((?:\.\.?/)*[A-Za-z0-9_.\-]+(?:/[A-Za-z0-9_.\-]+)*\.md)(?:#[^`]*)?`")


def documents() -> list[Path]:
    found: list[Path] = []
    for folder in SCAN:
        if folder.is_dir():
            found += sorted(p for p in folder.rglob("*.md")
                            if not is_vendored(p.relative_to(ROOT).as_posix()))
    return found


# Private, gitignored files. They exist only on the owner's machine, so a fresh
# CI checkout won't have them. References to them are valid even when missing.
PRIVATE = {
    (ROOT / ".kiro" / "steering" / "voice-profile.md").resolve(),
    (ROOT / ".kiro" / "steering" / "story-bank.md").resolve(),
}


def resolves(document: Path, ref: str) -> bool:
    candidates = [(document.parent / ref).resolve(), (ROOT / ref).resolve()]
    return any(path.is_file() or path in PRIVATE for path in candidates)


def main() -> int:
    broken: list[str] = []
    docs = documents()

    for document in docs:
        text = document.read_text(encoding="utf-8")
        for match in REFERENCE.finditer(text):
            ref = match.group(1)
            if "://" in ref or ref.startswith("/"):
                continue
            if not resolves(document, ref):
                broken.append(f"{document.relative_to(ROOT).as_posix()}: {ref}")

    if broken:
        print("Broken Markdown references:\n" + "\n".join("  " + b for b in broken))
        return 1

    print(f"OK: all Markdown references in {len(docs)} files resolve.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
