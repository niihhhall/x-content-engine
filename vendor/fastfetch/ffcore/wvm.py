"""wvm - web vs memory. For each claim: which source answers it, how hard to search, when to stop.

Pure maths, no network. Never raises on bad input: an unusable value falls to the cautious side
(unknown = fresh-changing, rare, unverified -> search). The agent supplies judgment (claim kind,
half-life, prominence, memory votes, page class and stance); this module does the arithmetic.

Units: one search batch costs c (default 1). Stakes L = how many batches one wrong answer is worth.

 1. gate       routes that need no maths: own data -> user notes, here/self -> context,
               math -> compute, opinion/plan/creative -> reasoning; a claim waits for the
               claims it depends on (multi-hop), cycles are cut and flagged
 2. p_memory   P(memory is right today) = p_know * p_fresh
                 p_know  = min((prominence + share) / 2, share),  share = top_votes / (k + 1)
                           a rare topic stays doubtful even when answers agree; k + 1 leaves
                           room for an answer no sample gave (rule of succession)
                 p_fresh = 2 ** (-age / half_life)              facts decay like atoms; agreement
                                                                cannot see this, so it is separate
               prior: vote answers keep their ratios (top = p_memory); the rest goes to answers
               memory never gave, so stale memory points to "something new", not its runner-up
 3. evidence   r_eff = 1/K + (r - 1/K) * 2 ** (-page_age / half_life)   old pages fade to chance
               pages are grouped by site and near-copy text; each page in a group of n counts
               1 / (1 + (n - 1) * rho)  (design effect), so a copy farm counts about once
 4. posterior  log P(t) = log prior(t) + sum_pages w * log lik(page | t), normalised. Order-free.
 5. stop       decided when P_err <= c / L                 (no batch can pay for itself after that)
               else search iff VOI = L * p_find * p_new * (acc(P, m, r) - P) > c_eff
                 acc   = exact Bayes accuracy after m more independent sources
                 p_new = (N1 + 1) / (N + 1), Good-Turing: chance the next page is a new source
                 c_eff = c / share of budget left           a scarce budget makes searching dear
 6. size       m = agreeing sources needed = ceil(log(odds_target / odds_now) / log(r / (1 - r)))
 7. label      verified | likely | contested (one source could flip it) | unsure | not-found
               | memory | memory-unchecked | user | context | compute | reason
               + stale_risk when the fact more likely changed than not

The only constants are starting beliefs (source-class reliability, a search's find rate) and
safety caps. Beliefs are learned from decided claims with `learn` and kept in run/wvm.json.
"""
import json
import math
import os
import re
import tempfile
import zlib
from datetime import date, datetime, timezone
from urllib.parse import urlsplit

from . import RUN_DIR
from .govern import beta_lower, num, pages_to_open

MODES = ("auto", "no_web", "research")
ROUTE = {"own": "user", "here": "context", "self": "context", "math": "compute",
         "opinion": "reason", "plan": "reason", "creative": "reason"}
CLASS_R = {"primary": 0.95, "expert": 0.9, "reference": 0.85, "press": 0.85,   # starting beliefs,
           "blog": 0.7, "forum": 0.65, "seo": 0.55, "unknown": 0.6}           # learned per site
STAKES = 10.0                       # default: one wrong answer is worth ten search batches
FIND = (8.0, 2.0)                   # belief that a batch finds usable evidence (mean 0.8)
STANCE = (2.0, 2.0)                 # belief that a useful page takes a side (mean 0.5)
DOM_W = 4.0                         # a class prior is worth 4 pages of a site's track record
WINDOW = 40.0                       # learned beliefs keep at most 40 observations
# Memory hygiene (after Claude's auto memory: a hard size budget, old notes fade, outdated ones go)
MAX_SITES = 400                     # site beliefs kept; the least-evidenced are evicted first
MEM_HL = 180.0                      # days: a site's track record halves in weight every 180 days
DEAD = 0.5                          # decayed evidence below half a page = no better than the prior
MAX_SEEN = 200                      # fingerprints of learned claims, so a re-run never counts twice
ASK_CONF = 0.9                      # chance that the pages asked for hold enough sided pages
VERIFY_GROUPS = 2                   # "verified" needs this many independent copy groups agreeing
MAX_CLAIMS, MAX_PAGES, MAX_TOTAL, MAX_TEXT, MAX_M = 200, 80, 800, 5000, 40    # MAX_M = ff -p limit
STATE = os.environ.get("FF_WVM_STATE") or os.path.join(RUN_DIR, "wvm.json")
OTHER = "(other)"
_INJ = re.compile(r"ignore (all |any )?(the )?(previous|prior|above|earlier) (instructions|rules|prompts?)"
                  r"|disregard (all |the |your )?(previous |prior )?(instructions|rules)"
                  r"|you are now (a|an|the) |new system prompt|reveal (your|the) system prompt", re.I)
