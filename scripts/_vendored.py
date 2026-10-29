"""Vendored path prefixes, read from the code block in VENDORED.md.

Vendored folders are byte-for-byte upstream copies (see VENDORED.md). The
style checks skip them so an upstream update stays a clean re-copy. The
secrets check does not use this list: it scans vendored files too.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "VENDORED.md"
_BLOCK = re.compile(r"<!-- VENDORED_PATHS.*?-->\s*```\s*\n(.*?)```", re.S)


def vendored_prefixes(manifest: Path = MANIFEST) -> tuple[str, ...]:
    if not manifest.is_file():
        return ()
    match = _BLOCK.search(manifest.read_text(encoding="utf-8"))
    if not match:
        return ()
    return tuple(line.strip() for line in match.group(1).splitlines() if line.strip())


def is_vendored(rel: str, prefixes: tuple[str, ...] | None = None) -> bool:
    rel = rel.replace("\\", "/")
    return any(rel.startswith(p) for p in (vendored_prefixes() if prefixes is None else prefixes))
