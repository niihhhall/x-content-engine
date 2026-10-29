"""route - fetch one page through a fallback chain. Never raises.

quick: cache -> adapter -> chrome -> browser                       (fast text)
deep : cache -> adapter -> chrome -> browser -> bot -> r.jina.ai     (full text)
r.jina.ai only ever receives public URLs that already passed guard.
"""
import re
import time

from . import adapters, cache, extract, net
from .guard import junk, safe_url

MIN_TEXT = 200
KEEP = 60_000
RETRY_ON = re.compile(r"http (401|403|406|429|451|5\d\d)|empty|timeout|Error", re.I)


def _rec(url, ok, via, title="", text="", error=""):
    return {"url": url, "ok": ok, "via": via, "title": title, "text": text[:KEEP], "error": error}


def _jina(url, timeout):
    body, st, err = net.get("https://r.jina.ai/" + url, how="browser", timeout=timeout)
    if body and len(body.strip()) >= MIN_TEXT and not body.lstrip().startswith("{\"code\""):
        m = re.search(r"^Title:\s*(.+)$", body, re.M)
        return (m.group(1).strip()[:200] if m else ""), body
    return None


def fetch(url, mode="quick", end=None):
    """end: time.monotonic() deadline. Returns a record dict (with ms)."""
    t0 = time.monotonic()
    r = _fetch(url, mode, end)
    r["ms"] = int((time.monotonic() - t0) * 1000)
    return r


def _fetch(url, mode="quick", end=None):
    end = end or (time.monotonic() + (6.0 if mode == "quick" else 25.0))
    key = "p:" + url
    hit = cache.get(key)
    if hit and hit.get("ok"):
        hit["via"] = "cache"
        return hit
    if junk(url):
        return _rec(url, False, "", error="junk host")
    ok, why = safe_url(url)
    if not ok:
        return _rec(url, False, "", error=why)

    def left():
        return end - time.monotonic()

    def done(via, title, text):
        r = _rec(url, True, via, title, text)
        cache.put(key, r)
        return r

    name, ad = adapters.find(url)
    if ad and left() > 0.5:
        try:
            got = ad(url, min(5.0, left()))
        except Exception:
            got = None
        if got:
            return done(name, got[0], got[1])

    to_text = extract.fast if mode == "quick" else extract.full
    chain = ["chrome", "browser"] if mode == "quick" else ["chrome", "browser", "bot"]
    last = "no route"
    for how in chain:
        if how == "chrome" and not net.HAS_CHROME:
            continue
        if left() < 0.4:
            last = "deadline"
            break
        html, st, err = net.get(url, how=how, timeout=min(5.0, left()),
                                max_bytes=600_000 if mode == "quick" else 1_500_000)
        if html is not None:
            text = to_text(html)
            if len(text.strip()) >= MIN_TEXT:
                return done(how, extract.title(html), text)
            err = "empty page (needs JavaScript?)"
        last = err
        if not RETRY_ON.search(err or ""):
            break                                   # 404, bad type: retrying will not help

    if mode == "deep" and left() > 2.0 and not last.startswith(("dns", "private", "bad", "skipped")):
        try:
            got = _jina(url, min(12.0, left()))
        except Exception:
            got = None
        if got:
            return done("jina", got[0], got[1])
    return _rec(url, False, "", error=last)
