# How ff decides

All numbers live in code and are covered by tests. Change them only with `ff test` passing.

## One research call

```text
queries -> plan.pick (book lanes) -> engines (search, parallel) -> rank (clean, merge)
        -> pipeline (open pages, judge on-topic, site spread) -> fill rounds (max 3) -> verdict
```

## The maths (ffcore/govern.py)

| Question | Method | Numbers |
|---|---|---|
| How many pages to open? | Binomial sizing: smallest n with P(useful ≥ want) ≥ confidence | confidence 0.995, ceiling max(8, min(80, 4 × pages)) |
| How often is a page useful? | Beta belief, sliding window, cautious lower bound | prior (8, 2), window 40 pages, z = 0.84 |
| How long to wait for a lane? | RFC 6298 smoothed time, per lane, Karn doubling on timeout | α 1/8, β 1/4, K 6, 1.5–6 s, start 3 s |
| Is a page on topic? | BM25-style score + share of query words covered | k1 1.2, b 0.5, coverage ≥ 0.5, score ≥ 0.15 |
| Too many pages from one site? | per-site cap + entropy report | cap max(2, pages/10) |
| When to stop? | DONE at want, else fill | ≤ 3 rounds, hard end min(2 × budget, budget + 10 s) |

## Lanes, caps and rests (ffcore/plan.py, ffcore/engines.py)

- Each search books up to 2 strong (tier A) lanes, or 1 if a key lane leads, plus at most 1 weak
  (tier B) lane. Order in `LANES` is priority.
- A lane is used only if it is awake, under its day and hour caps, and past its minimum gap.
- Counters live in `run/lanes.json` under a cross-process lock. A damaged file never blocks a lane.

| What happened | Rest |
|---|---|
| too slow, 1st and 2nd time in a row | none — the learned wait time grows instead |
| too slow, 3rd+ time | 120 s × 2^(n−3), jitter |
| API rate limit (429) | 600 s × 2^(n−1), at most 6 h, jitter |
| quota or key error (401, 402, 403, 432) | 24 h |
| page copy blocked (202, 403, 429, captcha) | 24 h |
| page copy empty or junk | 600 s × 2^(n−1), at most 24 h, jitter |
| server sends `Retry-After` | rest is at least that long (at most 24 h); never shorter than the rule |

## Tests

`ff test` runs the offline suite: maths properties and fuzzing (NaN, infinity, hostile input),
14 kinds of damaged state file, a held lock, 4 processes and 8 threads never passing a cap,
lane parsing and error mapping, caps that fit a 31-day month, `Retry-After` parsing, and the
keys tool. `ff test --live` also calls the real lanes and spends quota.
