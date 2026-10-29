"""extract - HTML to plain text. Never raises.

fast(): lxml strip, 3-9 ms per page. Used by quick mode.
full(): trafilatura main-text, 20-100 ms per page. Used by deep mode; falls back to fast().
"""
import re

_BLOCK = ("p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "br", "section",
          "article", "td", "th", "pre", "blockquote", "dt", "dd", "main")
_DROP = ("//script|//style|//noscript|//svg|//nav|//footer|//header|//aside|//form"
         "|//iframe|//template|//button|//select")
_traf = None


def title(html):
    m = re.search(r"<title[^>]*>(.*?)</title>", html or "", re.I | re.S)
    return re.sub(r"\s+", " ", m.group(1)).strip()[:200] if m else ""


def _clean(t):
    t = re.sub(r"[ \t\r\f\v\xa0]+", " ", t)
    lines = (ln.strip() for ln in t.split("\n"))
    return "\n".join(ln for ln in lines if len(ln) > 2)


def fast(html):
    if not html:
        return ""
    try:
        import lxml.html
        src = re.sub(r"^\s*<\?xml[^>]*\?>", "", html)
        doc = lxml.html.fromstring(src)
        for el in doc.xpath(_DROP):
            el.drop_tree()
        for el in doc.iter(*_BLOCK):
            el.tail = "\n" + (el.tail or "")
        return _clean(doc.text_content())
    except Exception:
        return _clean(re.sub(r"<[^>]+>", "\n", html))


def full(html):
    global _traf
    try:
        if _traf is None:
            import trafilatura
            _traf = trafilatura
        t = _traf.extract(html, include_tables=True, include_comments=False, favor_recall=True)
        if t and len(t) > 200:
            return t
    except Exception:
        pass
    return fast(html)
