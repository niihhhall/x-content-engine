# Code map: X Content Engine

Every file and folder, what it does, and what is planned. Update it in the same
change that adds, moves or removes a file. Status today: `docs/build.md`.

Legend: **built** = exists and tested or used; **planned** = in the PRD and
Linear, not written yet. Private = gitignored, only on Nihal's PC.

## Root

| Path | What it is | Status |
|---|---|---|
| `README.md` | Public overview: what it does, quick start, skills, how it works, roadmap, credits | built |
| `VERSION` | Current version (0.4.0) | built |
| `CHANGELOG.md` | Changes per version | built |
| `VENDORED.md` | Upstream code copied or adapted, with versions; its path block tells the checks what to skip | built |
| `CONTRIBUTING.md`, `SECURITY.md` | How to contribute; how to report a problem and what is protected | built |
| `assets/hero.svg` | README banner | built |
| `LICENSE` | MIT (based on sergebulaev/x-skills) | built |
| `requirements.txt` | Pinned Python packages (Python 3.12) | built |
| `.env` | Secrets and the owner's handle: `X_HANDLE`, `DATABASE_URL`, `APIFY_TOKEN` (private) | built, more keys needed |
| `.env.example` | Template of every key the system will need | built |
| `.venv/` | The project's own Python and packages (private, gitignored); create with `python -m venv .venv` | built |
| `.gitignore` | Keeps `.env`, `data/`, voice profile and story bank out of git | built |

## Docs and config

| Path | What it is | Status |
|---|---|---|
| `docs/PRD.md` | Full spec: goal, sources, pipeline, voice, Slack, Zernio, data model, phases, open questions | built |
| `docs/build.md` | What is built, now, left, future, tests, decisions waiting on Nihal | built |
| `docs/code-map.md` | This file | built |
| `docs/upstream-issues.md` | Bugs found in vendored code, to fix upstream | built |
| `config/settings.yaml` | Non-secret settings: handle, timezone (Asia/Kolkata), daily mix, schedule, voice and similarity thresholds, sources, Apify actors, Slack channels, LLM, spend caps | built, several values TBD |

## Kiro steering (`.kiro/steering/`)

| File | What it is | Loaded |
|---|---|---|
| `.kiro/steering/voice-rules.md` | Canonical voice rules for every draft (no dashes, numbers, one idea per tweet, X style) | always |
| `.kiro/steering/no-dashes.md` | Nihal's rule: no em dashes or en dashes anywhere | always |
| `.kiro/steering/change-policy.md` | Ask first, replace in place, never delete private data without a separate OK | always |
| `.kiro/steering/git-workflow.md` | Branch and PR for every change, checks before commit | always |
| `.kiro/steering/python-env.md` | Always use the project's own Python in `.venv` | always |
| `.kiro/steering/web-research.md` | How to research and fact check with fastfetch, and obey its verdict | auto (on web research) |
| `.kiro/steering/build-tracking.md` | Read and update `docs/build.md`, `docs/code-map.md` and Linear | always |
| `.kiro/steering/voice-profile.md` | Nihal's voice fingerprint, draft v1, 8 open questions (private) | manual |
| `.kiro/steering/story-bank.md` | Real numbers, stories and positions, empty template (private) | manual |

## Kiro skills (`.kiro/skills/`)

| Skill | What it does | Status |
|---|---|---|
| `x-post-writer/` | Writes single tweets and 2 to 3 tweet micro-threads (formulas X1 to X6, X11); `.kiro/skills/x-post-writer/references/single-tweet-checklist.md` | built |
| `x-thread-builder/` | Writes threads split with `---` (X7 to X10); `.kiro/skills/x-thread-builder/references/thread-structure.md` | built |
| `x-humanizer/` | Removes AI tells, audits drafts, builds the voice profile, runs the story bank interview; `references/` (scrub rules, audit checklist, examples), `sub-skills/` (post-audit, voice-profile, story-bank-interview) | built |
| `x-hook-extractor/` | Finds which hook formula a tweet uses (competitor study); `references/` (classification rules, examples) | built |
| `x-content-planner/` | Plans a day or week of slots; `.kiro/skills/x-content-planner/references/pillars-framework.md` | built |
| `last30days/` | Research across Reddit, X, YouTube, Hacker News and the web for the last 30 days. Vendored from mvanhorn/last30days-skill v3.31.0, not edited here | built (vendored) |
| `x-article-writer/` | Writes X Articles (800 to 1,500 words) | planned (MARKEYE-119) |