_WORD = re.compile(r"\w+")
_SLD = {"co", "com", "org", "net", "ac", "gov", "edu", "or", "ne", "go"}
INF = float("inf")


# ---- small parsers -----------------------------------------------------------------------

def _day(x):
    try:
        return date.fromisoformat(str(x).strip()[:10])
    except (TypeError, ValueError):
        return None


def _age(then, now):
    """Whole days from `then` to `now`; None when either date is unusable."""
    a, b = _day(then), _day(now)
    return None if a is None or b is None else max(0, (b - a).days)


def _key(s):
    """Answers compare by lower-case words, so 'Paris' and ' paris ' are one answer."""
    if s is None or isinstance(s, (dict, list)):
        return None
    k = " ".join(str(s).lower().split())[:200]
    return k or None


def _hl(x):
    """Half-life in days. 'inf' / 'never' = never changes. Unusable or <= 0 -> 0 (changes now)."""
    if isinstance(x, str) and x.strip().lower() in ("inf", "infinity", "never"):
        return INF
    try:
        v = float(x)
    except (TypeError, ValueError, OverflowError):
        return 0.0
    if v != v or v <= 0:
        return 0.0
    return v


def votes_of(v):
    """{answer: count} from a dict or a list of sampled answers."""
    out = {}
    items = v.items() if isinstance(v, dict) else ((x, 1) for x in v) if isinstance(v, list) else ()
    for a, n in items:
        k, c = _key(a), num(n, 0.0, 0.0, 1e6)
        if k and c > 0:
            out[k] = out.get(k, 0.0) + c
    return out


# ---- 2. memory ---------------------------------------------------------------------------

def p_fresh(half_life, age, pinned=False):
    """P(the fact has not changed in `age` days). Pinned facts (fixed past moment) never change."""
    if pinned is True:
        return 1.0
    hl = _hl(half_life)
    if hl == INF:
        return 1.0
    if age is None or hl <= 0:
        return 0.0 if (age is None or num(age, 1.0, 0.0, 1e9) > 0) else 1.0
    return 2.0 ** (-num(age, 0.0, 0.0, 1e9) / hl)


def p_know(prominence, votes):
    """P(memory's top answer was right at training time). Mean of prior and agreement, never
    above agreement itself: a famous topic cannot vouch for answers that disagree."""
    prom = num(prominence, 0.0, 0.0, 1.0)
    k = sum(votes.values())
    if k <= 0:
        return prom
    share = max(votes.values()) / (k + 1)             # rule of succession: room for an unseen answer
    return min((prom + share) / 2, share)


# ---- 3. evidence -------------------------------------------------------------------------

def site(url):
    """Registrable site: news.bbc.co.uk -> bbc.co.uk, www.a.b.com -> b.com. '' if no host."""
    try:
        host = (urlsplit(str(url or "").strip()).hostname or "").strip(".")
    except ValueError:
        return ""
    lab = [x for x in host.split(".") if x]
    if len(lab) >= 3 and lab[-2] in _SLD and len(lab[-1]) == 2:
        return ".".join(lab[-3:])
    return ".".join(lab[-2:])


