"""govern - the math that decides how much to fetch, when to wait, and what to report.

Pure functions. No network, no files. Every function accepts ANY input (NaN, inf, negative,
None, text) and returns a finite number inside its documented range; bad numbers fall back
to a cautious default. Every formula is checked against an independent calculation in
tests/test_govern.py; tests/test_limits.py fuzzes the edges.

 1. binom_tail / pages_to_open   how many pages to open so that `want` useful ones are
                                 almost certain (exact binomial tail, log space)
 2. beta_update / beta_lower     learn the useful-page rate p from results, forget old runs
 3. rto_update / rto / backoff   per-service wait time learned from real latencies
                                 (RFC 6298, the TCP timer: smoothed mean + K x deviation,
                                 doubled after every timeout)
 4. entropy / diverse_count /    keep the final set spread over many sites
    diversify
 5. relevance                    saturating term score (BM25 without IDF) per page
 6. verdict / report / next_hint one honest line: DONE or SHORT, with the counts
"""
import math
import re
from collections import Counter

from . import rank


def num(x, default=0.0, lo=-math.inf, hi=math.inf):
    """x as a finite float clamped to [lo, hi]; `default` when x is not a usable number."""
    try:
        v = float(x)
    except (TypeError, ValueError, OverflowError):
        return default
    return default if not math.isfinite(v) else min(hi, max(lo, v))


# ---- 1. binomial sizing ---------------------------------------------------------------

MAX_N = 5000


def binom_tail(n, p, k):
    """P(X >= k) for X ~ Binomial(n, p). Exact; summed in log space so it never overflows."""
    n, k, p = int(num(n, 0, 0, MAX_N)), int(num(k, 0, -MAX_N, 10 * MAX_N)), num(p, 0.0, 0.0, 1.0)
    if k <= 0:
        return 1.0
    if k > n or p <= 0:
        return 0.0
    if p >= 1:
        return 1.0
    lp, lq, lg = math.log(p), math.log1p(-p), math.lgamma
    base = lg(n + 1)
    t = [base - lg(i + 1) - lg(n - i + 1) + i * lp + (n - i) * lq for i in range(k, n + 1)]
    m = max(t)
    return min(1.0, max(0.0, math.exp(m) * sum(math.exp(x - m) for x in t)))


def pages_to_open(p, want, conf=0.995, cap=80):
    """Smallest n with P(at least `want` useful of n) >= conf. `cap` if even that is not enough.
    An unusable p counts as 0.02 (open as many as allowed)."""
    want = int(num(want, 1, 1, 1000))
    cap = int(num(cap, want, want, MAX_N))
    p = num(p, 0.02, 0.02, 1.0)
    conf = num(conf, 0.995, 0.5, 0.999999)
    lo, hi = want, cap                         # the tail only grows with n -> binary search
    if binom_tail(hi, p, want) < conf:
        return cap
    while lo < hi:
        mid = (lo + hi) // 2
        if binom_tail(mid, p, want) >= conf:
            hi = mid
        else:
            lo = mid + 1
    return lo


# ---- 2. learning p --------------------------------------------------------------------

PRIOR = (8.0, 2.0)          # worth 10 pages of belief, mean 0.8
WINDOW = 40.0               # max pages of memory: older runs fade (a sliding window)


def beta_update(a, b, s, f, window=WINDOW):
    a, b = num(a, PRIOR[0], 0.0, 1e6), num(b, PRIOR[1], 0.0, 1e6)
    a, b = a + num(s, 0.0, 0.0, 1e6), b + num(f, 0.0, 0.0, 1e6)
    window, tot = num(window, WINDOW, 1.0, 1e6), a + b
    if tot > window:
        a, b = a * window / tot, b * window / tot
    return a, b


def beta_lower(a, b, z=0.84):
    """Cautious p: mean minus z standard deviations of the Beta(a, b) belief (z=0.84 -> ~80% sure)."""
    a, b = num(a, 0.0, 0.0, 1e6), num(b, 0.0, 0.0, 1e6)
    t = a + b
    if t <= 1e-6:                                 # no usable evidence (also guards t*t underflow)
        return PRIOR[0] / sum(PRIOR)
    mean = a / t
    sd = math.sqrt(a * b / (t * t * (t + 1)))
    return min(0.99, max(0.05, mean - num(z, 0.84, 0.0, 10.0) * sd))


# ---- 3. wait time per service (RFC 6298) -----------------------------------------------

ALPHA, BETA, K, GRAIN = 1 / 8, 1 / 4, 6, 0.1     # RFC 6298 uses K=4; answers here are two-humped
                                                  # (cold TLS ~2.4 s vs warm ~0.4 s), so K=6 (measured)
MAX_S = 3600.0


