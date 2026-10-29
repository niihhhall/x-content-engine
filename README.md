<p align="center">
  <img src="assets/hero.svg" alt="X Content Engine: research, write in your voice, approve, publish to X" width="900" />
</p>

<h1 align="center">X Content Engine</h1>

<p align="center">
  <b>Research what people are saying. Write it in your voice. Approve every word before it ships to X.</b>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/version-0.3.0-111827" alt="Version 0.3.0">
  <img src="https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white" alt="Python 3.12">
  <img src="https://img.shields.io/badge/Kiro-Skills-8A63D2" alt="Kiro skills">
  <img src="https://img.shields.io/badge/Postgres-pgvector-336791?logo=postgresql&logoColor=white" alt="Postgres with pgvector">
  <img src="https://img.shields.io/badge/License-MIT-22C55E.svg" alt="MIT License">
  <img src="https://img.shields.io/badge/PRs-welcome-F59E0B.svg" alt="PRs welcome">
</p>

<p align="center">
  <a href="#what-it-does">What it does</a> ·
  <a href="#quick-start">Quick start</a> ·
  <a href="#the-skills">Skills</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="#roadmap">Roadmap</a> ·
  <a href="#credits">Credits</a>
</p>

---

**X Content Engine turns the conversation on the internet into X posts, threads and X Articles that sound like you wrote them.** It reads YouTube, Reddit, Digg, news and the accounts you follow, finds what is worth saying, drafts it in your own voice, strips the AI tells, and puts every draft in front of you for approval. Nothing is posted without a yes from you.

Once it is set up, ask your agent things like:

- "What are people saying about AI agents this month?"
- "Turn this YouTube video into a thread."
- "Write a tweet about this Reddit complaint, in my voice."
- "Rewrite this so it doesn't sound like AI."
- "Plan tomorrow: three tweets, two threads, one article."

The right skill picks up the request. You review, edit or reject.

## What it does

| | |
|---|---|
| **Research** | Pulls the last 30 days of posts from Reddit, X, YouTube, Hacker News and the web on any topic, scored by real engagement. |
| **Learns your voice** | Scrapes your own X history once, embeds it locally, and builds a voice profile: rhythm, openers, closers, words you use and words you never use. |
| **Writes for X** | Single tweets, threads and long-form X Articles, built on 11 hook formulas tuned for how X ranks posts. |
| **Removes the AI tells** | A four-pass humanizer scores marker density, kills reveal bridges and staccato stacks, and bans em dashes outright. |
| **Never invents facts** | Personal numbers and stories come from your story bank. Public facts are checked on the web with fastfetch and cited. |
| **You approve everything** | Drafts go to a Slack queue with Approve, Edit, Regenerate and Reject. Publishing refuses any text you did not approve. |

## Quick start

