"""guard - decide if a URL may be fetched. Pure checks, no download."""
import ipaddress
import re
import socket
import time
from urllib.parse import urlparse

# Junk hosts (spam / adult / gambling) that search engines sometimes return.
_SUB = ("porn", "hentai", "xvideo", "xnxx", "xhamster", "blacked", "onlyfans", "escort", "casino")
_TOK = {"xxx", "sex", "adult", "nsfw", "bet", "jav", "porno"}


_DNS = {}
_DNS_TTL = 300


def _resolve(host):
    hit = _DNS.get(host)
    if hit and time.monotonic() - hit[0] < _DNS_TTL:
        return hit[1]
    infos = socket.getaddrinfo(host, None)
    _DNS[host] = (time.monotonic(), infos)
    return infos


def safe_url(url):
    """Allow only http(s) to public IPs. Returns (ok, reason)."""
    try:
        p = urlparse(url)
    except Exception:
        return False, "bad url"
    if p.scheme not in ("http", "https") or not p.hostname:
        return False, "bad scheme"
    if p.username or p.password:
        return False, "credentials in url"
    try:
        infos = _resolve(p.hostname)
    except Exception as e:
        return False, "dns: " + type(e).__name__
    for *_, sa in infos:
        try:
            ip = ipaddress.ip_address(sa[0].split("%")[0])
        except ValueError:
            return False, "bad address"
        if ip.version == 6 and ip.ipv4_mapped:
            ip = ip.ipv4_mapped
        if not ip.is_global:
            return False, "private address blocked"
    return True, ""


def junk(url):
    """True for spam / adult / gambling hosts."""
    try:
        h = (urlparse(url).hostname or "").lower()
    except Exception:
        return True
    if any(s in h for s in _SUB):
        return True
    return bool(_TOK & set(re.split(r"[.\-]", h)))
