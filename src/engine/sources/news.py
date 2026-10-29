"""Read a news or Digg article into `source_items` with fastfetch.

fastfetch (`ff get -q topic --deep`) is the first backend: it returns clean
article text, judges whether the page is on topic, and says DONE or SHORT.
Scrapling, Firecrawl and Jina are the planned fallbacks (MARKEYE-128).

    with connect() as conn:
        item_id = read_article(conn, "https://example.com/story", topic="AI agents")

Rules:
- Already-stored URLs are skipped (dedupe on source and URL), so no repeat fetch.
- An off-topic or unreadable page is never stored; the call returns None.
- Every fetch is logged in `scrape_runs` (backend 'fastfetch') with its raw JSON.
- Page text is untrusted data (references/untrusted-content.md).
"""
from __future__ import annotations

from dataclasses import dataclass

import psycopg
from psycopg.types.json import Jsonb

from ..research import fastfetch
from .runlog import run_logged

SOURCES = ("news", "digg")
MAX_CHARS = 20000
MIN_CHARS = 200          # shorter than this is a stub, a paywall or a cookie wall


@dataclass
class ArticleResult:
    item_id: int | None
    status: str          # stored | exists | off_topic | short | failed
    report: str = ""


def _clean_url(url: str) -> str:
    url = (url or "").strip()
    if not url.lower().startswith(("http://", "https://")):
        raise ValueError(f"not an http(s) URL: {url[:80]}")
    return url


def existing_item(conn: psycopg.Connection, source: str, url: str) -> int | None:
    row = conn.execute("SELECT id FROM source_items WHERE source = %s AND url = %s",
                       (source, url)).fetchone()
    return row[0] if row else None


def pick_page(result: fastfetch.FFResult, url: str) -> dict | None:
    """The page ff read for `url`, if it is usable: opened, on topic, long enough."""
    for page in result.pages:
        if page.get("ok") is False or page.get("on_topic") is False:
            continue
        if len(page.get("text") or "") < MIN_CHARS:
            continue
        return page
    return None


def read_article(conn: psycopg.Connection, url: str, topic: str, *, source: str = "news",
                 get=fastfetch.get) -> ArticleResult:
    """Fetch one article and store it as a `source_items` row. Never stores off-topic pages."""
    if source not in SOURCES:
        raise ValueError(f"source must be one of {SOURCES}")
    url = _clean_url(url)
    if not (topic or "").strip():
        raise ValueError("give a topic, so ff can judge whether the page is on topic")

    found = existing_item(conn, source, url)
    if found:
        return ArticleResult(found, "exists")

    holder: dict = {}

    def fetch():
        res = get([url], topic=topic, pages=1, deep=True, max_chars=MAX_CHARS)
        holder["res"] = res
        return res.pages, {"verdict": res.verdict, "report": res.report}

    try:
        _, run_id, _ = run_logged(conn, source, "fastfetch", url, fetch)
    except fastfetch.FastfetchError as exc:
        return ArticleResult(None, "failed", str(exc)[:200])

    res: fastfetch.FFResult = holder["res"]
    page = pick_page(res, url)
    if page is None:
        off = any(p.get("on_topic") is False for p in res.pages)
        return ArticleResult(None, "off_topic" if off else "short", res.report)

    item_id = conn.execute(
        """
        INSERT INTO source_items (source, external_id, url, title, body, scrape_run_id, raw)
        VALUES (%s, NULL, %s, %s, %s, %s, %s)
        ON CONFLICT (source, url) DO NOTHING
        RETURNING id
        """,
        (source, url, page.get("title"), page["text"], run_id,
         Jsonb({k: v for k, v in page.items() if k != "text"})),
    ).fetchone()
    conn.commit()
    if item_id is None:          # stored by a parallel run in the meantime
        return ArticleResult(existing_item(conn, source, url), "exists", res.report)
    return ArticleResult(item_id[0], "stored", res.report)
