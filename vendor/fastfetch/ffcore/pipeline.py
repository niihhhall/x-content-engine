"""pipeline - search + fetch, streamed, with a time budget and an automatic fill. Never raises.

Plan of one research call (all numbers come from ffcore.govern):
 1. size    : open n pages, n = smallest count that gives `pages` useful ones with 99.5 %
              certainty, using a cautious learned useful-page rate p (Beta belief in plan)
 2. race    : searches run in parallel; every result list starts downloads at once;
              stop as soon as `pages` useful pages from enough different sites are in
 3. judge   : a page is useful only if it downloaded AND talks about the query words
              (govern.on_topic); off-topic pages are counted, not returned
 4. fill    : still short at the budget -> up to 2 more rounds inside a hard cap: count the
              pages still in flight as expected hits, open only what is missing (queued
              URLs first, then a retry / page-2 / keyword-core search)
 5. report  : one honest verdict (DONE or SHORT n/N) + the counts, and what to do next
Late pages finish in the background and fill the cache when running in the warm server.
"""
import re
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, FIRST_COMPLETED, wait
from urllib.parse import urlparse

from . import cache, govern, plan, rank, route, search
from .pick import pick

POOL = ThreadPoolExecutor(max_workers=72, thread_name_prefix="ff")
CONF, MAX_OPEN, FILL_S, MAX_ROUNDS, REFILL_WAIT, GRACE = 0.995, 80, 10.0, 3, 3.0, 0.5
_BINARY = re.compile(r"\.(pdf|zip|gz|rar|7z|exe|dmg|pptx?|docx?|xlsx?|mp[34]|mov|avi|png|jpe?g|gif|webp)$", re.I)


def host(u):
    h = (urlparse(u).hostname or "").lower()
    return h[4:] if h.startswith("www.") else h


def _fetchable(u):
    """False for files we cannot read as text (opening them only wastes a slot)."""
    return not _BINARY.search(urlparse(u).path)


def _shape(rec, terms, chars):
    out = {"url": rec["url"], "ok": rec["ok"], "via": rec.get("via", ""), "title": rec.get("title", ""),
           "ms": rec.get("ms")}
    if rec["ok"]:
        out["chars_total"] = len(rec.get("text", ""))
        out["text"] = pick(rec.get("text", ""), terms, chars)
    else:
        out["error"] = rec.get("error", "failed")
    return out


def get(urls, mode="quick", budget=0, terms=None, chars=1500, query="", pages=0):
    """Download pages. With `query`, each page is also judged on-topic; with `pages`, a verdict."""
    t0 = time.monotonic()
    end = t0 + (budget or (8.0 if mode == "quick" else 30.0))
    urls = list(dict.fromkeys(u.strip() for u in urls if u and u.strip()))[:60]
    futs = {POOL.submit(route.fetch, u, mode, end): u for u in urls}
    done, _ = wait(futs, timeout=max(0.05, end - time.monotonic()))
    qsets = [s for s in [govern.stems(search.plain(query))] if s]
    res, off = [], 0
    for f in futs:
        if f not in done:
            res.append({"url": futs[f], "ok": False, "error": "over budget"})
            continue
        try:
            rec = f.result()
            r = _shape(rec, terms, chars)
            if rec["ok"] and qsets:
                r["on_topic"], score = govern.on_topic(qsets, rec.get("title"), rec.get("text"))
                r["score"] = round(score, 3)
                off += not r["on_topic"]
            res.append(r)
        except Exception as e:
            res.append({"url": futs[f], "ok": False, "error": type(e).__name__})
    useful = sum(1 for r in res if r["ok"] and r.get("on_topic", True))
    out = {"untrusted_page_text": True, "ms": int((time.monotonic() - t0) * 1000),
           "ok": sum(r["ok"] for r in res), "of": len(res), "useful": useful, "off_topic": off,
           "results": res}
    if pages:
        out["verdict"] = govern.verdict(useful, pages)
        out["report"] = "%s | opened %d | useful %d/%d | off-topic %d | %.1fs" % (
            out["verdict"], len(res), useful, pages, off, out["ms"] / 1000)
    return out