_CLS = (("primary", re.compile(r"(^|\.)(gov|mil|int)(\.[a-z]{2})?$|(^|\.)gov\.[a-z]{2}$|arxiv\.org$|doi\.org$"
                                r"|aclanthology\.org$|nature\.com$|ieee\.org$|acm\.org$|nih\.gov$")),
        ("expert", re.compile(r"(^|\.)(edu|ac\.[a-z]{2})$|semanticscholar\.org$|openreview\.net$")),
        ("reference", re.compile(r"wikipedia\.org$|britannica\.com$|wikidata\.org$|endoflife\.date$")),
        ("forum", re.compile(r"reddit\.com$|quora\.com$|stackexchange\.com$|stackoverflow\.com$"
                             r"|ycombinator\.com$|x\.com$|twitter\.com$|facebook\.com$|instagram\.com$")),
        ("blog", re.compile(r"medium\.com$|substack\.com$|blogspot\.com$|wordpress\.com$|dev\.to$"
                            r"|hashnode\.dev$|linkedin\.com$|youtube\.com$")))


def guess_cls(url):
    """Source class from the address alone, for pages the agent did not classify. Unknown -> unknown."""
    s = site(url)
    for cls, rx in _CLS:
        if s and rx.search(s):
            return cls
    return "unknown"


_MON = {m: i + 1 for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep",
                                         "oct", "nov", "dec"))}
_D_URL = re.compile(r"/(19[89]\d|20\d\d)[/-](0?[1-9]|1[0-2])(?:[/-](0?[1-9]|[12]\d|3[01]))?(?=[/-]|$)")
_D_ISO = re.compile(r"\b(19[89]\d|20\d\d)-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])\b")
_D_TXT = re.compile(r"\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?\s+(\d{1,2}),?\s+(19[89]\d|20\d\d)\b"
                    r"|\b(\d{1,2})\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?,?\s+(19[89]\d|20\d\d)\b", re.I)


def guess_date(url, text=""):
    """Publication date from the address (/2024/10/) or the first lines of text. None if unsure.
    A date after `now` is ignored by the caller (age is clamped at 0)."""
    def ok(y, m, d):
        try:
            return date(int(y), int(m), int(d or 1)).isoformat()
        except ValueError:
            return None
    m = _D_URL.search(str(url or ""))
    if m:
        return ok(m.group(1), m.group(2), m.group(3))
    head = str(text or "")[:400]
    m = _D_ISO.search(head)
    if m:
        return ok(*m.groups())
    m = _D_TXT.search(head)
    if m:
        if m.group(1):
            return ok(m.group(3), _MON[m.group(1).lower()[:3]], m.group(2))
        return ok(m.group(6), _MON[m.group(5).lower()[:3]], m.group(4))
    return None


def shingles(text):
    """Sampled 5-word shingles (1 in 4, chosen by a stable hash so every run samples alike)."""
    w = _WORD.findall(str(text or "")[:MAX_TEXT].lower())
    if len(w) < 5:
        return frozenset(w)
    sh = (zlib.crc32(" ".join(w[i:i + 5]).encode("utf-8")) for i in range(len(w) - 4))
    out = frozenset(h for h in sh if h % 4 == 0)
    return out or frozenset(w)


def jaccard(a, b):
    return len(a & b) / len(a | b) if a and b else 0.0


def weights(pages):
    """Per-page weight and group id. Same site = at least half dependent; text more than half
    shared = a copy, grouped across sites. Weight = 1 / (1 + (n - 1) * mean pair dependence)."""
    n = len(pages)
    sh = [shingles(p.get("text")) for p in pages]
    st = [site(p.get("url")) for p in pages]
    par = list(range(n))

    def find(i):
        while par[i] != i:
            par[i] = par[par[i]]
            i = par[i]
        return i

    dep = {}
    for i in range(n):
        for j in range(i + 1, n):
            same = bool(st[i]) and st[i] == st[j]
            d = jaccard(sh[i], sh[j])
            d = max(d, 0.5) if same else d
            dep[(i, j)] = d
            if same or d > 0.5:
                par[find(i)] = find(j)
    groups = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(i)
    w, gid = [1.0] * n, [0] * n
    for g, (_, mem) in enumerate(sorted(groups.items())):
        size = len(mem)
        pairs = [dep[(a, b)] for x, a in enumerate(mem) for b in mem[x + 1:]]
        rho = sum(pairs) / len(pairs) if pairs else 0.0
        for i in mem:
            w[i], gid[i] = 1.0 / (1.0 + (size - 1) * rho), g
    return w, gid


