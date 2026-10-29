"""rank - judge and merge search answers. Pure functions, never raise.

relevant(q, results) -> is this whole answer on-topic (catches engines that quietly
                        return random pages instead of an error)
keep_on_topic(q, r)  -> drop single off-topic results (for weak lanes)
clean(results, k)    -> real http links, no duplicates, no junk sites
merge(lists, k)      -> join answers from several lanes; a page many lanes rank
                        high comes first (reciprocal rank fusion)
"""
import re

from .guard import junk

_STOP = set("the a an and or of for in on to with how what why when is are vs best top guide "
            "examples example tips 2024 2025 2026 your you do does use using latest news new update updates".split())
RRF_K = 60


def words(s):
    return {w for w in re.findall(r"[a-z0-9]{3,}", (s or "").lower()) if w not in _STOP}


def _shared(qw, r):
    rw = words(r.get("title", "") + " " + r.get("snippet", "") + " " + r.get("url", "").replace("-", " "))
    return {w for w in qw if w in rw or (len(w) > 4 and any(w in x for x in rw))}


def _need(qw):
    return min(2, len(qw))                     # multi-word query: a result must share 2 words


def relevant(query, results):
    qw = words(query)
    if not results:
        return False
    if not qw:
        return True
    hits = sum(1 for r in results if len(_shared(qw, r)) >= _need(qw))
    return hits >= max(2, int(len(results) * 0.4))


def keep_on_topic(query, results):
    qw = words(query)
    if not qw:
        return list(results)
    return [r for r in results if len(_shared(qw, r)) >= _need(qw)]


def _norm(u):
    return re.sub(r"^https?://(www\.)?", "", (u or "").split("#")[0]).rstrip("/").lower()


_SKIP_HOST = re.compile(r"^([a-z\-]+\.)*wikipedia\.org(/|$)")     # no useful values for research


def clean(results, k):
    seen, out = set(), []
    for r in results or []:
        u = r.get("url", "") if isinstance(r, dict) else ""
        n = _norm(u)
        if not u.startswith("http") or n in seen or junk(u) or _SKIP_HOST.match(n):
            continue
        seen.add(n)
        out.append({"title": str(r.get("title", ""))[:300], "url": u,
                    "snippet": str(r.get("snippet", ""))[:600], "lane": r.get("lane", "")})
        if len(out) >= k:
            break
    return out


def merge(lists, k):
    """lists: answers in lane-priority order. Returns one ranked, de-duplicated list."""
    score, first = {}, {}
    for li, results in enumerate(lists):
        for rank, r in enumerate(results):
            n = _norm(r.get("url", ""))
            if not n:
                continue
            score[n] = score.get(n, 0.0) + 1.0 / (RRF_K + rank + 1) + 1e-6 / (li + 1)
            first.setdefault(n, r)
    order = sorted(score, key=lambda n: -score[n])
    return clean([first[n] for n in order], k)
