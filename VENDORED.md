# Vendored and adapted code

This project builds on two MIT-licensed open source projects. Both licenses
are kept, and every copied or adapted file is listed here.

## How the two kinds differ

| Kind | Meaning | Repo checks |
|---|---|---|
| **Vendored** | Copied byte for byte from upstream. Never edited here, so an update is a clean re-copy. Bugs are reported upstream. | Skipped by the dash, Markdown reference and text-encoding checks (paths listed in `VENDORED_PATHS` below). Still scanned for secrets and the owner's handle; frontmatter must still parse. |
| **Adapted** | Started from upstream, then rewritten for this project. Owned here. | All checks apply. |

## last30days (vendored)

- Upstream: https://github.com/mvanhorn/last30days-skill
- License: MIT, Copyright (c) 2026 Matt Van Horn. Kept at `.kiro/skills/last30days/LICENSE`.
- Version: 3.31.0, commit `7efc0ef764765ed9ceff5ce1204462b35b89d680` (2026-10-28).
- Copied: `skills/last30days/` to `.kiro/skills/last30days/`, minus `assets/` (demo images and audio, about 14 MB, not used by the skill).
- Role here: the research step. It pulls the last 30 days of posts from Reddit, X, YouTube, Hacker News and the web on a topic, so drafts start from what people say now. It runs as a Kiro skill and as `python .kiro/skills/last30days/scripts/last30days.py`. Python 3.12+, no extra packages.
- Keys: it works with none; optional keys are listed in its `SKILL.md`. Use spare accounts only for any X or Reddit cookies.

To update: copy the upstream `skills/last30days/` folder again (minus `assets/`), keep the `LICENSE`, then change the version and commit above.

## fastfetch (vendored)

- Upstream: https://github.com/unik47/fastfetch
- License: the upstream repo has no license file yet. Used here with the owner's
  permission (Nihal, 2026-10-29). Add a license upstream before this repo goes public.
- Version: commit `7c07ccfce3b5943c6e84f144a23a9bceae01c8e2` (2026-10-23).
- Copied: the whole repo to `vendor/fastfetch/`, minus `venv/`, `run/`, `cache/` and `keys.json`.
- Role here: web research and fact checks. `ff research` searches 3 to 5 angles and reads the
  useful pages; `ff get` reads given URLs; `ff decide` says which claims need the web. Every
  answer is one JSON object with an honest `DONE` or `SHORT n/N` verdict.
- How the engine calls it: `src/engine/research/fastfetch.py` (runs `vendor/fastfetch/ff.py`
  with this project's Python). Agent rule: `.kiro/steering/web-research.md`.
- Keys: all optional. Set `FF_SERPER_KEY`, `FF_PARALLEL_KEY`, `FF_TAVILY_KEY`, `FF_BRAVE_KEY`
  in `.env`; environment values win over `keys.json`. Keyed API lanes are used first; the
  bing, brave and ddg page-copy lanes are a last resort with strict caps.
- State it writes (gitignored): `vendor/fastfetch/run/` (lane counters, warm helper) and
  `vendor/fastfetch/cache/` (1-hour page cache).

To update: copy the upstream repo again with the same exclusions, then change the commit above
and run `python vendor/fastfetch/ff.py test`.

## x-skills (adapted)

- Upstream: https://github.com/sergebulaev/x-skills
- License: MIT, Copyright (c) 2026 Sergey Bulaev. Kept in the root `LICENSE`.
- Based on: commit `f52d7c64258de02a990eceee4378cef2c87c5600` (2026-10-27), v1.0.36.
- Adapted into this repo:
  - Skills: `x-post-writer`, `x-thread-builder`, `x-humanizer`, `x-hook-extractor`, `x-content-planner`
  - References: `references/hook-formulas.md`, `references/algorithm-heuristics.md`, `references/untrusted-content.md`
  - Steering: `.kiro/steering/voice-rules.md`, and the voice profile and story bank templates
  - Python: `src/engine/url_parser.py`, `src/engine/apify_client.py`, `src/engine/_env.py`
  - Checks: `scripts/check_no_secrets.py`, `scripts/check_frontmatter.py`, `scripts/check_markdown_references.py`, `scripts/check_text_encoding.py`
- Changed here: no em dashes or en dashes, Zernio and Slack instead of Publora, a database-backed voice corpus, and removal of the reply, repurposer, profile and illustration skills.

## Paths the checks treat as vendored

<!-- VENDORED_PATHS: one path prefix per line, read by scripts/_vendored.py -->
```
.kiro/skills/last30days/
vendor/fastfetch/
```