class _Run:
    """State of one research call. Each method moves the useful count forward."""

    def __init__(self, queries, pages, mode, hard_end, qsets, per_query, grace_at):
        self.queries, self.pages, self.mode, self.hard_end = queries, pages, mode, hard_end
        self.qsets, self.per_query, self.grace_at = qsets, per_query, grace_at
        self.cap_site = max(2, -(-pages // 10))                # at most 1/10 of the pages per site (2 of 20)
        self.a, self.b = plan.hit()                            # belief: share of opened pages that are useful
        self.seen_sf = (0, 0)                                  # outcomes already folded into the belief
        self.lock = threading.Lock()
        self.lists, self.queued = [], set()                    # result lists in arrival order
        self.pending, self.good, self.off, self.bad = set(), [], [], []
        self.searches, self.jobs_done, self.first_search_ms = [], set(), None
        self.limit = 0                                         # pages that may be opened so far (grows per round)
        self.ceiling = max(8, min(MAX_OPEN, 4 * pages))        # absolute traffic ceiling for the whole call

    def p_lo(self):
        return govern.beta_lower(self.a, self.b)

    def open_count(self, need):
        need = max(1, need)
        return govern.pages_to_open(self.p_lo(), need, CONF, min(MAX_OPEN, 4 * need))

    def have(self):
        with self.lock:
            return govern.diverse_count([host(g["url"]) for g in self.good], self.cap_site)

    def enough(self):
        """Enough pages? Spread over sites is wanted first; after the grace time, a plain count is enough."""
        with self.lock:
            raw = len(self.good)
        return self.have() >= self.pages or (raw >= self.pages and time.monotonic() >= self.grace_at)

    def learn(self):
        """Fold the outcomes seen since the last call into the belief about p."""
        with self.lock:
            s, f = len(self.good), len(self.off) + len(self.bad)
        self.a, self.b = govern.beta_update(self.a, self.b, s - self.seen_sf[0], f - self.seen_sf[1])
        self.seen_sf = (s, f)

    def launch(self, urls):
        """Start downloads, never past `self.limit` pages opened in total (a hard traffic ceiling)."""
        for u in urls:
            if len(self.queued) >= self.limit:
                return
            if u not in self.queued and _fetchable(u):
                self.queued.add(u)
                self.pending.add(POOL.submit(route.fetch, u, self.mode, self.hard_end))

    def next_urls(self, n):
        """Not-yet-opened URLs: best rank of every list first, so every query is covered early.
        A site already opened `2 x cap_site` times goes to the back (kind to sites, better spread),
        but is still used when nothing else is left, so a thin web loses nothing."""
        if n <= 0:
            return []
        per_host = Counter(host(u) for u in self.queued)
        front, back, seen = [], [], set()
        for i in range(max((len(x) for x in self.lists), default=0)):
            for lst in self.lists:
                u = lst[i]["url"] if i < len(lst) else ""
                if not u or u in self.queued or u in seen or not _fetchable(u):
                    continue
                seen.add(u)
                h = host(u)
                if per_host[h] < 2 * self.cap_site:
                    per_host[h] += 1
                    front.append(u)
                else:
                    back.append(u)
            if len(front) >= n:
                break
        return (front + back)[:n]

    def collect(self, until):
        """Wait for pages until enough useful, diverse ones are in, or time is up."""
        while self.pending and time.monotonic() < until and not self.enough():
            d, self.pending = wait(self.pending, timeout=max(0.05, until - time.monotonic()),
                                   return_when=FIRST_COMPLETED)
            for f in d:
                try:
                    rec = f.result()
                except Exception as e:
                    rec = {"url": "?", "ok": False, "error": type(e).__name__}
                with self.lock:
                    if not rec["ok"]:
                        self.bad.append(rec)
                    elif self.qsets and not govern.on_topic(self.qsets, rec.get("title"), rec.get("text"))[0]:
                        self.off.append(rec)
                    else:
                        self.good.append(rec)

    def ask(self, jobs, until, t0, share=0):
        """Run (query, offset) searches in parallel; each landed list starts `share` downloads at once.
        Returns how many searches were still running at `until`."""
        jobs = [j for j in jobs if j not in self.jobs_done]
        self.jobs_done.update(jobs)
        pend = {POOL.submit(search.search, q, self.per_query, first) for q, first in jobs}
        while pend and time.monotonic() < until:
            d, pend = wait(pend, timeout=max(0.05, until - time.monotonic()), return_when=FIRST_COMPLETED)
            for f in d:
                try:
                    s = f.result()
                except Exception as e:
                    s = {"query": "?", "results": [], "error": type(e).__name__}
                self.searches.append(s)
                if s["results"]:
                    self.lists.append(s["results"])
                    if self.first_search_ms is None:
                        self.first_search_ms = int((time.monotonic() - t0) * 1000)
                    if share:
                        self.launch([r["url"] for r in s["results"][:share]])
        return len(pend)


def _core(query):
    """Content words of a query, in order: a second angle for a refill search."""
    q = search.plain(query)
    return " ".join(sorted(rank.words(q), key=q.lower().find)[:5])


def research(queries, pages=20, mode="quick", budget=0, terms=None, chars=600, per_query=12):
    t0 = time.monotonic()
    budget = budget or (3.0 if mode == "quick" else 30.0)
    soft_end = t0 + budget
    hard_end = t0 + min(2 * budget, budget + FILL_S)            # fill may at most double the time
    queries = [q for q in dict.fromkeys(q.strip() for q in queries if q and q.strip())][:10]
    terms = terms or []
    cache.sweep()

    run = _Run(queries, pages, mode, hard_end, [s for s in (govern.stems(search.plain(q)) for q in queries) if s],
               per_query, t0 + GRACE * budget)
    first_open = min(run.ceiling, run.open_count(pages))
    run.limit = first_open
    jobs = [(q, 0) for q in queries]
    if len(queries) <= 3 and len(queries) * 10 < first_open:     # few queries: also page 2
        jobs += [(q, 10) for q in queries]
    late = run.ask(jobs, soft_end, t0, share=max(2, first_open // max(1, len(jobs))))
    run.launch(run.next_urls(first_open - len(run.queued)))
    search_ms = int((time.monotonic() - t0) * 1000)
    run.collect(soft_end)

    rounds = 1
    while len(run.good) < pages and rounds < MAX_ROUNDS and time.monotonic() < hard_end - 0.4:
        rounds += 1
        run.learn()
        missing = pages - len(run.good)
        # pages already late are counted at half weight: late often means stuck
        n_new = max(1, run.open_count(missing) - len(run.pending) // 2)
        run.limit = min(run.ceiling, len(run.queued) + n_new)
        fresh = run.next_urls(run.limit - len(run.queued))
        if len(fresh) < run.limit - len(run.queued):           # queue ran dry: ask for more URLs
            if not run.lists and rounds == 2:
                run.jobs_done.clear()                          # nothing answered yet: retry once (wait time has grown)
            extra = [(q, 0) for q in queries] + [(q, 10) for q in queries] + \
                    [(c, 0) for c in (_core(q) for q in queries) if c]
            run.ask(extra, min(hard_end, time.monotonic() + REFILL_WAIT), t0)
            fresh = run.next_urls(run.limit - len(run.queued))
        run.launch(fresh)
        run.collect(hard_end)

    with run.lock:
        good, off, bad = list(run.good), list(run.off), list(run.bad)
    chosen = govern.diversify(good, lambda g: host(g["url"]), run.cap_site, pages)
    counts = list(Counter(host(g["url"]) for g in chosen).values())
    bits, eff = govern.entropy(counts), govern.effective_sources(counts)
    plan.hit_learn(len(good), len(off) + len(bad))

    routes = {}
    for g in chosen:
        routes[g["via"]] = routes.get(g["via"], 0) + 1
    ok_searches = sum(1 for s in run.searches if s["results"])
    ran = sum(1 for s in run.searches if not str(s.get("error", "")).startswith("no free lane"))   # reached a lane
    secs = time.monotonic() - t0
    v = govern.verdict(len(chosen), pages)
    return {
        "untrusted_page_text": True,
        "verdict": v,
        "report": govern.report(v, ran, ok_searches, len(run.queued), len(chosen), pages,
                                len(off), eff, bits, secs, rounds),
        "next": govern.next_hint(len(chosen), pages, queries),
        "mode": mode, "budget_s": budget, "rounds": rounds,
        "ms": int(secs * 1000),
        "first_search_ms": run.first_search_ms, "search_ms": search_ms,
        "searches_run": ran, "searches_with_results": ok_searches,
        "search_errors": [s.get("error") for s in run.searches if s.get("error")]
                         + (["%d searches still running at the time limit" % late] if late else []),
        "pages_opened": len(run.queued), "pages_useful": len(chosen), "pages_off_topic": len(off),
        "unfinished": len(run.pending), "routes": routes,
        "p_hit": round(run.p_lo(), 3), "sources": round(eff, 1),
        "failed": [{"url": x["url"], "error": x.get("error")} for x in bad],
        "pages": [_shape(g, terms, chars) for g in chosen],
    }
