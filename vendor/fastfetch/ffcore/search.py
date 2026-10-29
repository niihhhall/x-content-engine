"""search - one web search, done by small parts. Never raises.

  cache.get  -> same question in the last hour? answer from disk
  plan.pick  -> book the best free lanes (keys, caps, pace, rest all checked)
  lanes.*    -> ask the booked lanes at the same time
  rank       -> drop off-topic answers, merge the rest
  plan.report-> a blocked / junk / slow lane rests
  cache.put  -> remember a good answer

Waits as long as the booked strong lanes have taught us they need (plan.rto_of, 1.5-6 s).
Returns as soon as one strong lane has answered with a full list.
"""
import re
import time
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait

from . import cache, plan, rank

_POOL = ThreadPoolExecutor(max_workers=24, thread_name_prefix="ffe")

# AI search lanes (Parallel, Tavily) misread dork codes, so every query is sent
# as plain words. Tested: dork queries gave 4 of 20 on-topic pages, plain gave 15 of 17.
_OP_DROP = re.compile(r"(?i)(?<!\S)-?(site|after|before|filetype|ext|cache|related|daterange):\S*")
_OP_KEEP = re.compile(r"(?i)(?<!\S)-?(allintitle|allintext|allinurl|intitle|intext|inurl):")
_EXCLUDE = re.compile(r"(?<!\S)-\S+")
_BOOL = re.compile(r"(?<!\S)(OR|AND|\|)(?!\S)")


def plain(query):
    """Dork query -> plain words. A query with no operators comes back unchanged."""
    q = _OP_DROP.sub(" ", query or "")
    q = _OP_KEEP.sub(" ", q)
    q = _EXCLUDE.sub(" ", q)
    q = _BOOL.sub(" ", q)
    q = re.sub(r"[\"()\u201c\u201d*]", " ", q)
    q = " ".join(q.split())
    return q or " ".join(re.sub(r"[^\w\s]", " ", query or "").split())


def _ask(lane, key, query, first, timeout):
    t = time.monotonic()
    try:
        res, err = lane.run(query, first, key, timeout)
    except Exception as e:
        res, err = [], type(e).__name__
    return res or [], err or "", time.monotonic() - t


def _judge(lane, query, res, err, k):
    """-> (kept results, failure reason or '')."""
    res = rank.clean(res, k)
    if lane.tier == "B":                           # weak lanes: keep only on-topic items
        res = rank.keep_on_topic(query, res)
        return res, ("" if res else (err or "no results"))
    if res and rank.relevant(query, res):
        return res, ""
    return [], err or ("irrelevant results" if res else "no results")


def search(query, k=10, first=0, budget=None):
    """budget=None -> wait as long as the booked strong lanes have taught us they need (1.5-6 s)."""
    query = plain((query or "").strip()[:300])
    out = {"query": query, "engine": "", "results": []}
    if not query:
        out["error"] = "empty query"
        return out
    ckey = "q:%s:%d" % (query, first)
    hit = cache.get(ckey)
    if hit and hit.get("results"):
        hit["engine"] = "cache"
        hit["results"] = hit["results"][:k]
        return hit

    booked = plan.pick(first)
    if not booked:
        out["error"] = "no free lane right now (all resting, capped or paced)"
        return out
    if budget is None:
        snap = plan.snapshot()
        strong = [plan.rto_of(ln, snap) for ln, _ in booked if ln.tier == "A"]
        wait_s = max(strong or [plan.rto_of(ln, snap) for ln, _ in booked])
    else:
        wait_s = max(0.1, float(budget))
    end = time.monotonic() + wait_s
    futs = {}
    for rank_i, (lane, key) in enumerate(booked):
        f = _POOL.submit(_ask, lane, key, query, first, wait_s)
        futs[f] = (rank_i, lane)

    good, errs, events, pending = {}, [], [], set(futs)
    early = False
    while pending:
        done, pending = wait(pending, timeout=max(0.0, end - time.monotonic()), return_when=FIRST_COMPLETED)
        for f in done:
            i, lane = futs[f]
            res, err, took = f.result()
            kept, why = _judge(lane, query, res, err, k)
            if kept:
                for r in kept:
                    r["lane"] = lane.name
                good[i] = kept
                events.append(("ok", lane, took))
            else:
                errs.append("%s: %s" % (lane.name, why))
                events.append(("fail", lane, why, took))
        if any(len(v) >= k for i, v in good.items() if booked[i][0].tier == "A"):
            early = bool(pending)                  # a strong lane already gave a full list
            break
        if not done:                               # time is up
            break
    if not early:                                  # a lane we stopped waiting for is not slow
        for f in pending:
            lane = futs[f][1]
            errs.append(lane.name + ": too slow")
            events.append(("fail", lane, "too slow", wait_s))
    plan.settle(events)

    if good:
        lists = [good[i] for i in sorted(good)]
        out["results"] = rank.merge(lists, k)
        out["engine"] = "+".join(futs[f][1].name for f in futs if futs[f][0] in good)
        if out["results"]:
            cache.put(ckey, out)
    if errs:
        out["skipped" if out["results"] else "error"] = "; ".join(errs)
    return out


def status():
    return plan.status()
