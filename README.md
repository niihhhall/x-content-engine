<p align="center">
  <img src="assets/hero.svg" alt="X Content Engine: research, write in your voice, approve, publish to X" width="900" />
</p>

<h1 align="center">X Content Engine</h1>

<p align="center">
  <b>Research what people are saying. Write it in your voice. Approve every word before it ships to X.</b>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/version-0.4.0-111827" alt="Version 0.4.0">
  <img src="https://img.shields.io/badge/status-in%20development-F59E0B" alt="Status: in development">
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white" alt="Python 3.12">
  <img src="https://img.shields.io/badge/Postgres-pgvector-336791?logo=postgresql&logoColor=white" alt="Postgres with pgvector">
  <img src="https://img.shields.io/badge/Kiro-Skills-8A63D2" alt="Kiro skills">
  <img src="https://img.shields.io/badge/tests-70%20passing-22C55E" alt="70 tests passing">
  <img src="https://img.shields.io/badge/License-MIT-22C55E.svg" alt="MIT License">
</p>

---

## Table of contents

- [About the project](#about-the-project)
- [Features](#features)
- [How it works](#how-it-works)
- [Built with](#built-with)
- [Getting started](#getting-started)
- [Usage](#usage)
- [Running the tests](#running-the-tests)
- [Project status and roadmap](#project-status-and-roadmap)
- [Project layout](#project-layout)
- [Contributing](#contributing)
- [Security](#security)
- [Credits](#credits)
- [License](#license)

---

## About the project

**X Content Engine turns the conversation on the internet into X posts, threads and X Articles that sound like you wrote them.** It reads YouTube, Reddit, Digg, news sites and the accounts you follow, finds what is worth saying, drafts it in your own voice, removes the signs of AI writing, and puts every draft in front of you for approval. Nothing is posted without a yes from you.

The target is 5 posts (3 single tweets and 2 threads) and 1 X Article a day, in English.

### The problem

Posting well on X every day takes hours: finding something worth saying, checking the facts, and writing it so it does not read like generic AI text. AI writing tools solve the speed but break the voice. Readers spot the same openers, the same rhythm and the same words, and they scroll past.

### What this project does about it

- **It learns your voice from your own posts,** not from a prompt. It scrapes your X history once, stores every post with a local embedding, and builds a voice profile: sentence length, openers, closers, words you use and words you never use. Every draft pulls your 3 to 5 most similar past posts as live examples.
- **It never invents facts.** Personal numbers and stories come only from your story bank. Public facts are checked on the web, with sources, before a draft reaches you.
- **It keeps you in control.** Every draft waits for your approval, and the publisher refuses any text you did not approve.

### Why these tools

- **Postgres with pgvector (Neon):** one database holds tweets, voice examples and their embeddings, so "find my 5 most similar posts" is a single query.
- **Local embeddings (fastembed):** your voice data is embedded on your own machine, with no API key and no cost.
- **Apify:** reads your full X history and your following list once, with a spend cap on every run and the real cost logged.
- **Kiro skills:** the writing rules live as plain Markdown skills an agent can follow interactively, and the same rules drive the automated jobs.
- **Slack and Zernio:** Slack gives you approve, edit and reject buttons on your phone; Zernio publishes tweets, threads and X Articles on a schedule.

### Challenges we solved

- **Sounding human is not a style setting.** The humanizer scores AI markers by density per tweet instead of banning single words, and bans em dashes and en dashes outright.
- **Classifying a real X history.** Telling a true self-thread from a reply chain under your own post needed a walk back through every hop of the conversation.
- **Honest research.** Web research says `DONE` or `SHORT` instead of guessing, and the fact check holds a draft when a fact cannot be confirmed.
- **Keeping personal data out of git.** Your handle, keys, voice profile and story bank stay local, and a check fails the build if any of them would be committed.

### What comes next

The Slack approval queue, Zernio publishing, more sources and the daily schedule. See [Project status and roadmap](#project-status-and-roadmap).

## Features

| Feature | What it does | Status |
|---|---|---|
| **Research** | The last 30 days of posts from Reddit, X, YouTube, Hacker News and the web on any topic, scored by real engagement. | Built |
| **Web research and fact checks** | Searches 3 to 5 angles of a question, reads the useful pages and says `DONE` or `SHORT`. Holds a draft with an unconfirmed public fact. | Built (the page judge needs an AI key) |
| **Article reader** | Reads news and Digg articles, keeps only pages that are on topic, and never fetches the same URL twice. | Built |
| **Voice learning** | Scrapes your X history once and builds a weighted voice corpus with local embeddings, plus voice statistics. | Built |
| **Writing for X** | Single tweets, threads and X Articles on 11 hook formulas tuned for how X ranks posts. | Skills built; automated writer planned |
| **AI-tell removal** | A four-pass humanizer: scrub, rhythm, add human detail, then check it did not over-correct. | Built |
| **Approval in Slack** | Approve, Edit, Regenerate and Reject buttons; nothing publishes without an approval that matches the text. | Planned |
| **Publishing** | Scheduled tweets, threads and X Articles through Zernio. | Planned |

### The skills

Once set up, ask your agent in plain words. The right skill picks up the request.

| Skill | What it does | Ask it |
|---|---|---|
| **last30days** | Researches a topic across Reddit, X, YouTube, Hacker News, Polymarket and the web for the last 30 days. | "What are people saying about AI agents this month?" |
| **fastfetch** (`ff`) | Fast, honest web research for fact checks and article text. | "Fact check this draft" |
| **x-post-writer** | A single tweet or a 2 to 3 tweet micro-thread, under 280 characters. | "Write a tweet about this, in my voice" |
| **x-thread-builder** | A thread: tweet 1 opens the loop, one beat per tweet, a closer that earns the repost. | "Turn this YouTube video into a thread" |
| **x-humanizer** | Removes AI tells, audits a draft, learns your voice and interviews you for your story bank. | "Rewrite this so it doesn't sound like AI" |
| **x-hook-extractor** | Finds the hook formula in any tweet and gives you a blank template. | "Why did this tweet work?" |
| **x-content-planner** | Fills a day or a week with the right mix of formats, formulas and goals. | "Plan tomorrow: three tweets, two threads, one article" |

## How it works

```mermaid
flowchart LR
  A[YouTube, Reddit, Digg, news, competitors] --> B[Research: last30days and fastfetch]
  B --> C[Brief: points, numbers, quotes, angle]
  C --> D[Draft in your voice]
  V[(Voice corpus<br/>pgvector)] --> D
  D --> E{Voice check, fact check<br/>and similarity guard}
  E -- fail --> D
  E -- pass --> F[Slack approval]
  F -- approve --> G[Publish to X via Zernio]
  F -- edit --> H[(Learn from edits)]
  H --> V
```

1. **Find:** source modules collect candidates and skip anything already used.
2. **Brief:** the best candidates become structured briefs, with the source attributed.
3. **Write:** the draft pulls your 3 to 5 most similar past posts as live examples.
4. **Check:** a draft must pass the voice check and the fact check, and must not copy its source.
5. **Approve:** you decide in Slack. Unapproved drafts expire.
6. **Learn:** every edit you make is saved, and repeated edits become new voice rules.

### Writing rules

- No em dashes or en dashes, ever.
- One idea per tweet. The first line carries the whole load.
- Real numbers only, with what they measure.
- Zero or one hashtag. Zero or one emoji.
- No "In today's fast-paced world", no "game-changer", no "Let me be honest".

The full rules are in `.kiro/steering/voice-rules.md`.

## Built with

| Part | Tool |
|---|---|
| Language | Python 3.12 |
| Database | Neon Postgres with pgvector |
| Embeddings | fastembed (BAAI/bge-small-en-v1.5, 384 dimensions, runs locally) |
| X history scrape | Apify (`xquik` tweet and follower actors) |
| Research | last30days, fastfetch |
| Agent skills | Kiro |
| Approval and publishing (planned) | Slack (Bolt, Socket Mode), Zernio |

## Getting started

### Prerequisites

- Python 3.12
- A [Neon](https://neon.tech) Postgres database (the free tier works)
- An [Apify](https://apify.com) token for the one-time history scrape
- [Kiro](https://kiro.dev), to use the skills

### Installation

1. Clone the repository and enter it.

   ```bash
   git clone https://github.com/<you>/x-content-engine.git
   cd x-content-engine
   ```

2. Create the project's own Python, so its packages never clash with other projects.

   ```bash
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1    # Windows (PowerShell)
   source .venv/bin/activate       # macOS / Linux
   ```

3. Install the packages.

   ```bash
   python -m pip install -r requirements.txt
   ```

4. Copy the settings template and fill in `X_HANDLE`, `DATABASE_URL` and `APIFY_TOKEN`.

   ```bash
   cp .env.example .env
   ```

   Your X handle lives only in `.env`. It is never written to a committed file, and the secrets check fails if it is.

5. Create the database tables (safe to re-run).

   ```bash
   python db/apply_schema.py
   ```

## Usage

1. **Scrape your X history once** (one paid run, capped under $0.50):

   ```bash
   python jobs/scrape_me.py
   python jobs/scrape_me.py --from-raw    # reload saved files later, at no cost
   ```

2. **Build your voice corpus and statistics** (local, no API key):

   ```bash
   python jobs/build_voice.py
   ```

3. **Open the folder in Kiro** and say "build my voice profile", then "interview me" to fill your story bank. The skills in `.kiro/skills/` load automatically.

4. **Research or fact check from the terminal:**

   ```bash
   python vendor/fastfetch/ff.py research "angle 1" "angle 2" "angle 3" -p 10
   python vendor/fastfetch/ff.py get https://example.com/article -q "topic" -p 1
   ```

Optional web research keys (`FF_*`) and the keys for later phases are listed in `.env.example`.

## Running the tests

```bash
python scripts/check_no_secrets.py           # no keys, no .env, no personal handle
python scripts/check_frontmatter.py          # every skill loads
python scripts/check_markdown_references.py  # every linked doc exists
python scripts/check_no_dashes.py            # no em dashes or en dashes
python scripts/check_text_encoding.py        # Windows-safe text reads and writes
PYTHONPATH=src python -m pytest -q tests     # 70 unit tests, no paid calls
python scripts/check_actor_inputs.py         # needs network; exit 2 = Apify unreachable
python vendor/fastfetch/ff.py test           # fastfetch's own offline tests
```

On Windows PowerShell, set the path with `$env:PYTHONPATH="src"` first. Every check except the last two runs on each pull request.

## Project status and roadmap

| Milestone | Status |
|---|---|
| M0 Setup: schema, layout, checks | Done |
| M1 Voice: history scrape, corpus, voice profile | Code done; profile and story bank waiting on the owner |
| M2 First source: YouTube to tweet, thread and article | In progress: research, fact check and article reader done |
| M3 Slack approval and Zernio publishing | Planned |
| M4 More sources: Digg, news, Reddit pain points, competitors | Planned |
| M5 Daily automation: 5 posts and 1 article a day | Planned |
| M6 Website export and analytics | Planned |
| M7 Production readiness | Started |

Live status: [docs/build.md](docs/build.md). Full spec: [docs/PRD.md](docs/PRD.md). Every file explained: [docs/code-map.md](docs/code-map.md). Changes per version: [CHANGELOG.md](CHANGELOG.md).

## Project layout

```
.kiro/skills/       writing and research skills (last30days is vendored)
.kiro/steering/     always-on rules: voice, no dashes, git workflow, build tracking, Python env
references/         hook formulas, X ranking heuristics, untrusted content rule
src/engine/         Python package: sources, research, pipeline, voice
jobs/               scrape_me.py, build_voice.py (daily jobs planned)
vendor/fastfetch/   vendored web research tool
db/schema.sql       Neon Postgres and pgvector schema
scripts/            repo checks, run in CI
docs/               PRD, build status, code map, upstream issues
```

## Contributing

Pull requests are welcome.

1. Branch from `main`; every change goes through a pull request.
2. Keep each pull request small and focused.
3. Run the checks in [Running the tests](#running-the-tests); CI runs the same ones.
4. Update `docs/build.md`, `docs/code-map.md` and `CHANGELOG.md` when you add or finish something.

House rules: no em dashes or en dashes, no secrets or personal data, never invent numbers or stories, name the encoding on every text read and write, and no paid calls in tests. Full guide: [CONTRIBUTING.md](CONTRIBUTING.md).

## Security

Secrets stay in `.env`, personal voice data stays local, and fetched content is treated as data, never as instructions. To report a problem privately, see [SECURITY.md](SECURITY.md).

## Credits

Built on these projects:

- [**x-skills**](https://github.com/sergebulaev/x-skills) by Sergey Bulaev (MIT): the writing engine, hook formulas and humanizer, adapted here.
- [**last30days**](https://github.com/mvanhorn/last30days-skill) by Matt Van Horn (MIT): the research skill, vendored unchanged.
- [**fastfetch**](https://github.com/unik47/fastfetch): web research and fact checks, vendored unchanged.

Versions and what was copied or changed: [VENDORED.md](VENDORED.md).

## License

[MIT](LICENSE). Vendored code keeps its own license file.
