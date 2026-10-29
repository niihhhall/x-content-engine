# Changelog

## 1.3.0 — 2026-10-23

- `ff decide`: `verified` now needs 2+ independent agreeing sources and no rival backed by 2+
  (otherwise `likely`). Answers keep their original spelling; learning still compares lower-case.
- Real-web battle test, 20 questions: right 13 vs 13 live, 16 vs 12 on replay after the fixes;
  0 wrong `verified`; 100 vs 389 searches. See `docs/WEB-VS-MEMORY.md`.
- 3 new tests (201 total).

## 1.2.0 — 2026-10-23

- `ff decide` learns by itself once every claim is finished (`--no-learn` to skip); re-runs never
  count twice (claim fingerprints).
- Bounded memory in `run/wvm.json`: 400 sites max (least-evidenced evicted), 180-day forgetting,
  dead entries dropped, 200 fingerprints max.
- `ask_pages`: binomial sizing from the learned share of pages that take a side.
- Page class and date guessed from the address and first lines; `official` sites count as primary.
- Real-web test: 8/8 right vs 7/8 for the fixed rule, with 25% fewer searches.

## 1.1.0 — 2026-10-23

- `ff decide`: web vs memory per claim, no fixed split or page count (`ffcore/wvm.py`,
  `docs/WEB-VS-MEMORY.md`). Half-life decay, Bayes with copy grouping, value-of-information stop,
  Good-Turing saturation, scarcity pricing, learned site reliability. 56 tests incl. a simulated
  world where it costs ~42% less than the best fixed rule.

## 1.0.0 — 2026-10-23

First packaged release.

- Installers for Windows (`install.ps1`) and macOS/Linux (`install.sh`): venv, pinned packages,
  fill-in-the-blank keys, `ff` command, `ff doctor`, self-tests. Safe to re-run; `-Uninstall`.
- `ff keys` (fill in / `--check` / `--fix`) and `ff doctor`. Neither prints a key value.
- A broken `keys.json` (missing comma, Notepad BOM) no longer switches every key lane off.
- 11 lanes: serper, parallel, tavily, brave_api (keys); tavily_free, firecrawl, mwmbl, marginalia
  (keyless); bing, brave, ddg (page copy, strict caps).
- Caps fit a 31-day month (`day cap × 31 ≤ free monthly amount`): tavily and brave_api 32/day,
  mwmbl 60/day.
- `Retry-After` is obeyed: it can lengthen a rest, never shorten it (max 24 h).
- Math-governed pipeline: binomial sizing, Beta belief on useful pages, RFC 6298 per-lane wait,
  BM25 on-topic test, site cap and entropy, up to 3 fill rounds, honest DONE / SHORT verdict.
