# X Content Engine

Turns YouTube, Reddit, Digg/news and competitor X content into X posts, threads
and X articles in [@_niihhhall](https://x.com/_niihhhall)'s voice. Every draft
is approved in Slack before Zernio publishes it. Target: 5 posts and 1 article
a day, English only.

Full spec: [docs/PRD.md](docs/PRD.md).

## Layout

```
.kiro/skills/      x-post-writer, x-thread-builder, x-humanizer, x-hook-extractor, x-content-planner
.kiro/steering/    change-policy, voice-rules (always on), voice-profile + story-bank (private, gitignored)
references/        hook-formulas (X1-X11), algorithm-heuristics
src/engine/        Python package: url_parser, apify_client, _env (more modules per PRD section 12)
config/settings.yaml   non-secret settings
db/schema.sql      Neon Postgres + pgvector schema
scripts/           repo checks
.env.example       secrets template (copy to .env, never commit it)
```

## Setup and checks

```
python -m pip install -r requirements.txt
python scripts/check_no_secrets.py
python scripts/check_frontmatter.py
python scripts/check_markdown_references.py
python scripts/check_actor_inputs.py   # needs network; exit 2 = Apify unreachable
```

The first three also run in CI (`.github/workflows/verify-references.yml`).

## Credit

Based on sergebulaev/x-skills (MIT). See [LICENSE](LICENSE).
