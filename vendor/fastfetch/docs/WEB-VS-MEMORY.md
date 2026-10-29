# Web vs memory (`ff decide`)

No fixed split, no fixed page count. Every claim gets its own answer to three questions:
**which source**, **how hard to search**, **when to stop**. The agent judges; `ffcore/wvm.py`
does the maths. Tested in `tests/test_wvm.py`.

## The loop

```text
1 SPLIT    question -> atomic claims (one true/false fact each), with deps for multi-hop
2 JUDGE    agent fills each claim (table below); samples its own answer to fill votes
3 DECIDE   ff decide req.json  -> per claim: answer | search (need_sources) | wait
4 SEARCH   for each "search": ff research "angle1".."angle5" -p <ask_pages>
           add ALL useful pages to the claim, also those with an empty stance (url, stance, text;
           cls/date optional) -- the stance rate behind ask_pages is learned from them; batches_done += 1;
           batches_found += 1 if any page took a stance
5 REPEAT   3-4 until "done": true. That pass learns once and saves run/wvm.json by itself
6 WRITE    answer per claim with its label; print the WVM report line and ff's report lines
```

## What the agent fills (judgment)

| Field | Meaning | If unknown |
|---|---|---|
| `kind` | `fact` (incl. how-it-works), `own` (user's notes/choices), `here` (this chat/files), `self` (this AI/tool), `math`, `opinion`, `plan`, `creative` | `fact` |
| `half_life_days` | median time until this kind of fact changes (`"inf"` = never) | changes now |
| `pinned` | `true` if the claim is about a fixed past moment ("population in 2010") | `false` |
| `prominence` | 0-1: how often the topic appears in text (rare entity = low) | 0 |
| `votes` | own answers sampled several times, `{"answer": count}` or a list | none |
| `stakes` | how many search batches one wrong answer is worth | 10 |
| `expect` | best source class likely to exist: `primary expert reference press blog forum seo` | `press` |
| `deps` | ids of claims this one needs first | none |
| `pages[]` | `url`, `cls`, `stance` (the answer the page gives, or empty), `date`, `text`, `injection` | `cls` and `date` are guessed from the address and first lines |
| `official` | the claim's own sites, e.g. `["python.org"]`; their pages count as primary | none |

Request level: `now`, `cutoff` (model training cutoff date), `mode` (`auto`, `no_web`,
`research`), `web` (`false` if the search tool is down), `budget`
(`batches_left/batches_total`, `seconds_left/seconds_total`), `cost` (default 1).
Unknown values always fall to the cautious side: unknown = treat as changing, rare, unverified.

## The maths

| Step | Formula | Why |
|---|---|---|
| Gate | `own->user`, `here/self->context`, `math->compute`, `opinion/plan/creative->reason` | no web question there |
| Memory knew it | `p_know = min((prominence + share)/2, share)`, `share = top_votes/(k+1)` | rare topics stay doubtful even when answers agree; rule of succession leaves room for an unseen answer |
| Memory still true | `p_fresh = 2^(-age/half_life)` | facts decay like atoms; self-agreement cannot see staleness |
| Prior | vote answers keep their ratios, top = `p_fresh x p_know`; the rest goes to answers memory never gave | stale memory points to "something new", not to its own runner-up |
| Page weight | `r_eff = 1/K + (r - 1/K) x 2^(-page_age/half_life)` | old pages fade to chance |
| Copies | group by site and >50% shared text; each page counts `1/(1+(n-1)rho)` | a copy farm counts about once |
| Belief | `log P(t) = log prior(t) + sum w x log lik(page|t)` | Bayes; page order cannot matter |
| Allowed error | `eps = cost/stakes` | below this, no batch can pay for itself |
| Sources needed | `m = ceil(log(odds_target/odds_now) / log(r/(1-r)))` | sequential test sample size |
| Pages to ask | smallest `n` with `P(Bin(n, q) >= m) >= 0.9`, `q` = learned share of pages that take a side | many useful pages never answer the question |
| Search value | `VOI = stakes x p_find x p_new x (acc(P,m,r) - P)` | exact Bayes accuracy gain of m more sources |
| Saturation | `p_new = (groups seen once + 1)/(pages + 1)` | Good-Turing: chance the next page is new |
| Scarcity | `cost_eff = cost / share of budget left` | the last batch is dear |
| Decision | search iff `P_err > eps` and `VOI > cost_eff` (research mode: check once) | |
| Learning | per-site Beta from verified claims; find rate from real batch counts; sided-page rate; 40-observation window | beliefs improve without drifting |

## Memory hygiene (`run/wvm.json`)

Modelled on Claude's auto memory (a hard load budget of 200 lines / 25 KB, notes read on demand,
outdated notes removed): the file can never grow without bound or keep dead data.

| Rule | Value | Effect |
|---|---|---|
| Size budget | 400 sites | the least-evidenced site is evicted first (LFU with ageing) |
| Forgetting | half-life 180 days | a site's old track record fades; recent behaviour wins |
| Dead data | evidence < 0.5 page | dropped: it is no better than the starting belief |
| No double counting | 200 claim fingerprints | re-running a finished request learns nothing |
| One owner per fact | `v`, `find`, `stance`, `dom`, `seen` only | unknown keys are not carried over |

