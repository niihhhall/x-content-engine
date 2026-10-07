#!/usr/bin/env python3
"""Parse every .kiro/skills/*/SKILL.md frontmatter with a strict YAML loader.

Counting directories does not tell you a skill loads: an unescaped quote in a
long `description` can end the scalar early, the frontmatter fails to parse,
and the loader skips the skill in silence. This checks what a strict loader
sees. It also requires `name` to equal the folder name.

Usage: python scripts/check_frontmatter.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    print("PyYAML is required: pip install -r requirements.txt", file=sys.stderr)
    raise SystemExit(2)

ROOT = Path(__file__).resolve().parents[1]
SKILLS = ROOT / ".kiro" / "skills"
FRONTMATTER = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n", re.S)
REQUIRED = ("name", "description")


def main() -> int:
    problems: list[str] = []
    docs = sorted(SKILLS.glob("*/SKILL.md"))
    if not docs:
        print(f"No skills found under {SKILLS.relative_to(ROOT)}")
        return 1

    for path in docs:
        rel = path.relative_to(ROOT).as_posix()
        match = FRONTMATTER.match(path.read_text(encoding="utf-8"))
        if not match:
            problems.append(f"{rel}: no YAML frontmatter block")
            continue
        try:
            data = yaml.safe_load(match.group(1))
        except yaml.YAMLError as exc:
            problems.append(f"{rel}: frontmatter does not parse ({str(exc).splitlines()[0]})")
            continue
        if not isinstance(data, dict):
            problems.append(f"{rel}: frontmatter is not a mapping")
            continue
        for key in REQUIRED:
            value = data.get(key)
            if not isinstance(value, str) or not value.strip():
                problems.append(f"{rel}: '{key}' is missing or empty")
        name = data.get("name")
        if isinstance(name, str) and name != path.parent.name:
            problems.append(f"{rel}: name '{name}' does not match folder '{path.parent.name}'")

    if problems:
        print("Frontmatter problems:\n" + "\n".join("  " + p for p in problems))
        return 1

    print(f"OK: {len(docs)} skills parse and declare name and description.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