**Requirements:** Python 3.12, a [Neon](https://neon.tech) Postgres database (free tier works), and an [Apify](https://apify.com) token for the one-time history scrape.

```bash
git clone https://github.com/<you>/x-content-engine.git
cd x-content-engine
python -m venv .venv          # private Python for this project, so packages never clash with other projects
.\.venv\Scripts\Activate.ps1  # Windows (PowerShell); macOS/Linux: source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env          # then fill in X_HANDLE, DATABASE_URL, APIFY_TOKEN
python db/apply_schema.py     # create the tables (safe to re-run)
python jobs/scrape_me.py      # one paid scrape of your X history, under $0.50
python jobs/build_voice.py    # local embeddings and voice stats, no API key
```

Then open the folder in [Kiro](https://kiro.dev) and say "build my voice profile". The skills live in `.kiro/skills/` and load automatically.

> Your X handle lives only in `.env` as `X_HANDLE`. It is never written to a committed file, and the secrets check fails if it is.

## The skills

| Skill | What it does | Ask it |
|---|---|---|
| **last30days** | Researches a topic across Reddit, X, YouTube, Hacker News, Polymarket and the web for the last 30 days. | "last30days AI coding agents" |
| **fastfetch** (`ff`) | Fast, honest web research: searches 3 to 5 angles, reads the useful pages, says `DONE` or `SHORT`. Used for fact checks and article text. | "Fact check this draft" |
| **x-post-writer** | Writes a single tweet or a 2 to 3 tweet micro-thread with a proven hook, under 280 characters. | "Write a tweet about this" |
| **x-thread-builder** | Builds a thread: tweet 1 opens the loop, one beat per tweet, a closer that earns the repost. | "Turn these notes into a thread" |
| **x-humanizer** | Strips AI tells, audits a draft before posting, learns your voice, and interviews you for your story bank. | "Make this sound less like AI" |
| **x-hook-extractor** | Reverse-engineers the hook in any tweet and hands back a blank template. | "Why did this tweet work?" |
| **x-content-planner** | Fills a day or week with the right mix of formats, formulas and goals. | "Plan my week on X" |

## How it works

```mermaid
flowchart LR
  A[YouTube, Reddit, Digg, news, competitors] --> B[last30days research]
  B --> C[Brief: points, numbers, quotes, angle]
  C --> D[Draft in your voice]
  V[(Voice corpus<br/>pgvector)] --> D
  D --> E{Voice check and<br/>similarity guard}
  E -- fail --> D
  E -- pass --> F[Slack approval]
  F -- approve --> G[Publish to X via Zernio]
  F -- edit --> H[(Learn from edits)]
  H --> V
```

1. **Find:** source modules collect candidates and skip anything already used.
2. **Brief:** the best candidates become structured briefs, with the source attributed.
3. **Write:** the draft pulls your 3 to 5 most similar past posts as live examples.
4. **Check:** a draft must pass the voice check and must not copy its source.
5. **Approve:** you decide in Slack. Unapproved drafts expire.
6. **Learn:** every edit you make is saved, and repeated edits become new voice rules.

## Writing rules

- No em dashes or en dashes, ever.
- One idea per tweet. The first line carries the whole load.
- Real numbers only, with what they measure.
- Zero or one hashtag. Zero or one emoji.
- No "In today's fast-paced world", no "game-changer", no "Let me be honest".

The full rules are in `.kiro/steering/voice-rules.md`.

## Project layout

```
.kiro/skills/       writing and research skills (last30days is vendored, see VENDORED.md)
.kiro/steering/     always-on rules: voice, no dashes, git workflow, build tracking
references/         hook formulas, X ranking heuristics, untrusted content rule
src/engine/         Python package: Apify client, loaders, voice corpus, embeddings
jobs/               scrape_me.py, build_voice.py (daily jobs planned)
db/schema.sql       Neon Postgres and pgvector schema
scripts/            repo checks, all run in CI
docs/               PRD.md (spec), build.md (status), code-map.md (every file)
```

## Checks

```bash
python scripts/check_no_secrets.py         # no keys, no .env, no personal handle
python scripts/check_frontmatter.py        # every skill loads
python scripts/check_markdown_references.py
python scripts/check_no_dashes.py
python scripts/check_text_encoding.py      # Windows-safe text I/O
PYTHONPATH=src python -m pytest -q tests
python scripts/check_actor_inputs.py       # needs network; exit 2 = Apify unreachable
```

All but the last run on every pull request.

## Roadmap

| Milestone | Status |
|---|---|
| M0 Setup: schema, layout, checks | Done |
| M1 Voice: history scrape, corpus, voice profile | Code done, profile in review |
| M2 First source: YouTube to tweet, thread and article | Next |
| M3 Slack approval and Zernio publishing | Planned |
| M4 More sources: Digg, news, Reddit pain points, competitors | Planned |
| M5 Daily automation: 5 posts and 1 article a day | Planned |
| M6 Website export and analytics | Planned |
| M7 Production readiness | Started |

Live status: [docs/build.md](docs/build.md). Full spec: [docs/PRD.md](docs/PRD.md).

## Security

Secrets stay in `.env`, personal voice data stays local, and fetched content is treated as data, never instructions. See [SECURITY.md](SECURITY.md).

## Contributing

Pull requests are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) first; the checks above must pass.

## Credits

Built on these projects:

- [**x-skills**](https://github.com/sergebulaev/x-skills) by Sergey Bulaev: the writing engine, hook formulas and humanizer, adapted here.
- [**last30days**](https://github.com/mvanhorn/last30days-skill) by Matt Van Horn: the research skill, vendored unchanged.
- [**fastfetch**](https://github.com/unik47/fastfetch): web research and fact checks, vendored unchanged.

Details and versions: [VENDORED.md](VENDORED.md).

## License

[MIT](LICENSE). Vendored code keeps its own license file.
