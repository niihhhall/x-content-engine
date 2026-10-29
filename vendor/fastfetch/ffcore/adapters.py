"""adapters - official APIs for sites that block page scraping. Never raises.

Each adapter: match(url) -> bool, fetch(url, timeout) -> (title, text) or None.
"""
import json
from urllib.parse import urlparse

from . import net


def _reddit_match(url):
    h = urlparse(url).hostname or ""
    return h == "reddit.com" or h.endswith(".reddit.com")


def _reddit_fetch(url, timeout):
    p = urlparse(url)
    api = "https://www.reddit.com" + p.path.rstrip("/") + ".json?limit=25&raw_json=1"
    body, st, err = net.get(api, how="bot", timeout=timeout)
    if not body:
        return None
    data = json.loads(body)
    items = data if isinstance(data, list) else [data]
    lines, title = [], ""
    for blk in items:
        for ch in (blk.get("data", {}) or {}).get("children", []):
            d = ch.get("data", {})
            title = title or d.get("title", "")
            for key in ("title", "selftext", "body"):
                v = (d.get(key) or "").strip()
                if v:
                    lines.append(v)
    text = "\n".join(lines)
    return (title or "reddit", text) if len(text) > 200 else None


ADAPTERS = (("reddit", _reddit_match, _reddit_fetch),)


def find(url):
    for name, m, f in ADAPTERS:
        try:
            if m(url):
                return name, f
        except Exception:
            pass
    return None, None
