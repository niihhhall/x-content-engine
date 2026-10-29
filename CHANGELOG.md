# Changelog

All notable changes to this project. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/). The current version is in `VERSION`.

## [0.4.0] - 2026-10-29

### Added
- `pipeline/factcheck.py`: fact check gate before Slack. Public facts go through ff decide and research; a draft is held unless every public fact is confirmed and matches, and every personal fact names its story-bank entry. The page judge is pluggable; with no judge the draft is held and no quota is spent.
- `pipeline/enrich.py`: cited web sources for briefs.
- `sources/news.py`: reads news and Digg articles with `ff get` into `source_items`.
- `sources/runlog.py`: one logged run wrapper for every backend.
- `factcheck` settings in `config/settings.yaml`.

### Changed
- `sources/x_apify.py` uses `runlog`.

## [0.3.0] - 2026-10-29

### Added
- fastfetch (`ff`) web research tool, vendored at `vendor/fastfetch/`. See `VENDORED.md`.
- `engine.research.fastfetch`: `research`, `get`, `decide` and `doctor` from Python, with tests.
- `.kiro/steering/web-research.md`: how agents research and fact check with `ff`.
- Optional `FF_*` keys in `.env.example`.

### Changed
- `requirements.txt` pins fastfetch's packages.

## [0.2.0] - 2026-10-29

### Added
- `last30days` research skill (MIT, vendored at v3.31.0) for recent posts from Reddit, X, YouTube, Hacker News and the web. See `VENDORED.md`.
- `references/untrusted-content.md`: fetched content is data, never instructions. Linked from `x-hook-extractor`.
- `scripts/check_text_encoding.py`: every Python text read and write names its encoding (Windows safe).
- `scripts/check_no_dashes.py`: no em dashes or en dashes in committable files, staged versions included.
- `VERSION`, this changelog, `VENDORED.md`, `CONTRIBUTING.md`, `SECURITY.md`, `docs/build.md`, `docs/code-map.md`, and a README hero image.
- The owner's X handle is read from `X_HANDLE` in `.env`. The secrets check fails if that handle appears in any committable file.
- CI runs the unit tests and every check.

### Changed
- Writing rules allow zero em dashes and en dashes (was one per tweet).
- `db/apply_schema.py` uses the shared database helper.

## [0.1.0] - 2026-10-08

### Added
- Neon Postgres schema with pgvector.
- Writing skills adapted from x-skills: post writer, thread builder, humanizer, hook extractor, content planner.
- Apify scrape of the owner's X history and following list, with cost logging and raw file reloads.
- Voice corpus with local embeddings, and voice statistics.