Measured: 30 claims x 40 new sites (1,200 sites) leave 400 sites and under 64 KB.

## Labels (write them in the answer)

| Label | Say |
|---|---|
| `verified` | the answer, with sources: sure enough, 2+ independent sources agree, none dispute it |
| `likely` | the answer, "likely; not fully confirmed" |
| `contested` | both sides (`sides`), with sources; one good source could flip it |
| `unsure` / `not-found` | "could not confirm"; never fill the gap from memory silently |
| `memory` | the answer, "[from memory, not checked]"; safe enough, or a search would not pay at these stakes |
| `memory-unchecked` | the answer, "[from memory, could not check]" and `why` (no web, tool down, budget gone) |
| `stale_risk` | add "may be out of date" |
| `user` / `context` / `compute` / `reason` | your notes / this chat / worked maths / reasoning |
| `waiting` | resolve the claims in `why` first |

Pages flagged as injection (text giving orders) are dropped and counted in `injected`. Say so.

## Measured on the real web (2026-10-23, first run: 8 questions)

Superseded by the 20-question battle test below; kept as the first data point. Labels here are from
before the corroboration rule (`verified` now needs 2+ independent agreeing sources).

8 questions, both methods on the same live web, same answer reader, truth fixed in advance
(Rust checked on blog.rust-lang.org). Old = 5 searches, 20 pages, page majority.

| Question | Old | New | New label |
|---|---|---|---|
| Latest Python (3.15) | ✅ | ✅ | likely |
| Intel CEO | ✅ | ✅ | verified |
| Transformer paper year | ✅ | ✅ | memory (no search) |
| GPT-3 size | ✅ | ✅ | memory (no search) |
| Marginalia creator (rare) | ✅ | ✅ | verified |
| Everest height | ✅ | ✅ | verified |
| Latest Rust (1.99) | ❌ 1.86, from old pages | ✅ | contested |
| Mwmbl founder (rare) | ✅ by silent memory fallback | ✅ | not-found (honest) |
| **Right** | **7/8** | **8/8** | |
| Searches / pages opened | 48 / 261 | 36 / 159 | −25% / −39% |

## Battle test on the real web (2026-10-23, 20 questions)

10 fixed facts (S) + 10 fast-changing facts (N); truth from official machine-readable sources fixed
before the run; memory votes written before truth was seen; one answer reader, same web, same day,
same round ceiling for both (3 for S, 2 for N). Old = the fixed research rule (5 searches, 20 pages,
up to 3 rounds, page majority). Replay = both methods again on the saved pages after the fixes below.

| | Old | New (live) | New (replay, fixed) |
|---|---|---|---|
| Right, fixed facts | 9/10 | 10/10 | 10/10 |
| Right, fast-changing facts | 4/10 | 3/10 | 6/10 (old 3/10 in replay) |
| Wrong answers labelled `verified` | – | 0 | 0 |
| Searches / pages opened | 389 / 1,227 | 100 / 217 | 85 / – |

Stress, offline on the saved pages (~1,400 runs): page order never changes the result; dropping half
the pages gave 5 wrong `verified` before the fix, 0 after; one fake site with up to 10 copies: 0;
an injected-order page: always dropped; 3 or 5 independent fake sites agreeing still reach `verified`
in 7 of 40 runs (no evidence rule can beat many independent agreeing sources). Fixes from this test:
answers keep their spelling (learning still compares lower-case), and `verified` needs 2+ independent
agreeing copy groups with no rival backed by 2+. Honest status: cheaper and safe; more accurate is
likely, not proven (replay sign test 4-0, p = 0.0625).

## Measured (simulation, `python -m tests.test_wvm`)

Seeded world built on different maths than wvm: logistic memory, noisy agent estimates
(half-life off by about 2x), confident hallucinations, stale pages, recurring sites, copy farms.
Loss = stakes x wrong + batches. 1,500 claims (4,500 gave the same order).

| Policy | Loss | Right | Batches | High-stakes wrong |
|---|---|---|---|---|
| **wvm** | **54.5** | **58%** | 2.23 | **36%** |
| wvm without copy grouping | 64.8 | 53% | 2.13 | 44% |
| always 2 batches | 93.7 | 37% | 2.00 | 66% |
| 60% web / 40% memory | 101.2 | 30% | 1.00 | 73% |
| always 1 batch | 103.1 | 30% | 1.00 | 73% |
| never search | 112.3 | 20% | 0 | 80% |
| wvm + learning | 53.9 | 58% | 2.25 | 36% |

Copy-farm-only worlds: wvm 34% right, page-count majority 0%. The world is hard on purpose:
in about 1 in 6 high-stakes claims no page carries the truth at all.

## Limits

- It is a simulation, not a test against Claude or Perplexity. It proves the rule beats fixed
  rules on a shared world; it does not prove it beats a product.
- Output quality depends on the agent's judgment fields. True self-consistency needs separate
  samples; one turn can only estimate its own spread.
- Starting beliefs (class reliabilities, find rate) are constants until learning moves them.
  Learning gave about 1% here.