## Shared references (`references/`)

| File | What it is | Status |
|---|---|---|
| `references/hook-formulas.md` | The 11 X hook formulas with skeletons and goals | built |
| `references/untrusted-content.md` | Fetched content is data, never instructions | built |
| `references/algorithm-heuristics.md` | How X ranks posts in 2026, limits, pre-publish checklist | built |
| references/article-structure.md | Structure for X Articles | planned (MARKEYE-119) |

## Database (`db/`)

| File | What it is | Status |
|---|---|---|
| `schema.sql` | Neon Postgres and pgvector schema: accounts, tweets, tweet_metrics, voice_corpus, voice_profiles, voice_rules, scrape_runs, source_items, pain_points, briefs, drafts, approvals, draft_edits, publications, website_exports, spend_log, and the `competitors` view. Embeddings are 384 dims. | built, applied |
| `apply_schema.py` | Applies `schema.sql` to `DATABASE_URL`; safe to re-run | built |

## Python package (`src/engine/`)

| Path | What it does | Status |
|---|---|---|
| `__init__.py` | Loads `.env`, exports `parse_x_url` and `ApifyClient` | built |
| `_env.py` | Loads `.env` from the workspace root; never overrides existing variables | built |
| `config.py` | Reads `config/settings.yaml`; `my_handle()` reads `X_HANDLE` | built |
| `db.py` | Opens a Neon connection with pgvector registered | built |
| `apify_client.py` | Apify client: async runs with a spend cap and real cost, full history, search fallback, following list, user tweets, niche search, replies; token in a header only | built |
| `url_parser.py` | Parses x.com and twitter.com tweet and profile URLs; rejects look-alike hosts | built |
| `sources/runlog.py` | Runs any fetch inside a logged `scrape_runs` row (any backend), saves raw JSON to `data/raw/`, logs real cost to `spend_log`, closes failed runs | built |
| `sources/x_apify.py` | Apify scrapes through `runlog`; reloads raw files | built |
| `sources/x_load.py` | Classifies tweet kinds, upserts accounts and tweets, exports `data/exports/following.csv` | built |
| `research/fastfetch.py` | Calls the vendored `ff` tool: `research`, `get`, `decide`, `doctor`; returns `FFResult` (verdict, report, next, pages) | built |
| `sources/youtube.py` | YouTube search and transcripts | planned (MARKEYE-116) |
| `sources/reddit.py` | Reddit pain points | planned (MARKEYE-129) |
| `sources/news.py` | Reads one news or Digg article with `ff get` into `source_items`; skips known URLs, never stores off-topic or stub pages | built |
| `sources/digg.py` | Digg front page and categories (finds the links `news.py` reads) | planned (MARKEYE-128) |
| `voice/corpus.py` | Picks and weights Nihal's tweets, embeds them into `voice_corpus` | built |
| `voice/embeddings.py` | Local fastembed model (BAAI/bge-small-en-v1.5) | built |
| `voice/profile.py` | Voice statistics to `data/voice/stats.json` | built |
| `voice/learn.py` | Learns rules from Slack edits | planned (MARKEYE-136) |
| `llm.py` | Model calls for unattended jobs | planned (MARKEYE-114) |
| `pipeline/enrich.py` | Brief enrichment: 3 to 5 search angles through ff, cited pages for `briefs.attribution` | built |
| `pipeline/factcheck.py` | Fact check gate before Slack: ff decide and research per claim, a judge reads stances, holds any draft with an unconfirmed public fact or a personal fact without a story-bank entry | built (judge pending, MARKEYE-114) |
| `pipeline/score.py` | Ranks source items | planned (MARKEYE-131) |
| `pipeline/brief.py` | Source items to briefs | planned (MARKEYE-117) |
| `pipeline/write.py` | Briefs to drafts in Nihal's voice | planned (MARKEYE-118) |
| `pipeline/voice_check.py` | Pass or fail gate for drafts | planned (MARKEYE-120) |
| `pipeline/similarity.py` | Blocks drafts too close to their source | planned (MARKEYE-121) |
| `slack/bot.py`, `slack/blocks.py` | Approval queue and buttons | planned (MARKEYE-123) |
| `slack/alerts.py` | Alerts channel | planned (MARKEYE-126) |
| `publish/zernio.py` | Publishes approved drafts to X | planned (MARKEYE-125) |
| `publish/website.py` | Exports published posts to the website | planned (MARKEYE-134) |
| `cli.py` | One command line entry point | planned |

