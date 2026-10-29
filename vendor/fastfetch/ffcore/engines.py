"""engines - every search service ff can ask, and the table that ranks them.

Each service is one function with one shape:
    run(query, first, key, timeout) -> (results, error)
    results = [{"title", "url", "snippet"}, ...]; error = "" on success

LANES (bottom of file) is the only place that sets order, caps and pace.
To add a service: write one function here, add one Lane(...) line.

kind   key     = needs a key from keys.json / env (skipped when missing)
       keyless = allowed public API, no key
       scrape  = copies a search results page (last resort; strict caps)
tier   A = strong general web results, B = weak but allowed (fills gaps)
"""
import base64
import json
import os
from dataclasses import dataclass
from typing import Callable
from urllib.parse import parse_qs, quote_plus, unquote, urlparse

from . import BASE, net


def _fail(r):
    """'http N', plus the server's own wait when it sends Retry-After: 'http 429 (wait 120s)'.
    The 's' right after the number keeps it from ever reading as a status code."""
    w = net.retry_after(getattr(r, "headers", None))
    return "http %d" % r.status_code + (" (wait %ds)" % w if w else "")


# ---- keyed APIs ---------------------------------------------------------------

def serper(q, first, key, timeout):
    """Google results through serper.dev."""
    r = net.hx().post("https://google.serper.dev/search", timeout=timeout,
                      headers={"X-API-KEY": key, "Content-Type": "application/json"},
                      content=json.dumps({"q": q, "num": 10, "page": 1 + first // 10}))
    if r.status_code != 200:
        return [], _fail(r)
    return [{"title": x.get("title", ""), "url": x.get("link", ""), "snippet": x.get("snippet", "")}
            for x in r.json().get("organic", [])], ""


def parallel(q, first, key, timeout):
    """Parallel Search API, turbo mode."""
    r = net.hx().post("https://api.parallel.ai/v1/search", timeout=timeout,
                      headers={"x-api-key": key, "Content-Type": "application/json"},
                      content=json.dumps({"objective": q, "search_queries": [q], "mode": "turbo"}))
    if r.status_code != 200:
        return [], _fail(r)
    out = []
    for x in r.json().get("results", []):
        ex = x.get("excerpts") or []
        out.append({"title": x.get("title", ""), "url": x.get("url", ""),
                    "snippet": (ex[0] if ex and isinstance(ex[0], str) else "")[:400]})
    return out, ""


def tavily(q, first, key, timeout):
    """Tavily. With a key: your free 1,000/month. Without: Tavily's keyless mode."""
    headers = {"Content-Type": "application/json"}
    if key:
        headers["Authorization"] = "Bearer " + key
    else:
        headers["X-Tavily-Access-Mode"] = "keyless"
    r = net.hx().post("https://api.tavily.com/search", timeout=timeout, headers=headers,
                      content=json.dumps({"query": q, "max_results": 10}))
    if r.status_code != 200:
        return [], _fail(r)
    return [{"title": x.get("title", ""), "url": x.get("url", ""), "snippet": (x.get("content") or "")[:400]}
            for x in r.json().get("results", [])], ""


def brave_api(q, first, key, timeout):
    """Official Brave Search API."""
    r = net.hx().get("https://api.search.brave.com/res/v1/web/search", timeout=timeout,
                     params={"q": q, "count": 10, "offset": first // 10},
                     headers={"X-Subscription-Token": key, "Accept": "application/json"})
    if r.status_code != 200:
        return [], _fail(r)
    return [{"title": x.get("title", ""), "url": x.get("url", ""), "snippet": x.get("description", "")}
            for x in r.json().get("web", {}).get("results", [])], ""


# ---- keyless APIs -------------------------------------------------------------

def _mw_text(parts):
    if isinstance(parts, list):
        return "".join(p.get("value", "") for p in parts if isinstance(p, dict))
    return str(parts or "")


def mwmbl(q, first, key, timeout):
    """Mwmbl, a free non-profit search index."""
    r = net.hx().get("https://api.mwmbl.org/api/v1/search/", params={"s": q}, timeout=timeout,
                     headers={"User-Agent": net.BOT_UA, "Accept": "application/json"})
    if r.status_code != 200:
        return [], _fail(r)
    data = r.json()
    return [{"title": _mw_text(x.get("title")), "url": x.get("url", ""), "snippet": _mw_text(x.get("extract"))}
            for x in (data if isinstance(data, list) else []) if isinstance(x, dict)], ""


def _rows(items, desc):
    """Dict items -> result rows with string fields. Anything else is dropped."""
    return [{"title": str(x.get("title") or ""), "url": str(x.get("url") or ""),
             "snippet": str(x.get(desc) or "")[:400]}
            for x in (items if isinstance(items, list) else []) if isinstance(x, dict)]


def marginalia(q, first, key, timeout):
    """Marginalia, an independent non-profit index. Shared 'public' key; 503 = busy.
    Docs: about.marginalia-search.com/article/api (non-commercial, CC-BY-NC-SA 4.0)."""
    try:
        r = net.hx().get("https://api2.marginalia-search.com/search", timeout=timeout,
                         params={"query": q, "count": 10, "page": 1 + first // 10},
                         headers={"API-Key": key or "public", "Accept": "application/json",
                                  "User-Agent": net.BOT_UA})
        if r.status_code != 200:
            return [], _fail(r)
        data = r.json()
    except ValueError:                          # not JSON: an odd answer, not a crash
        return [], "no results"
    except Exception as e:
        return [], type(e).__name__
    out = _rows(data.get("results") if isinstance(data, dict) else None, "description")
    return out, ("" if out else "no results")


def firecrawl(q, first, key, timeout):
    """Firecrawl /v2/search, keyless (no Authorization header). Per-IP daily caps, 429 when hit.
    Docs: docs.firecrawl.dev/introduction, /rate-limits, /billing (2 credits per 10 results)."""
    try:
        r = net.hx().post("https://api.firecrawl.dev/v2/search", timeout=timeout,
                          headers={"Content-Type": "application/json", "Accept": "application/json"},
                          content=json.dumps({"query": q, "limit": 10}))
        if r.status_code != 200:
            return [], _fail(r)
        data = r.json()
    except ValueError:
        return [], "no results"
    except Exception as e:
        return [], type(e).__name__
    body = data.get("data") if isinstance(data, dict) else None
    out = _rows(body.get("web") if isinstance(body, dict) else body, "description")
    return out, ("" if out else "no results")


# ---- page copies (last resort) ------------------------------------------------

def bing_href(h):
    """Bing wraps result links in /ck/a?u=a1<base64>; unwrap them."""
    if "bing.com/ck/a" not in h:
        return h
    u = parse_qs(urlparse(h).query).get("u", [""])[0]
    if not u.startswith("a1"):
        return ""
    u = u[2:]
    try:
        return base64.urlsafe_b64decode(u + "=" * (-len(u) % 4)).decode("utf-8", "replace")
    except Exception:
        return ""


def bing_parse(html):
    import lxml.html
    out = []
    for li in lxml.html.fromstring(html).xpath("//li[contains(@class,'b_algo')]"):
        a = li.xpath(".//h2/a")
        if a:
            sn = li.xpath(".//p")
            out.append({"title": a[0].text_content().strip(), "url": bing_href(a[0].get("href", "")),
                        "snippet": sn[0].text_content().strip() if sn else ""})
    return out


def bing(q, first, key, timeout):
    url = "https://www.bing.com/search?q=" + quote_plus(q) + "&setlang=en&cc=US"
    if first:
        url += "&first=%d" % (first + 1)
    html, st, err = net.get(url, how="chrome", timeout=timeout)
    return (bing_parse(html) if html else []), err


def brave_parse(html):
    """Brave result blocks: div.snippet[data-type=web]. Not checked live (Brave sent 429);
    a layout change gives 'no results', the lane rests, and junk can never pass rank."""
    import lxml.html
    out = []
    root = lxml.html.fromstring(html)
    for blk in root.xpath("//div[contains(concat(' ', normalize-space(@class), ' '), ' snippet ')"
                          " and @data-type='web']"):
        links = [a for a in blk.xpath(".//a[@href]") if a.get("href", "").startswith("http")]
        if not links:
            continue
        t = blk.xpath(".//*[contains(@class,'title')]")
        d = blk.xpath(".//*[contains(@class,'snippet-description') or contains(@class,'content')]")
        out.append({"title": (t[0].text_content() if t else links[0].text_content()).strip(),
                    "url": links[0].get("href"),
                    "snippet": d[0].text_content().strip() if d else ""})
    return out


def brave(q, first, key, timeout):
    url = "https://search.brave.com/search?q=" + quote_plus(q) + "&source=web"
    if first:
        url += "&offset=%d" % (first // 10)
    html, st, err = net.get(url, how="chrome", timeout=timeout)
    return (brave_parse(html) if html else []), err


def ddg_parse(html):
    import lxml.html
    out = []
    for a in lxml.html.fromstring(html).xpath("//a[contains(@class,'result__a')]"):
        h = a.get("href", "")
        if "uddg=" in h:
            h = unquote(parse_qs(urlparse(h).query).get("uddg", [h])[0])
        elif h.startswith("//"):
            h = "https:" + h
        sn = a.xpath("ancestor::div[contains(@class,'result')][1]//*[contains(@class,'result__snippet')]")
        out.append({"title": a.text_content().strip(), "url": h,
                    "snippet": sn[0].text_content().strip() if sn else ""})
    return out


def ddg(q, first, key, timeout):
    data = {"q": q}
    if first:
        data.update(s=str(first), dc=str(first + 1))
    r = net.hx().post("https://html.duckduckgo.com/html/", data=data, timeout=timeout)
    if r.status_code != 200:
        return [], _fail(r)
    return ddg_parse(r.text), ""


# ---- the table ----------------------------------------------------------------

@dataclass(frozen=True)
class Lane:
    name: str
    run: Callable
    kind: str            # key | keyless | scrape
    tier: str            # A | B
    key_name: str        # env/keys.json name, "" if none
    day_cap: int
    hour_cap: int
    gap_s: float         # minimum seconds between two uses
    pages: bool          # supports page 2 (first > 0)


LANES = (
    # Caps fit a 31-day month: day_cap x 31 <= the free monthly amount.
    #   parallel 160 x 31 = 4,960 <= ~5,000   tavily 32 x 31 = 992 <= 1,000 (1 credit per basic search)
    #   brave_api 32 x 31 = 992 <= ~1,000      firecrawl 15 x 31 = 465 <= 500 (2 credits per search)
    #   mwmbl 60 x 31 = 1,860 <= 2,000         marginalia 30 x 31 = 930 (shared key, no published quota)
    Lane("serper",      serper,    "key",     "A", "FF_SERPER_KEY",   80, 40, 0,  True),
    Lane("parallel",    parallel,  "key",     "A", "FF_PARALLEL_KEY", 160, 60, 0, False),
    Lane("tavily",      tavily,    "key",     "A", "FF_TAVILY_KEY",   32, 20, 0,  False),
    Lane("brave_api",   brave_api, "key",     "A", "FF_BRAVE_KEY",    32, 20, 1,  True),
    Lane("tavily_free", tavily,    "keyless", "A", "",                50, 15, 2,  False),
    Lane("bing",        bing,      "scrape",  "A", "",                30, 10, 60, True),
    Lane("brave",       brave,     "scrape",  "A", "",                30, 10, 60, True),
    Lane("ddg",         ddg,       "scrape",  "A", "",                30, 10, 60, True),
    Lane("firecrawl",   firecrawl, "keyless", "A", "",                15, 5,  2,  False),
    Lane("mwmbl",       mwmbl,     "keyless", "B", "",                60, 20, 1,  False),
    Lane("marginalia",  marginalia, "keyless", "B", "",               30, 10, 2,  True),
)


def keys():
    """Keys from keys.json next to ff.py, then environment variables (env wins).
    A broken keys.json (missing comma, Notepad BOM) keeps every key still readable;
    'ff keys --check' reports it."""
    k = {}
    try:
        from .keyset import read
        data, _ = read(os.path.join(BASE, "keys.json"))
        k.update({str(a).upper(): str(b).strip() for a, b in data.items() if str(b).strip()})
    except Exception:
        pass
    for lane in LANES:
        if lane.key_name and os.environ.get(lane.key_name, "").strip():
            k[lane.key_name] = os.environ[lane.key_name].strip()
    return k