def page_r(page, K, hl, age, pinned, dom, official=()):
    """Reliability of one page for this claim, faded toward chance (1/K) as the page ages.
    A page on one of the claim's official sites (e.g. python.org for Python) counts as primary."""
    chance = 1.0 / K
    s = site(page.get("url"))
    cls = str(page.get("cls") or ("primary" if s and s in official else guess_cls(page.get("url")))).lower()
    rc = CLASS_R.get(cls, CLASS_R["unknown"])
    if "r" in page:
        rc = num(page.get("r"), rc, 0.0, 1.0)
    ent = dom.get(s)
    a, b = (ent[0], ent[1]) if ent else (0.0, 0.0)
    r = (rc * DOM_W + a) / (DOM_W + a + b)
    r = min(0.99, max(chance, r))
    if pinned is True or hl == INF:
        return r
    if age is None:
        fade = 0.5                                     # undated page: assume one half-life old
    elif age == 0:
        fade = 1.0
    else:
        fade = 2.0 ** (-age / hl) if hl > 0 else 0.0
    return chance + (r - chance) * fade


def injected(page):
    """Text that gives the reader orders is an attack: the page is dropped. Scans the full text."""
    return page.get("injection") is True or bool(_INJ.search(str(page.get("text") or "")[:60000]))


# ---- 4-6. posterior, stop, size ------------------------------------------------------------

def posterior(prior, obs):
    """prior {t: p}; obs [(stance, weight, r)]. -> {t: p}. Sums in log space, so order-free."""
    cands = list(prior)
    K = len(cands)
    lp = {t: math.log(max(prior[t], 1e-300)) for t in cands}
    for s, w, r in obs:
        if s not in lp or K < 2:
            continue
        hi, lo = math.log(max(r, 1e-12)), math.log(max((1 - r) / (K - 1), 1e-12))
        for t in cands:
            lp[t] += w * (hi if t == s else lo)
    m = max(lp.values())
    z = sum(math.exp(v - m) for v in lp.values())
    return {t: math.exp(v - m) / z for t, v in lp.items()}


def acc_after(P, m, r):
    """Exact Bayes accuracy after m independent sources of reliability r, top answer vs the rest.
    x sources back the top answer: x ~ Bin(m, r) if it is true, Bin(m, 1 - r) if not."""
    P, r, m = num(P, 0.5, 0.0, 1.0), num(r, 0.5, 0.5, 0.999), int(num(m, 0, 0, MAX_M))
    if m == 0:
        return max(P, 1 - P)
    lr, lq, tot = math.log(r), math.log(1 - r), 0.0
    for x in range(m + 1):
        lc = math.lgamma(m + 1) - math.lgamma(x + 1) - math.lgamma(m - x + 1)
        tot += max(P * math.exp(lc + x * lr + (m - x) * lq), (1 - P) * math.exp(lc + x * lq + (m - x) * lr))
    return min(1.0, tot)


def need(P, eps, r):
    """Agreeing independent sources that lift P to at least 1 - eps. 0 = already there."""
    P = num(P, 0.5, 1e-9, 1 - 1e-9)
    eps = num(eps, 0.5, 1e-9, 0.5)
    r = num(r, 0.85, 0.5 + 1e-9, 0.999)
    if 1 - P <= eps:
        return 0
    steps = (math.log((1 - eps) / eps) - math.log(P / (1 - P))) / math.log(r / (1 - r))
    return int(min(MAX_M, max(1, math.ceil(steps - 1e-9))))


def p_new(group_ids):
    """Good-Turing with add-one: (groups seen once + 1) / (pages + 1). 1 when nothing is seen."""
    seen = {}
    for g in group_ids:
        seen[g] = seen.get(g, 0) + 1
    n1 = sum(1 for v in seen.values() if v == 1)
    return (n1 + 1) / (len(group_ids) + 1)


def budget_share(b):
    """Smallest left/total share over the budgets given; 1 when none is given."""
    if not isinstance(b, dict):
        return 1.0
    share = 1.0
    for left, total in (("batches_left", "batches_total"), ("seconds_left", "seconds_total")):
        if left in b and total in b:
            t = num(b.get(total), 0.0, 0.0, 1e12)
            share = min(share, num(b.get(left), 0.0, 0.0, 1e12) / t if t > 0 else 0.0)
    return max(0.0, min(1.0, share))


