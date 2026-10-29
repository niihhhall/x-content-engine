"""net - download one URL. Never raises; returns (text|None, status|None, error).

how = "chrome"  -> curl_cffi with Chrome TLS fingerprint (beats most 403 walls)
      "browser" -> httpx with a browser User-Agent
      "bot"     -> httpx with an honest bot User-Agent
Every redirect hop is re-checked by guard.safe_url. Body is capped by size and time.
"""
import re
import threading
import time
from urllib.parse import urljoin

from .guard import safe_url

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
BOT_UA = "ff-fastfetch/1.0 (research agent)"
TEXTY = re.compile(r"html|text|xml|json", re.I)
MAX_HOPS = 5
RETRY_MAX = 86400            # never trust a server wait longer than one day


def retry_after(headers):
    """Seconds from a Retry-After header (RFC 9110: delay-seconds or an HTTP date).
    Missing, garbage, past or negative -> 0. Capped at one day. Never raises."""
    try:
        v = str(headers.get("retry-after") or headers.get("Retry-After") or "").strip()
    except Exception:
        return 0
    if not v:
        return 0
    if v.isdigit():
        secs = int(v[:9])
    else:
        try:
            from email.utils import parsedate_to_datetime
            secs = int(parsedate_to_datetime(v).timestamp() - time.time() + 0.999)
        except Exception:
            return 0
    return max(0, min(RETRY_MAX, secs))

try:
    import curl_cffi  # noqa: F401
    HAS_CHROME = True
except Exception:
    HAS_CHROME = False

_tl = threading.local()
_hx_client = None
_hx_lock = threading.Lock()


def hx():
    """Shared, thread-safe httpx client."""
    global _hx_client
    with _hx_lock:
        if _hx_client is None:
            import httpx
            _hx_client = httpx.Client(
                headers={"User-Agent": UA, "Accept-Language": "en"},
                timeout=httpx.Timeout(5.0, connect=3.0),
                limits=httpx.Limits(max_connections=96, max_keepalive_connections=48))
    return _hx_client


def _cs():
    """One curl_cffi session per thread (sessions are not thread-safe)."""
    s = getattr(_tl, "cs", None)
    if s is None:
        from curl_cffi import requests as cr
        s = _tl.cs = cr.Session(impersonate="chrome")
    return s


def _charset(ctype):
    m = re.search(r"charset=([\w\-]+)", ctype or "", re.I)
    return m.group(1) if m else "utf-8"


def _decode(b, cs):
    try:
        return b.decode(cs, errors="replace")
    except LookupError:
        return b.decode("utf-8", errors="replace")


def _read(chunks, max_bytes):
    buf = bytearray()
    for ch in chunks:
        buf += ch
        if len(buf) > max_bytes:
            break
    return bytes(buf)


def _one_chrome(url, timeout, max_bytes):
    r = _cs().get(url, timeout=timeout, allow_redirects=False, stream=True)
    try:
        st, ct = r.status_code, r.headers.get("content-type", "")
        if 300 <= st < 400:
            return st, r.headers.get("location"), None, ct
        if st >= 400 or (ct and not TEXTY.search(ct)):
            return st, None, None, ct
        return st, None, _read(r.iter_content(), max_bytes), ct
    finally:
        r.close()


def _one_httpx(url, timeout, max_bytes, ua):
    with hx().stream("GET", url, headers={"User-Agent": ua}, timeout=timeout) as r:
        st, ct = r.status_code, r.headers.get("content-type", "")
        if 300 <= st < 400:
            return st, r.headers.get("location"), None, ct
        if st >= 400 or (ct and not TEXTY.search(ct)):
            return st, None, None, ct
        return st, None, _read(r.iter_bytes(), max_bytes), ct


def get(url, how="chrome", timeout=5.0, max_bytes=1_500_000):
    if how == "chrome" and not HAS_CHROME:
        how = "browser"
    end = time.monotonic() + timeout
    cur = url
    for _ in range(MAX_HOPS):
        ok, why = safe_url(cur)
        if not ok:
            return None, None, why
        left = end - time.monotonic()
        if left < 0.3:
            return None, None, "timeout"
        try:
            if how == "chrome":
                st, loc, body, ct = _one_chrome(cur, left, max_bytes)
            else:
                st, loc, body, ct = _one_httpx(cur, left, max_bytes, UA if how == "browser" else BOT_UA)
        except Exception as e:
            msg = (type(e).__name__ + " " + str(e)[:200]).lower()
            return None, None, "timeout" if ("timeout" in msg or "timed out" in msg) else type(e).__name__
        if loc:
            cur = urljoin(cur, loc)
            continue
        if st >= 400:
            return None, st, "http %d" % st
        if body is None:
            return None, st, "skipped type " + ((ct or "?").split(";")[0])
        return _decode(body, _charset(ct)), st, ""
    return None, None, "too many redirects"
