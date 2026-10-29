# PRD: X Content Engine

Owner: Nihal (X handle kept in `.env` as `X_HANDLE`, never committed)
Status: Draft v1, decisions from the planning chat
Base: re-engineered from [sergebulaev/x-skills](https://github.com/sergebulaev/x-skills) (MIT)

---

## 1. Goal

A system that finds content on four platforms and turns it into **X posts and X articles in Nihal's own voice**. Every piece is approved in Slack before Zernio publishes it to X. Published pieces also go to Nihal's website.

**Daily target:** at least **5 posts and 1 article**, all in English.

**Main problem to solve:** tone. Output must read like Nihal wrote it, not like generic AI writing.

## 2. Decisions

| Area | Decision |
|---|---|
| Base | Keep the x-skills writing engine: humanizer, hook formulas, voice rules, thread structure. Remove everything unused (§13). |
| Output | English only. X posts (single tweet or thread) and X articles. No LinkedIn or other platforms. |
| Sources | YouTube, Reddit (pain points), Digg and other news sites, competitor X accounts |
| Scraping | Scrapling for Digg and news sites. Agent Reach for YouTube, Reddit and X. Apify for Nihal's tweet history, his following list and competitors' tweets. Firecrawl and Apify are fallbacks. |
| Database | Neon Postgres with pgvector. Raw scrape files stored locally in `data/raw/`. |
| Voice | Built from all of Nihal's scraped tweets: example retrieval, voice profile, story bank, a voice check, and learning from edits |
| Competitors | Pulled from Nihal's following list into a table. He approves or ignores each account before its tweets are scraped. |
| Posting | Zernio API: tweets, threads and X Articles, with scheduling and analytics |
| Approval and alerts | Slack, with interactive buttons and a separate alerts channel |
| Runtime | Kiro skills for interactive work. Python jobs and the Slack bot for the daily automated run. |

## 3. Scope

**In scope**
- Ingest from YouTube, Reddit, Digg and news URLs, and competitor X accounts
- Normalize every item into one brief format
- Write in the chosen format: single tweet, thread or article
- Voice engine and pass/fail voice check
- Similarity guard against copying competitors
- Slack approval queue and alerts
- Scheduled publishing through Zernio
- Export to the website
- Content log and analytics feedback

**Out of scope**
- LinkedIn, Instagram and every other output platform
- Image generation (Pixfaro removed)
- Auto-replies and quote tweets (see open questions)
- Languages other than English

## 4. Sources and tools

| Source | Find | Extract | Primary tool | Fallback |
|---|---|---|---|---|
| YouTube | Keyword or channel search, ranked by views and recency, or a pasted link | Transcript, title, channel, duration, views | Agent Reach (yt-dlp) | Apify |
| Reddit | Search configured subreddits by keyword, plus top of the week | Post, top comments, scores | Agent Reach (OpenCLI or rdt-cli; login required) | Apify |
| Digg | Front page and configured categories | Headline, rank, outbound link, then the full article text | Scrapling (`DynamicFetcher` or `StealthyFetcher`, since Digg renders with JavaScript) | Firecrawl, Jina Reader |
| News URL | A link Nihal provides | Clean article text, title, author, date | Scrapling | Firecrawl, Jina Reader |
| Competitors on X | Approved competitor handles, ranked by engagement | Tweet text, type, metrics | Apify | Agent Reach (twitter-cli) |
| Nihal's X history | Full timeline, once | All tweets, metrics, profile | Apify | None |

Rules:
- Every source module returns the same `SourceItem` shape (see `db/schema.sql`, table `source_items`).
- Already-used items are skipped (deduplicated by URL or external id).
- Each source has an ordered backend list in `config/settings.yaml`. Switching backends is a config change, not a code change.
- Agent Reach logins (X and Reddit cookies) use **spare accounts**, never the owner's main X account.

## 5. Pipeline

```
FIND → FETCH → BRIEF → PICK FORMAT → WRITE → VOICE CHECK → SLACK APPROVAL → SCHEDULE (Zernio) → WEBSITE EXPORT → LOG + METRICS
```

1. **Find and fetch:** source modules collect candidates and store them in `source_items`.
2. **Score:** each candidate is ranked by fit with Nihal's pillars, engagement, freshness and novelty (not covered recently).
3. **Brief:** the top candidates become a structured brief: key points, numbers, quotes, pain points, a suggested angle, a suggested format and source attribution.
   - **Reddit:** pain points are grouped across many threads and ranked by frequency and intensity. Real quotes are kept as evidence.
   - **Competitor tweets:** only the underlying idea is kept, never the wording.
4. **Pick format:** single tweet, thread or article. The system suggests one (long or deep material leans toward an article), and Nihal can override it in Slack.
5. **Write:** in Nihal's voice (§6), using the hook formulas and the thread and article structures.
6. **Voice check:** pass or fail before Nihal sees anything (§6.4). A failed draft is rewritten up to 2 times, then dropped.
7. **Similarity guard:** a draft too close to its source tweet or article is blocked (vector similarity above a threshold, plus n-gram overlap).
8. **Approval in Slack (§9):** approve, edit, regenerate or reject.
9. **Schedule:** approved items are sent to Zernio with their slot time.
10. **Website export:** published items are exported (§10.2).
11. **Log and metrics:** everything is recorded. Metrics are pulled at 1 hour, 24 hours and 7 days after posting.

## 6. Voice engine

### 6.1 Voice corpus
- Apify scrapes **all** of the owner's tweets once and stores them in `tweets`.
- **Default examples:** original posts and threads, with retweets excluded. Replies are kept but weighted lower. Better-performing tweets are weighted higher, measured as engagement relative to follower count.
- Each example gets an embedding, stored in `voice_corpus` with pgvector.
- **At write time:** the 3 to 5 most similar examples are pulled into the prompt as live examples.

### 6.2 Voice profile
- Generated from the corpus using the `x-humanizer` profile mode.
- Covers sentence length, openings and endings, vocabulary, punctuation habits, emoji and hashtag use, topics, opinions, phrases Nihal always uses and words he never uses.
- Includes **Nihal's word list**: words and phrases to use and to avoid. He will supply this.
- Versioned in `voice_profiles`. The active version lives in `.kiro/steering/voice-profile.md`, which is gitignored.

### 6.3 Story bank
- Built from an optional 20 to 30 minute interview: projects, numbers, wins, failures, opinions, recurring stories, and topics that are off-limits.
- Lets drafts add Nihal's own take instead of just summarizing the source.
- **Never invent numbers or experiences.** Anything personal must come from the story bank or the corpus.

### 6.4 Voice check (gate)
Each draft is scored on:
- AI-tell density: the x-humanizer scrub rules and audit checklist
- Similarity to the voice corpus
- Use of the word list: required words present, banned words absent
- Format rules: character limits, tweet split, article structure

The draft must pass a threshold set in `config/settings.yaml`. The score is shown in Slack.

### 6.5 Learning from edits
- Every Slack edit saves the draft and the final version side by side in `draft_edits`.
- A weekly job turns repeated edit patterns into rules (for example, "always cut the first sentence", "never use 'leverage'"). The rules go into the voice profile after Nihal approves them in Slack.
- Approved and published posts are added to the voice corpus.
- **Success metric:** the edit rate (share of drafts edited, and edit distance) goes down week over week.

## 7. Formats

| Format | Rules |
|---|---|
| Single tweet | ≤ 280 characters, one idea, hook formulas X1 to X6 and X11 |
| Thread | 4 to 10 tweets split with `---`, each ≤ 280 characters, formulas X7 to X10, thread structure from x-skills |
| X article | Title, hook intro, scannable sections, a concrete takeaway. Default length 800 to 1,500 words, configurable. Published through Zernio's article support. |

**Daily mix (default, configurable):** 3 single tweets, 2 threads and 1 article. The system writes **8 post drafts and 2 article drafts** so rejected drafts have replacements.

## 8. Daily schedule

| When | Job |
|---|---|
| 06:00 | Ingest new items from all sources. Refresh metrics for posts made in the last 7 days. |
| 07:00 | Score sources, write briefs, write 8 post drafts and 2 article drafts, run the voice check and similarity guard |
| 07:30 | Send the daily queue to Slack |
| Slot times | Approved items publish through Zernio. Default: 5 post slots and 1 article slot, derived from when Nihal's past tweets got the most engagement. |
| 21:00 | Slack summary: what was published and early engagement |
| Weekly | Edit-pattern rules, a "what worked" report that feeds scoring and pillars, and a competitor refresh |

Times are set in `config/settings.yaml` in Nihal's timezone, which is still to be confirmed.

## 9. Slack

**Channels:** `#x-approvals` for the queue and `#x-alerts` for system alerts. One channel works too; set it in config.

**Daily queue message** (one card per draft):
- Format, source and link, slot time, voice score, similarity score, and the text. For articles, the title and preview, with the full text in a thread reply.
- **Buttons:**
  - **Approve:** sent to Zernio for its slot.
  - **Edit:** opens a popup with the text. Saving schedules it and records the edit.
  - **Regenerate:** writes a new draft from the same brief.
  - **Reject:** drops the draft and promotes a backup.
  - **Change format:** turns a post into an article or the reverse.
- A draft that isn't approved by a cutoff time is never published. Nothing goes out without approval.

**Alerts:**
- A scrape or backend failed
- Zernio failed to publish, or the X account disconnected
- Spend is near its limit (Apify, X through Zernio, the LLM)
- The queue has fewer than 5 posts or no article
- A post is doing unusually well or badly

**Runtime:** a Slack bot using Bolt for Python in Socket Mode. It needs no public URL, but it must stay running: on Nihal's PC or on a small server (to be decided).

## 10. Publishing

### 10.1 Zernio
- Python SDK or REST (`POST /v1/posts`) with the `twitter` platform. Single tweets use `content`, threads use `threadItems`, and articles use Zernio's article support.
- Approved items are scheduled with `scheduledFor` and `timezone`.
- **Requirement:** a card on file in Zernio. X charges for every API call and Zernio passes that cost through, so check current rates.
- Zernio's analytics API supplies post metrics after publishing. Apify is only needed for the first history scrape and for competitors.
- **Idempotency:** each draft is published at most once (unique `zernio_post_id` per draft). Retries use exponential backoff and raise a Slack alert.
- **Approval is enforced in code:** the publish function refuses any draft without an approval record whose content hash matches the text being published.

### 10.2 Website
- Every published post or article is exported with its metadata: title, slug, body, format, X URL, published date and source attribution.
- **Export target:** to be decided, based on the website stack (for example a CMS API, markdown in a git repo, or the site reading `website_exports` from Neon).

## 11. Data model

The full schema is in `db/schema.sql` (Neon Postgres with pgvector).

| Table | Purpose |
|---|---|
| `accounts` | Nihal and every tracked account. Role is `me`, `candidate`, `competitor` or `ignored`. |
| `tweets` | Every scraped tweet (Nihal's and competitors') with metrics and the raw JSON |
| `tweet_metrics` | Metric snapshots over time |
| `voice_corpus` | Tweets chosen as voice examples, with weights and embeddings |
| `voice_profiles` | Versions of the voice profile |
| `voice_rules` | Learned rules and the word list |
| `competitors` | View over `accounts`: candidates from the following list and their review status |
| `scrape_runs` | Every scrape: source, backend, item count, cost, status |
| `source_items` | Normalized items from YouTube, Reddit, Digg, news and competitors |
| `pain_points` | Reddit pain-point clusters with evidence |
| `briefs` | Structured briefs |
| `drafts` | Drafts with format, scores and status |
| `approvals` | Slack approval records, including the content hash |
| `draft_edits` | Draft versus final text, for voice learning |
| `publications` | Zernio post ids, URLs and schedule times |
| `website_exports` | What was sent to the website, and its status |

Raw scrape files are saved under `data/raw/<source>/<date>/<run_id>.json` so items can be re-processed without paying again.

## 12. Architecture and repo layout

```
twitter-X/
  docs/PRD.md
  .kiro/
    steering/          change-policy.md, voice-rules.md (always on),
                       voice-profile.md and story-bank.md (private, gitignored)
    skills/            x-post-writer, x-thread-builder, x-article-writer, x-humanizer,
                       x-hook-extractor, x-content-planner, source-youtube,
                       source-reddit-painpoints, source-news, source-competitors
  references/          hook-formulas, algorithm-heuristics, thread-structure, article-structure
  config/settings.yaml sources, pillars, slots, limits, thresholds, backend order
  db/schema.sql
  src/engine/
    sources/           youtube.py, reddit.py, digg.py, news.py, x_apify.py
    pipeline/          score.py, brief.py, write.py, voice_check.py, similarity.py
    voice/             corpus.py, profile.py, learn.py, embeddings.py
    publish/           zernio.py, website.py
    slack/             bot.py, blocks.py, alerts.py
    db.py, config.py, llm.py, cli.py
  jobs/                ingest, draft, send_queue, metrics, weekly (run by Task Scheduler or cron)
  data/                raw/, gitignored
  .env                 secrets, gitignored (template: .env.example)
```

- **Language:** Python 3.12.
- **Libraries:** `psycopg`, `pgvector`, `slack-bolt`, the Zernio Python SDK, `apify-client`, `scrapling`, and `fastembed` for local embeddings (no API key needed). Versions will be pinned.
- **LLM:** unattended daily jobs need an LLM API (Anthropic, by default). Interactive work runs through Kiro skills.
- **Scheduling:** Windows Task Scheduler if the system runs on the PC, or cron or systemd if it runs on a server.

## 13. Reuse from x-skills and cleanup

**Keep and adapt** (moved into the new layout):
- `skills/x-post-writer`
- `skills/x-thread-builder`
- `skills/x-humanizer`: scrub rules, audit checklist, profile and interview sub-skills
- `skills/x-hook-extractor`: used for competitor analysis
- `skills/x-content-planner`: pillars framework
- `references/`: hook formulas, voice rules, algorithm heuristics. The voice profile and story bank templates move to steering.
- `lib/url_parser.py`, `lib/apify_client.py`, `lib/_env.py`: moved into `src/engine/`
- CI checks: frontmatter, markdown references, no secrets. Paths are updated.

**Remove (unused):**
- Codex packaging: `.codex-marketplace/`, `.codex-plugin/`, `.agents/plugins/`, `.codexignore`, `scripts/sync_codex_marketplace.py`
- Claude plugin packaging: `.claude-plugin/`
- Paid and unused backends: `lib/publora_client.py`, `lib/pixfaro_client.py`, `lib/approval.py` (replaced by real approval records), and `lib/backend_selector.py` (replaced by `publish/zernio.py`)
- Skills: `x-repurposer` (LinkedIn and blog, replaced by the source modules), `x-profile-optimizer`, `x-audience-insights` (replaced by the database and metrics), the x-humanizer illustration sub-skill (Pixfaro)
- Branding: `assets/`, the README, AGENTS.md, CLAUDE.md, SECURITY.md and the root SKILL.md router. These are rewritten for this project.
- `.github/workflows/hol-plugin-scanner.yml`, which only matters for plugin marketplaces
- The author's example content: the x-content-planner example week
- `requirements-lock.txt`, which is regenerated
- `x-reply-drafter`: removed unless replies come back into scope

**Done.** Everything kept was moved into the layout above (shared references to `references/`, voice rules, profile and story bank to `.kiro/steering/`, Python to `src/engine/`, checks to `scripts/`), and the `x-skills/` clone was deleted with Nihal's approval. The original is still on GitHub.

## 14. Config and secrets

- **Secrets** go only in `.env`; the template is `.env.example`.
- **Non-secret settings** go in `config/settings.yaml`.
- `.env`, `data/`, the voice profile and the story bank are gitignored. The CI secrets check stays.

## 15. Costs and limits (defaults, configurable)

| Item | Default |
|---|---|
| Nihal's history | Full scrape once, then refreshed through Zernio analytics |
| Following list | Scraped once, then monthly |
| Each competitor | Last 200 tweets, then weekly new tweets |
| Monthly spend caps | Apify, LLM and X (through Zernio), each with a Slack alert at 80% |

Pricing is not verified here. Check current Apify, Zernio and X, and LLM pricing before setting the caps.

## 16. Risks

| Risk | Mitigation |
|---|---|
| Accounts used for scraping get flagged | Spare accounts only. Respect rate limits. |
| Scrapers break when platforms change | Ordered backend fallbacks and alerts |
| Drafts sound generic | Corpus examples, word list, voice check, edit learning |
| Copying competitors | Similarity guard. Idea extraction only. |
| Accidental posting | Approval with a content hash, idempotency, cutoff time |
| Neon free tier or cost limits | Monitor storage. Keep raw JSON on disk instead of in the database. |
| The bot is down when the PC is off | Move to a small server if needed |

## 17. Build phases and acceptance criteria

| Phase | Deliverable | Done when |
|---|---|---|
| 0. Setup | Accounts, keys, Neon schema, project layout, x-skills cleanup | `schema.sql` applied, config loads, unused files removed |
| 1. Voice | Apify scrape of the owner's account, corpus, embeddings, voice profile | All tweets in `tweets`. Voice profile generated and approved by Nihal. |
| 2. First source | YouTube to tweet, thread and article | Nihal rates 3 sample drafts as "sounds like me" |
| 3. Slack and Zernio | Approval queue, edit capture, scheduled publishing, alerts | One approved post published through Zernio. Unapproved drafts can't be published. |
| 4. More sources | Digg and news, Reddit pain points, competitors with the similarity guard | Each source produces briefs. Competitor drafts pass the similarity guard. |
| 5. Daily automation | Jobs on a schedule: 5 posts and 1 article queued every day | 7 days in a row with a full queue by 07:30 |
| 6. Website and analytics | Website export, metrics at 1 hour, 24 hours and 7 days, weekly report, edit learning | Weekly report in Slack. Edit rate is tracked. |

## 18. Open questions

| # | Question | Default until answered |
|---|---|---|
| 1 | Nihal's word list (use and avoid) | Learned from the corpus only |
| 2 | Mix of single tweets and threads | 3 singles and 2 threads |
| 3 | Timezone and slot times | Derived from past engagement; timezone to be confirmed |
| 4 | YouTube topics and channels, subreddits, Digg categories, news sites | To be decided |
| 5 | Content pillars | Inferred from the corpus, then confirmed |
| 6 | Filter for the competitor list (minimum followers, niche) | Everyone followed, auto-tagged, then reviewed manually. Phase 1: the following list has only 28 accounts (loaded as `candidate`, source `following_list`), so manual competitor adds are expected (`accounts.source = 'manual'`). |
| 7 | Where the Slack bot and jobs run (PC or server) | PC |
| 8 | Website stack and export method | To be decided |
| 9 | Apify actors for tweets and the following list | Decided in phase 1: `xquik~x-tweet-scraper` (profile `/with_replies` URL, `respectProfileSubpages`, returned 317 of 320 tweets for $0.05) and `xquik~x-follower-scraper` (`relation: following`, 28 accounts, under $0.001). Both $0.00015 per item. |
| 10 | Story bank interview | Recommended. Optional. |
| 11 | Replies and quote tweets in scope? | No |
| 12 | Article length | 800 to 1,500 words |
| 13 | Monthly spend caps | To be decided |