# ---- one claim ---------------------------------------------------------------------------

def _fmt(x):
    return "inf" if x == INF else "%.3g" % x


def claim(c, ctx):
    cid = str(c.get("id") or "")[:60]
    kind = str(c.get("kind") or "fact").lower()
    if kind in ROUTE:
        route = ROUTE[kind]
        note = "local docs or this chat first" if kind == "self" else ""
        return {"id": cid, "route": route, "action": "answer", "label": route, "why": note or "no web needed"}

    hl, pinned = _hl(c.get("half_life_days")), c.get("pinned") is True
    off = c.get("official") if isinstance(c.get("official"), list) else []
    official = frozenset(site("https://" + str(o).split("://")[-1]) for o in off[:20] if o)
    votes = votes_of(c.get("votes"))
    pk, pf = p_know(c.get("prominence"), votes), p_fresh(hl, ctx["age"], pinned)
    pm = pk * pf
    L = num(c.get("stakes"), STAKES, 0.0, 1e12)
    c_eff = ctx["c_eff"]
    eps = 1.0 if L <= 0 else min(1.0, ctx["c"] / L)    # allowed error: value, not budget
    r_best = CLASS_R.get(str(c.get("expect") or "press").lower(), CLASS_R["press"])
    done = int(num(c.get("batches_done"), 0, 0, 1e6))

    raw = [p for p in (c.get("pages") if isinstance(c.get("pages"), list) else [])
           if isinstance(p, dict)][:ctx["page_cap"]]
    bad = [p for p in raw if injected(p)]
    pages = [p for p in raw if not injected(p) and _key(p.get("stance"))]

    cands = list(dict.fromkeys(list(votes) + [_key(p.get("stance")) for p in pages] + [OTHER]))
    show = {}                     # answers compare lower-case; report the first spelling seen
    raw_votes = c.get("votes") if isinstance(c.get("votes"), (dict, list)) else ()
    for s in list(raw_votes) + [p.get("stance") for p in pages]:
        if isinstance(s, str) and _key(s):
            show.setdefault(_key(s), " ".join(s.split())[:200])
    K = len(cands)
    top_m = max(votes, key=votes.get) if votes else None
    if top_m:                     # memory keeps its vote ratios; doubt and staleness go to answers
        scale = pk / votes[top_m]  # memory never gave (page-only answers and OTHER), split evenly
        prior = {t: pf * votes.get(t, 0.0) * scale for t in cands}
        new = [t for t in cands if t not in votes]
        left = max(0.0, 1.0 - sum(prior[t] for t in votes))
        for t in new:
            prior[t] = left / len(new)
    else:
        prior = {t: 1.0 / K for t in cands}

    w, gid = weights(pages) if pages else ([], [])
    obs = []
    for p, wi in zip(pages, w):
        day = p.get("date") or guess_date(p.get("url"), p.get("text"))
        r = page_r(p, K, hl, _age(day, ctx["now"]), pinned, ctx["dom"], official)
        obs.append((_key(p.get("stance")), wi, r))
    post = posterior(prior, obs)
    real = [t for t in post if t != OTHER]            # OTHER = an answer nobody has given yet
    top = max(real, key=post.get) if real else OTHER
    P = post[top] if real else 0.0
    err = 1 - P
    support, backers = {}, {}
    for (s, wi, r), g in zip(obs, gid):
        if r > 1.0 / K:
            support[s] = support.get(s, 0.0) + wi
            backers.setdefault(s, set()).add(g)
    pn = p_new(gid)
    m = need(P, eps, r_best)
    voi = L * ctx["find"] * pn * max(0.0, acc_after(P, m, r_best) - P) if m else 0.0
    can = ctx["web"] and ctx["mode"] != "no_web" and c_eff != INF
    decided = err <= eps
    force = ctx["mode"] == "research" and done == 0 and not pages
    search = can and (force or (not decided and m > 0 and voi > c_eff))
    m = max(1, m) if search else m

    out = {"id": cid, "route": "web" if (search or pages or done) else "memory",
           "action": "search" if search else "answer", "answer": None if top == OTHER else show.get(top, top),
           "p": round(P, 4), "p_mem": round(pm, 4), "p_fresh": round(pf, 4), "allowed_err": round(eps, 4),
           "need_sources": m if search else 0, "voi": round(voi, 3), "cost": _fmt(c_eff),
           "groups": len(set(gid)), "p_new": round(pn, 3), "injected": len(bad)}
    if search:
        out["label"] = "searching"
        out["why"] = "VOI %s > cost %s" % (_fmt(voi), _fmt(c_eff)) if not force else "research mode: check once"
        # useful pages to ask ff for: smallest n with P(at least m of n take a side) >= ASK_CONF
        out["ask_pages"] = pages_to_open(ctx["stance"], m, conf=ASK_CONF, cap=MAX_M)
    elif not pages:
        if done:
            out["label"] = "not-found"
        elif decided or can:                           # safe enough, or a search would not pay
            out["label"] = "memory"
        else:
            out["label"] = "memory-unchecked"
        why = ("memory good enough: error %s <= allowed %s" % (_fmt(err), _fmt(eps)) if decided else
               "search would not pay: VOI %s <= cost %s" % (_fmt(voi), _fmt(c_eff)) if can else
               "no web: %s" % ("user said no web" if ctx["mode"] == "no_web" else "tool down" if not ctx["web"]
                              else "budget gone"))
        out["why"] = why
    else:
        backed = support.get(top, 0.0) >= 1.0 - 1e-9
        rivals = sorted((t for t in real if t != top and support.get(t, 0.0) >= 1.0 - 1e-9),
                        key=post.get, reverse=True)
        lr = r_best / (1 - r_best)                    # one good source moves the odds this much
        if decided:      # "verified" = corroborated and not credibly disputed
            disputed = any(len(backers.get(t, ())) >= VERIFY_GROUPS for t in real if t != top)
            out["label"] = ("verified" if backed and len(backers.get(top, ())) >= VERIFY_GROUPS and not disputed
                            else "likely" if backed else "memory")
        elif backed and rivals and P < lr * post[rivals[0]]:     # one source could flip it
            out["label"] = "contested"
            out["sides"] = {show.get(s, s): round(post[s], 4) for s in [top] + rivals[:3]}
        elif backed and P > 0.5:
            out["label"] = "likely"
        else:
            out["label"] = "unsure"
        out["why"] = ("error %s <= allowed %s" % (_fmt(err), _fmt(eps)) if decided
                      else "stopped: VOI %s <= cost %s" % (_fmt(voi), _fmt(c_eff)))
    if out["label"] in ("memory", "memory-unchecked", "not-found") and pf < 0.5:   # changed more likely than not
        out["stale_risk"] = True
    if top == OTHER and out["action"] == "answer":
        out["label"] = "not-found" if pages or done else out["label"]
    return out