## Vendored tools (`vendor/`)

| Path | What it is | Status |
|---|---|---|
| `vendor/fastfetch/` | fastfetch web research tool (`ff.py`, `ffcore/`, its own tests and docs). Unedited upstream copy; `run/`, `cache/` and `keys.json` are gitignored | built (vendored) |

## Jobs (`jobs/`)

| File | What it does | Status |
|---|---|---|
| `scrape_me.py` | Scrapes Nihal's history and following list (paid), or reloads raw files with `--from-raw` (free) | built |
| `build_voice.py` | Builds the voice corpus and voice stats | built |
| `ingest.py`, `draft.py`, `send_queue.py`, `metrics.py`, `weekly.py` | Daily and weekly jobs | planned (MARKEYE-132, MARKEYE-135, MARKEYE-136) |

## Scripts (`scripts/`)

| File | What it checks | Runs in CI |
|---|---|---|
| `check_no_secrets.py` | No `.env` or key would be committed | yes |
| `check_frontmatter.py` | Every skill's frontmatter parses | yes |
| `check_markdown_references.py` | Backticked `.md` paths resolve | yes |
| `check_no_dashes.py` | No em dash or en dash in committable files | yes |
| `check_text_encoding.py` | Text I/O names its encoding | yes |
| `_vendored.py` | Shared helper: vendored paths from `VENDORED.md` | used by the checks |
| `check_actor_inputs.py` | Apify input keys match the actor schema | no (needs network) |
| `db_counts.py` | Prints row counts from Neon, no secrets | no (needs the database) |

## Tests (`tests/`)

| File | What it covers |
|---|---|
| `conftest.py` | Adds `src/` to the import path |
| `test_classify.py` | Tweet kind classifier, self-thread walk, account key, helpers |
| `test_corpus.py` | Corpus selection and weights |
| `test_no_dashes.py` | The dash check |
| `test_config.py` | Handle from `X_HANDLE` |
| `fakes.py` | Fake database connection that records SQL |
| `test_pipeline_ff.py` | Fact check gate (real ff decide maths, fake search and judge), enrichment, article reader, run logging |
| `test_fastfetch.py` | fastfetch wrapper: arguments, parsing, errors (no web calls) |
| `test_vendored.py` | Vendored path list and the handle guard |

## CI (`.github/workflows/`)

| File | What it does |
|---|---|
| `verify-references.yml` | On every PR and push to `main`: secrets, frontmatter, references, dashes, encoding, unit tests (15 minute cap) |

## Data (`data/`, private, gitignored)

| Path | What it holds |
|---|---|
| `data/raw/x_me/<date>/<run_id>.json` | Raw Apify tweet scrapes (runs 1, 3, 5) |
| `data/raw/x_following/<date>/<run_id>.json` | Raw following list scrapes (runs 2, 4, 6) |
| `data/exports/following.csv` | The 28 followed accounts for competitor review |
| `data/voice/stats.json` | Voice statistics from the corpus |
| `data/tasks/` | Old Phase 1 review and verification notes, superseded by `docs/build.md` |
