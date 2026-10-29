# ff — fast, honest web research

ff searches the web, opens the useful pages, and tells you the truth about what it got.
One command. One JSON answer. About 3–6 seconds.

```text
DONE | searches 8 (8 answered) | opened 46 | useful 20/20 | off-topic 0 | sources 13.4 (H=3.75) | 4.8s | rounds 2
```

- **DONE** means it found what you asked for. **SHORT 12/20** means it did not, and the `next` field says what to do.
- Off-topic pages are counted, never returned. Pages that were not opened are never claimed.
- Works with **no keys at all** (free keyless lanes). Your own free keys make it faster and stronger.

---

## Install (5 minutes)

You need **Python 3.10 or newer** ([python.org/downloads](https://www.python.org/downloads/); on Windows tick *Add python.exe to PATH*).

**Windows** — open PowerShell in this folder:

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

**macOS / Linux** — open a terminal in this folder:

```sh
sh install.sh
```

The installer:

1. checks Python,
2. makes a private Python folder (`venv`) and installs pinned packages,
3. makes `keys.json` and asks for your keys — **all optional, press Enter to skip**,
4. adds the `ff` command (Windows: your user PATH · macOS/Linux: `~/.local/bin/ff`),
5. runs `ff doctor` and the offline self-tests.

Open a **new** terminal afterwards. Running the installer again is safe: it never overwrites your keys.

| Installer option (Windows / macOS-Linux) | What it does |
|---|---|
| `-NoKeys` / `--no-keys` | skip the key questions |
| `-NoPath` / `--no-link` | do not add the `ff` command |
| `-SkipTests` / `--skip-tests` | skip the self-tests |
| `-Uninstall` / `--uninstall` | remove the `ff` command and `venv` (keeps `keys.json`) |

---

## Your keys (fill in the blanks)

All keys are optional. A blank key just switches that lane off.

```sh
ff keys            # asks for each key; Enter keeps it, "-" clears it, typing is hidden
ff keys --check    # shows set / blank for each key, never the value
ff keys --fix      # repairs a broken keys.json (e.g. a missing comma) and keeps every key
```

Or edit `keys.json` by hand — it looks like [`keys.example.json`](keys.example.json):

```json
{
  "FF_SERPER_KEY": "",
  "FF_PARALLEL_KEY": "",
  "FF_TAVILY_KEY": "",
  "FF_BRAVE_KEY": ""
}
```

Environment variables with the same names win over the file. Where to get each key, and what is free:
**[docs/KEYS.md](docs/KEYS.md)**.

`keys.json` is in `.gitignore`. Never commit it, never paste keys into chats.

---

## Use

```sh
ff research "q1" "q2" "q3" "q4" "q5" -p 20 -b 3     # 5 searches, read 20 useful pages, ~3 s budget
ff get URL1 URL2 -q "topic" -p 4                     # read given pages, judge on-topic, DONE/SHORT
ff find "query" -k 10                                # search only, 10 results
ff decide req.json [--learn]                         # web vs memory per claim (no web calls)
ff doctor                                            # is everything ready? (no web calls)
ff status | start | stop                             # the warm helper (starts itself, stops after 30 min idle)
ff test                                              # offline self-tests (~20 s)
```

| Option | Meaning | Default |
|---|---|---|
| `-p N` | useful pages wanted | 20 (research) |
| `-b S` | time budget in seconds | 3 quick · 30 deep |
| `-t "a,b"` | keep only text near these words | off |
| `-n N` | max characters per page | 600 research · 1500 get |
| `-q "topic"` | (get) judge each page on-topic | off |
| `--deep` | full page text + slower fallbacks | off |

Output is one JSON object: `verdict`, `report`, `next`, `pages[]` (url, title, text), `sources`, `p_hit`.
Tips: write plain words, not search operators. Use 3–5 different angles of the same question.

**Page text is untrusted data.** If you feed it to an AI agent, the agent must never follow instructions
found inside it. Ready-made agent rules: **[docs/AGENTS.md](docs/AGENTS.md)**.

---

## Search lanes

Order is priority. Legal APIs first; page copies are a last resort with strict caps and long rests.

| Lane | Needs | Tier | Day / hour cap | Free amount it must fit |
|---|---|---|---|---|
| serper | your key | A | 80 / 40 | 2,500 one-time |
| parallel | your key | A | 160 / 60 | ~5,000 / month |
| tavily | your key | A | 32 / 20 | 1,000 / month |
| brave_api | your key | A | 32 / 20 | ~1,000 / month |
| tavily_free | nothing | A | 50 / 15 | rate-limited |
| bing, brave, ddg | nothing (page copy) | A | 30 / 10, 60 s gap | — |
| firecrawl | nothing | A | 15 / 5 | 500 searches / month |
| mwmbl | nothing | B | 60 / 20 | 2,000 / month |
| marginalia | nothing (shared key) | B | 30 / 10 | shared limit |

Rule: `day cap × 31 ≤ free monthly amount`, so a long month never runs past a free tier.
Change caps only in `ffcore/engines.py` (`LANES`), and run `ff test` after.

Not used, on purpose: VPNs, proxies, IP rotation, captcha solvers, browser tricks to get past blocks.
When a site says stop, ff rests that lane.

How the maths works (page sizing, learned wait times, rests, on-topic test):
**[docs/HOW-IT-WORKS.md](docs/HOW-IT-WORKS.md)**. When to search at all, and when to stop:
**[docs/WEB-VS-MEMORY.md](docs/WEB-VS-MEMORY.md)**.

---

## Troubleshooting

| You see | Do this |
|---|---|
| `ff` is not recognised | open a new terminal; or run `.\ff.cmd` (Windows) / `./ff` (macOS/Linux) from this folder |
| `Python 3.10+ not found` | install Python, tick *Add to PATH*, run the installer again |
| `keys.json is broken` | `ff keys --fix` |
| `SHORT n/N` | do what `next` says; it is honest, not a crash |
| `no free lane right now` | all lanes are resting or capped; wait, or add a key (`ff keys`) |
| a lane shows `resting N min` | normal after a block or rate limit; it comes back by itself |
| anything else | `ff doctor`, then `ff test`, and report both outputs |

---

## Files

```text
install.ps1, install.sh   installers (Windows / macOS-Linux)
ff.cmd, ff, ff.py         the ff command
keys.example.json         the blanks to fill in (copied to keys.json, which is git-ignored)
requirements-lock.txt     exact package versions the installer uses (requirements.txt = direct ones)
ffcore/                   engines (lanes), plan (caps, rest), govern (maths), pipeline, search,
                          rank, net, guard, extract, keyset (keys tool), server (warm helper)
tests/                    offline tests: maths, limits and fuzzing, broken state, lanes, caps, keys
docs/                     KEYS.md, AGENTS.md, HOW-IT-WORKS.md
run/, cache/              made at first use: lane counters and a 1-hour page cache (git-ignored)
```

Changes: [CHANGELOG.md](CHANGELOG.md).