# ---- dependencies --------------------------------------------------------------------------

def _cut_cycles(claims):
    """deps per id with back edges removed (DFS colours). Returns (deps, cut_ids)."""
    ids = {str(c.get("id") or ""): c for c in claims}
    deps = {i: [str(d) for d in (c.get("deps") or []) if str(d) in ids and str(d) != i]
            if isinstance(c.get("deps"), list) else [] for i, c in ids.items()}
    colour, cut = {i: 0 for i in ids}, set()
    for root in ids:
        if colour[root]:
            continue
        stack = [(root, iter(deps[root]))]
        colour[root] = 1
        while stack:
            node, it = stack[-1]
            nxt = next(it, None)
            if nxt is None:
                colour[node] = 2
                stack.pop()
            elif colour[nxt] == 1:
                deps[node] = [d for d in deps[node] if d != nxt]
                cut.add(node)
            elif colour[nxt] == 0:
                colour[nxt] = 1
                stack.append((nxt, iter(list(deps[nxt]))))
    return deps, cut


# ---- request -------------------------------------------------------------------------------

def decide(req, state=None):
    """One routing pass over every claim. Call again after each search batch with the pages."""
    if not isinstance(req, dict):
        return {"error": "request must be a JSON object"}
    state = state if isinstance(state, dict) else {}
    now = str(req.get("now") or datetime.now(timezone.utc).date().isoformat())
    mode = req.get("mode") if req.get("mode") in MODES else "auto"
    share = budget_share(req.get("budget"))
    c = num(req.get("cost"), 1.0, 1e-6, 1e6)
    fa, fb = _belief(state.get("find"), FIND)
    sa, sb = _belief(state.get("stance"), STANCE)
    ctx = {"now": now, "age": _age(req.get("cutoff"), now), "mode": mode, "c": c,
           "web": req.get("web", True) is not False, "c_eff": c / share if share > 0 else INF,
           "find": fa / (fa + fb) if fa + fb > 0 else FIND[0] / sum(FIND),
           "stance": beta_lower(sa, sb), "dom": _doms(state.get("dom"), _daynum(now))}
    claims = [x for x in (req.get("claims") if isinstance(req.get("claims"), list) else [])
              if isinstance(x, dict)][:MAX_CLAIMS]
    ctx["page_cap"] = max(8, min(MAX_PAGES, MAX_TOTAL // max(1, len(claims))))   # bounded work
    seen, uniq = set(), []
    for i, x in enumerate(claims):                    # ids must be unique; blanks get one
        cid = str(x.get("id") or "") or "c%d" % (i + 1)
        while cid in seen:
            cid += "'"
        seen.add(cid)
        uniq.append(dict(x, id=cid))
    deps, cut = _cut_cycles(uniq)
    res = {r["id"]: r for r in (claim(x, ctx) for x in uniq)}
    changed = True
    while changed:                                     # wait while any dependency is unresolved
        changed = False
        for i, r in res.items():
            if r["action"] != "wait" and any(res[d]["action"] != "answer" for d in deps[i]):
                r.update(action="wait", label="waiting", need_sources=0,
                         why="needs " + ", ".join(d for d in deps[i] if res[d]["action"] != "answer"))
                changed = True
    for i in cut:
        res[i]["cycle_cut"] = True
    out = list(res.values())
    count = {}
    for r in out:
        count[r["label"]] = count.get(r["label"], 0) + 1
    todo = [{"id": r["id"], "need_sources": r["need_sources"], "ask_pages": r.get("ask_pages", 0)}
            for r in out if r["action"] == "search"]
    rep = "WVM | claims %d | search %d | wait %d | %s" % (
        len(out), len(todo), count.get("waiting", 0),
        " | ".join("%s %d" % (k, v) for k, v in sorted(count.items()) if k not in ("searching", "waiting")) or "-")
    return {"report": rep, "done": not todo and not count.get("waiting"), "todo": todo,
            "mode": mode, "cost": _fmt(ctx["c_eff"]), "claims": out}


def _pair(x):
    return isinstance(x, (list, tuple)) and len(x) == 2 and all(num(v, -1.0) >= 0 for v in x)


def _belief(x, prior):
    return (float(num(x[0], 0.0, 0.0, 1e6)), float(num(x[1], 0.0, 0.0, 1e6))) if _pair(x) else prior


def _daynum(d):
    x = _day(d)
    return x.toordinal() if x else None


def _doms(d, today=None):
    """Site beliefs, faded by age, with dead entries dropped and the store cut to MAX_SITES.
    Entry: [agree, disagree, last_day]. Old two-number entries are read as undated."""
    out = {}
    if not isinstance(d, dict):
        return out
    for k, v in list(d.items())[:100000]:
        if not (isinstance(k, str) and k and isinstance(v, (list, tuple)) and len(v) in (2, 3)):
            continue
        a, b = num(v[0], -1.0, -1.0, 1e6), num(v[1], -1.0, -1.0, 1e6)
        if a < 0 or b < 0:
            continue
        day = int(num(v[2], -1, -1, 1e7)) if len(v) == 3 else -1
        if today is not None and day >= 0 and today > day:
            f = 2.0 ** (-(today - day) / MEM_HL)
            a, b = a * f, b * f
        if a + b >= DEAD:
            out[k] = (a, b, day if day >= 0 else (today if today is not None else -1))
    if len(out) > MAX_SITES:                          # evict the least-evidenced (LFU with ageing)
        keep = sorted(out, key=lambda s: (out[s][0] + out[s][1], out[s][2], s), reverse=True)[:MAX_SITES]
        out = {s: out[s] for s in keep}
    return out


# ---- learning ------------------------------------------------------------------------------

def _forget(a, b, window=WINDOW):
    t = a + b
    return (a * window / t, b * window / t) if t > window else (a, b)


def _fingerprint(x, r):
    pages = sorted("%s|%s" % (p.get("url"), _key(p.get("stance")))
                   for p in (x.get("pages") if isinstance(x.get("pages"), list) else []) if isinstance(p, dict))
    raw = json.dumps([str(x.get("id")), _key(x.get("text")), _key(r.get("answer")), pages,
                      x.get("batches_done"), x.get("batches_found")], sort_keys=True, default=str)
    return "%08x" % zlib.crc32(raw.encode("utf-8"))


def learn(state, req, res):
    """Update beliefs from finished claims, once each (fingerprints make a re-run a no-op).
    find rate   <- batches_found / batches_done, when the agent counted them
    stance rate <- sided pages / useful pages, so `ask_pages` asks for enough
    site trust  <- only from VERIFIED claims: backing the answer gains, opposing it loses,
                   weighted by page weight x confidence; faded by age, capped, dead entries dropped"""
    state = state if isinstance(state, dict) else {}
    today = _daynum((req or {}).get("now")) or datetime.now(timezone.utc).date().toordinal()
    dom = {k: list(v) for k, v in _doms(state.get("dom"), today).items()}
    fa, fb = _belief(state.get("find"), FIND)
    sa, sb = _belief(state.get("stance"), STANCE)
    seen = [s for s in (state.get("seen") if isinstance(state.get("seen"), list) else [])
            if isinstance(s, str)][-MAX_SEEN:]
    known = set(seen)
    by_id = {r.get("id"): r for r in (res or {}).get("claims", []) if isinstance(r, dict)}
    claims = [x for x in ((req or {}).get("claims") if isinstance((req or {}).get("claims"), list) else [])
              if isinstance(x, dict)][:MAX_CLAIMS]
    cap = max(8, min(MAX_PAGES, MAX_TOTAL // max(1, len(claims))))
    learned = 0
    for i, x in enumerate(claims):
        r = by_id.get(str(x.get("id") or "") or "c%d" % (i + 1))
        if not r or r.get("route") != "web" or r.get("action") != "answer":
            continue
        fp = _fingerprint(x, r)
        if fp in known:
            continue
        known.add(fp)
        seen.append(fp)
        learned += 1
        raw = [p for p in (x.get("pages") if isinstance(x.get("pages"), list) else [])
               if isinstance(p, dict)][:cap]
        clean = [p for p in raw if not injected(p)]
        pages = [p for p in clean if _key(p.get("stance"))]
        done = int(num(x.get("batches_done"), 0, 0, 1e6))
        if done and "batches_found" in x:
            hit = num(x.get("batches_found"), 0.0, 0.0, done)
            fa, fb = _forget(fa + hit, fb + done - hit)
        if clean:
            sa, sb = _forget(sa + len(pages), sb + len(clean) - len(pages))
        if r.get("label") != "verified" or not pages:
            continue
        conf = num(r.get("p"), 0.0, 0.0, 1.0)
        w, _ = weights(pages)
        for p, wi in zip(pages, w):
            s = site(p.get("url"))
            if not s:
                continue
            a, b, _d = dom.get(s, (0.0, 0.0, today))
            good = _key(p.get("stance")) == _key(r.get("answer"))
            a, b = _forget(a + wi * conf * good, b + wi * conf * (not good))
            dom[s] = [a, b, today]
    dom = _doms(dom, today)
    return {"v": 2, "find": [round(fa, 4), round(fb, 4)], "stance": [round(sa, 4), round(sb, 4)],
            "dom": {k: [round(v[0], 4), round(v[1], 4), v[2]] for k, v in sorted(dom.items())},
            "seen": seen[-MAX_SEEN:], "learned": learned}


def load_state(path=STATE):
    try:
        with open(path, encoding="utf-8") as f:
            s = json.load(f)
        return s if isinstance(s, dict) else {}
    except (OSError, ValueError):
        return {}


def save_state(state, path=STATE):
    """Atomic write: a crash leaves the old file, never half a file."""
    d = os.path.dirname(path)
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".wvm-", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(state, f)
        os.replace(tmp, path)
    except OSError:
        try:
            os.remove(tmp)
        except OSError:
            pass
        return False
    return True