def rto_update(srtt, rttvar, r):
    """New (smoothed time, deviation) after one answer that took r seconds."""
    r = num(r, 0.0, 0.0, MAX_S)
    srtt, rttvar = num(srtt, -1.0, -1.0, MAX_S), num(rttvar, -1.0, -1.0, MAX_S)
    if srtt < 0 or rttvar < 0:
        return r, r / 2
    return (1 - ALPHA) * srtt + ALPHA * r, (1 - BETA) * rttvar + BETA * abs(srtt - r)


def rto(srtt, rttvar, lo, hi):
    lo = num(lo, 0.0, 0.0, MAX_S)
    hi = num(hi, MAX_S, lo, MAX_S)
    return min(hi, max(lo, num(srtt, 0.0, 0.0, MAX_S) + max(GRAIN, K * num(rttvar, 0.0, 0.0, MAX_S))))


def rto_backoff(cur, hi):
    """After a timeout the next wait doubles (Karn). A later answer resets it from the samples."""
    hi = num(hi, MAX_S, 0.0, MAX_S)
    return min(hi, num(cur, hi, 0.0, MAX_S) * 2)


# ---- 4. spread over sites ---------------------------------------------------------------

def entropy(counts):
    """Shannon entropy in bits. 0 = one site; log2(n) = n sites equally."""
    c = [num(x, 0.0, 0.0, 1e12) for x in (counts or [])]
    tot = sum(c)
    return 0.0 if tot <= 0 else max(0.0, -sum(x / tot * math.log2(x / tot) for x in c if x > 0))


def effective_sources(counts):
    """2^H: how many equally-sized sites the set is worth."""
    return 2 ** entropy(counts)


def diverse_count(keys, cap):
    """How many items remain if no site may give more than `cap`."""
    cap = int(num(cap, 1, 1, 1e6))
    return sum(min(cap, c) for c in Counter(map(str, keys or [])).values())


def diversify(items, key, cap, want):
    """First `want` items in order, at most `cap` per site; leftovers fill any gap."""
    cap, want = int(num(cap, 1, 1, 1e6)), int(num(want, 0, 0, 1e6))
    seen, head, rest = Counter(), [], []
    for it in items or []:
        k = str(key(it))
        if seen[k] < cap:
            seen[k] += 1
            head.append(it)
        else:
            rest.append(it)
    return (head + rest)[:want]


# ---- 5. relevance -----------------------------------------------------------------------

K1, B, AVGDL, MAXC = 1.2, 0.5, 1500.0, 30000
MIN_COV, MIN_SCORE = 0.5, 0.15
_TOK = re.compile(r"[a-z0-9]{3,}")


def stem(w):
    return w[:6]                                  # truncation stemmer: plural/verb forms meet


def stems(query):
    return frozenset(stem(w) for w in rank.words(str(query or "")))


def relevance(qstems, title, text):
    """-> (score, coverage). score = mean over query words of tf/(tf+k1), tf length-normalised."""
    if not qstems:
        return 1.0, 1.0
    toks = _TOK.findall(("%s %s" % (title or "", str(text or "")[:MAXC])).lower())
    cnt = Counter(stem(t) for t in toks)
    norm = (1 - B) + B * max(1, len(toks)) / AVGDL
    sat = [(cnt[s] / norm) / (cnt[s] / norm + K1) if cnt[s] else 0.0 for s in qstems]
    return sum(sat) / len(sat), sum(1 for x in sat if x > 0) / len(sat)


def on_topic(qsets, title, text):
    """True when the page answers at least one of the query word sets."""
    best = 0.0
    for q in qsets or []:
        score, cov = relevance(q, title, text)
        best = max(best, score if cov >= MIN_COV else 0.0)
    return best >= MIN_SCORE, best


# ---- 6. honest report -------------------------------------------------------------------

def _i(x):
    return int(num(x, 0, 0, 1e9))


def verdict(useful, want):
    return "DONE" if _i(useful) >= _i(want) else "SHORT %d/%d" % (_i(useful), _i(want))


def report(v, searches, searches_ok, opened, useful, want, off, sources, bits, secs, rounds):
    return ("%s | searches %d (%d answered) | opened %d | useful %d/%d | off-topic %d | "
            "sources %.1f (H=%.2f) | %.1fs | rounds %d"
            % (str(v)[:20], _i(searches), _i(searches_ok), _i(opened), _i(useful), _i(want), _i(off),
               num(sources, 0.0, 0.0, 1e9), num(bits, 0.0, 0.0, 1e3), num(secs, 0.0, 0.0, 1e9), _i(rounds)))


def next_hint(useful, want, queries):
    need = max(0, _i(want) - _i(useful))
    if need == 0:
        return ""
    q = str((queries or ["topic"])[0]).replace('"', "")[:80]
    return ("need %d more useful pages: run built-in web_search for 2 new angles on the topic, "
            "then ff get <urls> -q \"%s\" -p %d; repeat at most 3 times; "
            "if still short, say SHORT n/%d in the first line of the answer"
            % (need, q, need, _i(want)))
