"""Brief enrichment: fresh, cited web sources for a brief, through fastfetch.

    ev = enrich(["AI SDR tools pricing 2026", "AI SDR reply rates", "AI SDR complaints"], conn=conn)
    if ev.done:
        brief["attribution"] += ev.citations()

The brief builder (MARKEYE-117) decides which facts and numbers to keep; this
step only collects pages and keeps their URLs, so every fact in a brief can be
traced to a page that was actually opened. Page text is untrusted data.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import psycopg

from ..research import fastfetch
from ..sources.runlog import run_logged


@dataclass
class Evidence:
    verdict: str
    report: str
    next: str
    pages: list[dict] = field(default_factory=list)
    scrape_run_id: int | None = None

    @property
    def done(self) -> bool:
        return self.verdict.upper().startswith("DONE")

    def citations(self) -> list[dict]:
        """One {url, title} per page, for `briefs.attribution`."""
        seen, out = set(), []
        for p in self.pages:
            url = p.get("url")
            if url and url not in seen:
                seen.add(url)
                out.append({"url": url, "title": p.get("title") or ""})
        return out


def enrich(angles: list[str], *, conn: psycopg.Connection | None = None, pages: int = 8,
           near: list[str] | None = None, research=fastfetch.research) -> Evidence:
    """Search 3 to 5 angles of the brief's topic and return the useful pages with URLs.

    With `conn`, the call is logged in `scrape_runs` (source 'research', backend
    'fastfetch'). A failure of ff becomes a SHORT result, never an exception, so
    one bad search does not stop the daily run.
    """
    holder: dict = {}

    def fetch():
        res = research(angles, pages=pages, near=near)
        holder["res"] = res
        return res.pages, {"verdict": res.verdict, "report": res.report}

    run_id = None
    angles = [a.strip() for a in angles if a and a.strip()][:fastfetch.MAX_ANGLES]
    if not angles:
        return Evidence("SHORT 0/%d" % pages, "no search angles given", "give 3 to 5 angles", [])
    try:
        if conn is not None:
            _, run_id, _ = run_logged(conn, "research", "fastfetch", " | ".join(angles)[:500], fetch)
        else:
            fetch()
    except (fastfetch.FastfetchError, ValueError) as exc:
        return Evidence("SHORT 0/%d" % pages, f"ff failed: {str(exc)[:200]}", "retry later", [], run_id)
    res: fastfetch.FFResult = holder["res"]
    return Evidence(res.verdict, res.report, res.next, res.pages, run_id)
