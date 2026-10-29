# Build status: X Content Engine

The one file that says what we are building, where we are, what is tested and
what comes next. Read it at the start of every session. Update it after every
finished piece of work (rules in `.kiro/steering/build-tracking.md`).

- Last updated: 2026-10-29
- Current milestone: **M1 Voice** (code done, waiting on Nihal's approval). Version 0.3.0 is on `main`; 0.4.0 is in PR 6.
- Next milestone to build: **M2 First source (YouTube to drafts)**
- Linear project: [X Content Engine](https://linear.app/markeye/project/x-content-engine-c8d25f5205f4) (team Markeye, issues MARKEYE-103 to MARKEYE-141)
- Repo: https://github.com/niihhhall/x-content-engine (private). Default branch `main`, work branch `x-content-updater`.
- Spec: `docs/PRD.md`. File guide: `docs/code-map.md`.

## 1. What we are building

A system that finds content on YouTube, Reddit, Digg and news sites, and on
competitor X accounts, and turns it into **X posts, X threads and X Articles
in Nihal's own voice**. Only X: LinkedIn and other platforms are
out of scope.

- Daily target: 5 posts (3 single tweets, 2 threads) and 1 article, English only.
- Every draft is approved by Nihal in Slack. Zernio then publishes it to X.
- Published pieces are also exported to Nihal's website.
- Main problem to solve: tone. Drafts must read like Nihal wrote them.

Pipeline: FIND, FETCH, BRIEF, PICK FORMAT, WRITE, VOICE CHECK, SLACK APPROVAL,
SCHEDULE (Zernio), WEBSITE EXPORT, LOG AND METRICS.

## 2. Milestones

| Milestone | State | Done when |
|---|---|---|
| M0 Setup | Done | Schema applied, config loads, unused files removed |
| M1 Voice | Code done, approval open | All tweets stored (done), voice profile approved by Nihal (open) |
| M2 First source | Not started | Nihal rates 3 YouTube-based drafts as "sounds like me" |
| M3 Slack and Zernio | Not started | One approved post published through Zernio; unapproved drafts refused |
| M4 More sources | Not started | Digg/news, Reddit and competitors produce briefs; similarity guard passes |
| M5 Daily automation | Not started | 7 days in a row with a full queue by 07:30 IST |
| M6 Website and analytics | Not started | Weekly report in Slack, edit rate tracked |
| M7 Production readiness | Started (CI tests) | Runs unattended for a week with no manual fixes |

## 3. Done

| Item | Linear | Proof |
|---|---|---|
| Neon schema (16 tables plus the `competitors` view) with pgvector | MARKEYE-103 | All tables present in Neon, checked 2026-10-29 |
| x-skills writing engine ported, unused files removed | MARKEYE-104 | 5 skills parse (`check_frontmatter.py`) |
| Repo checks and CI | MARKEYE-105 | PR 1 green, merged |
| Full X history and following list scraped (Apify) | MARKEYE-106 | 317 of 320 tweets, 28 accounts, $0.1458 total |
| Voice corpus with local embeddings and voice stats | MARKEYE-107 | 232 corpus rows, all embedded; `data/voice/stats.json` |
| Phase 1 review fixes (classifier, timeout, stuck runs, renames) | MARKEYE-108 | 16 tests pass |
| No-dash rule, build tracking files, tests in CI | MARKEYE-112, MARKEYE-113, MARKEYE-137 | PR 2 merged 2026-10-29, CI green |
| v0.2.0: last30days skill, x-skills updates, README, VERSION, handle out of git | MARKEYE-142 | PR 3 merged 2026-10-29, CI green, CodeRabbit resolved |
| fastfetch (`ff`) vendored with an engine wrapper and agent rule | MARKEYE-145 | PR 4 merged 2026-10-29: 13 wrapper tests, ff's 201 offline tests, live call DONE 4/4 in 2.9 s |
| Project Python in `.venv` (no package clashes with other projects) | none | `pip check` clean; 45 tests, ff self-tests, live ff call and Neon counts pass inside `.venv` |
| Fact check gate, brief enrichment and article reader on fastfetch | MARKEYE-146 | PR 6 (CI, CodeRabbit, Alex 5/5 and Macroscope all pass): 25 tests; live run on the real web and Neon, rolled back: article stored, 4 citations, gate held with no judge and passed with a demo judge (likely, 9 sources) |
| Voice profile draft | MARKEYE-109 | `.kiro/steering/voice-profile.md` and `voice_profiles` v1 in Neon (not active) |

## 4. Now (in progress)

| Item | Linear | State |
|---|---|---|
| Voice profile approval (8 questions) | MARKEYE-109 | Waiting on Nihal |

## 5. Left, in build order

**M1 Voice (Nihal)**
- MARKEYE-109 Answer the 8 voice profile questions, then set the profile active.
- MARKEYE-110 Story bank interview (`x-humanizer --mode interview`).
- MARKEYE-111 Confirm content pillars, write them to `config/settings.yaml`.

**M2 First source (YouTube to drafts)**
- MARKEYE-115 Decide sources, LLM model and spend caps (Nihal).
- MARKEYE-114 LLM client `src/engine/llm.py`.
- MARKEYE-116 YouTube source `src/engine/sources/youtube.py`.
- MARKEYE-117 Brief builder `src/engine/pipeline/brief.py`.
- MARKEYE-119 `x-article-writer` skill and references/article-structure.md (planned).
- MARKEYE-118 Draft writer `src/engine/pipeline/write.py`.
- MARKEYE-120 Voice check gate `src/engine/pipeline/voice_check.py`.
- MARKEYE-121 Similarity guard `src/engine/pipeline/similarity.py`.
- MARKEYE-122 Acceptance: Nihal rates 3 drafts.

**M3 Slack and Zernio**
- MARKEYE-123 Slack approval bot (Bolt, Socket Mode).
- MARKEYE-124 Edit capture into `draft_edits`.
- MARKEYE-125 Zernio publisher with content-hash approval and idempotency.
- MARKEYE-126 Slack alerts channel.
- MARKEYE-127 Acceptance: one approved post live; unapproved refused.

**M4 More sources**
- MARKEYE-128 Digg and news (Scrapling, Firecrawl and Jina fallback).
- MARKEYE-129 Reddit pain points and clustering.
- MARKEYE-130 Competitor review and competitor tweet scrape.

**M5 Daily automation**
- MARKEYE-131 Source scoring.
- MARKEYE-132 Daily jobs and scheduler.
- MARKEYE-133 Acceptance: 7 full days in a row.

**M6 Website and analytics**
- MARKEYE-134 Website export (target to decide, likely `new-portfolio`).
- MARKEYE-135 Metrics at 1 hour, 24 hours and 7 days.
- MARKEYE-136 Weekly report and learning from edits.

**M7 Production readiness**
- MARKEYE-138 Monthly spend caps enforced in code.
- MARKEYE-139 Hosting for the bot and jobs (Nihal).
- MARKEYE-140 Missing `.env` keys (Nihal).
- MARKEYE-141 Small cleanups.

## 6. Tests

**Done and passing (run 2026-10-29)**

| Check | What it proves | Where it runs |
|---|---|---|
| `tests/test_classify.py` (11 tests) | Tweet kinds: post, thread, reply, quote, retweet, article; self-thread walk; account key; helpers | local and CI |
| `tests/test_corpus.py` (5 tests) | Corpus selection, engagement weights, mention and media link stripping | local and CI |
| `tests/test_no_dashes.py` (6 tests) | The dash check finds both characters in any text file type, passes plain hyphens, skips binary files, fails on non-UTF-8 text, scans end to end through `main()`, and catches a dash that is only in the staged version | local and CI |
| `scripts/check_no_secrets.py` | No `.env`, key pattern or owner's X handle would be committed, in the working copy or the staged copy; private voice files not tracked | local and CI |
| `scripts/check_frontmatter.py` | All 6 skills parse | local and CI |
| `scripts/check_markdown_references.py` | Every backticked `.md` path resolves | local and CI |
| `scripts/check_no_dashes.py` | No em dash or en dash in any committable text file or staged version (every suffix; binary skipped with a log line; unreadable text fails). Proved once against real git with a staged probe file. | local and CI |
| `scripts/check_text_encoding.py` | Every Python text read and write names its encoding (Windows safe); vendored code skipped | local and CI |
| `tests/test_config.py` (3 tests), `tests/test_vendored.py` (7 tests) | Handle comes from `X_HANDLE`, not a committed file; vendored path list; handle guard (quoted .env values, staged-only copies); bare `path.open()` caught | local and CI |
| `tests/test_fastfetch.py` (13 tests) | fastfetch wrapper builds the right arguments, parses DONE and SHORT, rejects bad URLs and output, handles timeouts, raises on ff error objects, reads `get` results, leaves the budget to ff | local and CI |
| `tests/test_pipeline_ff.py` (25 tests) | Fact check gate with fastfetch's real decide maths: no judge holds without searching, agreeing sources pass, disagreement holds, personal facts need a story-bank entry; enrichment; article reader; run logging | local and CI |
| `python vendor/fastfetch/ff.py test` | fastfetch's own 201 offline tests | local |
| `scripts/check_actor_inputs.py` | Every Apify input key exists in the actor schema | local only (needs network) |
| Live idempotency run | Re-running `jobs/scrape_me.py` and `jobs/build_voice.py` changes no row counts | done once in Phase 1 |
| Live keys check | `DATABASE_URL` connects; `APIFY_TOKEN` returns 200 (FREE plan) | done 2026-10-29 |

**Left (no tests yet)**
- `voice/corpus.py` `build()` upsert and stale-row delete (only covered by the live run).
- `apify_client.run_actor` polling, abort and failure paths (needs a fake HTTP server).
- `x_load.load_following` filtering.
- Every M2 to M7 module: each one ships with its own tests (fixtures, fake clients, no paid calls).
- Acceptance tests MARKEYE-122, MARKEYE-127, MARKEYE-133 (manual, with Nihal).

## 7. Decisions waiting on Nihal

| Decision | Blocks | Linear |
|---|---|---|
| 8 voice profile questions | M1 done, all drafting | MARKEYE-109 |
| Story bank interview | Drafts with real numbers | MARKEYE-110 |
| Content pillars | Planning and scoring | MARKEYE-111 |
| YouTube queries and channels, subreddits, Digg categories, news sites | M2, M4 | MARKEYE-115 |
| LLM model and monthly spend caps | M2, M7 | MARKEYE-115 |
| Keys: Anthropic, Slack (4), Zernio (3), spare X account cookies | M2, M3, M4 | MARKEYE-140 |
| Hosting: PC or small server | M5 | MARKEYE-139 |
| Website export target | M6 | MARKEYE-134 |
| Competitor list: mark the 28 candidates | M4 | MARKEYE-130 |
| Delete the old notes in `data/tasks/` (superseded by this file) | none | MARKEYE-141 |

## 8. What we should add (not in the PRD yet)

- Use `last30days` as a research source for briefs (MARKEYE-143).
- The fact check judge: an LLM call that reads each page and says which answer it gives. Until it exists every draft with a public fact is held (MARKEYE-114).
- Before the repo goes public: remove the handle and owner name from old commits, or publish from a fresh history (MARKEYE-144).
- A dry-run mode for every job (writes nothing, posts nothing) for safe tests.
- A health command that checks every key and backend in one run.
- Error tracking (for example Sentry) once the jobs run unattended.
- A backup of the Neon database before every schema change.

## 9. Live system facts (2026-10-29)

- Neon: 1 `me` account, 28 following accounts, 317 tweets (post 87, quote 11, reply 201, retweet 18), 232 corpus rows, 1 voice profile (not active), 6 scrape runs.
- Newest scraped tweet: 2026-10-07. Followers at scrape time: 47.
- Apify spend so far: $0.1458. Apify plan: FREE.
- Version: 0.4.0 (`VERSION`, `CHANGELOG.md`).
- `.env` holds `X_HANDLE`, `DATABASE_URL` and `APIFY_TOKEN`.

## 10. Code we can reuse from Nihal's other repos

| Need | Repo and file | Note |
|---|---|---|
| Zernio client | `niihhhall/subreach` `reddit_outreach/zernio.py` (+ tests) | Tested, with retries. Adapt from Reddit to X. |
| Agent Reach wrapper | `niihhhall/signal-engine` `src/agent_reach.py` | Skips a platform when its login fails |
| LLM client | `niihhhall/signal-engine` `src/llm.py` | Anthropic or OpenAI |
| Reddit pain points | `niihhhall/signal-engine` `src/pain_finder.py`, prompts/pain_points.md (in that repo) | Remove KineticOS words |
| Website | `niihhhall/new-portfolio` `lib/content/writing.ts` | Likely export target |

## 11. How to resume in a new session

1. Read this file, then `docs/code-map.md`, then the Linear project.
2. Run `git fetch` and `git status`; compare with section 4.
3. Pick the first open item in section 5 that is not waiting on Nihal.
4. After the work: update this file, `docs/code-map.md` and the Linear issue.
