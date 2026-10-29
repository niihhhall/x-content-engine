"""Scrape X through Apify and record every run.

Each scrape goes through `runlog.run_logged`: a `scrape_runs` row, the raw items
in data/raw/<source>/<YYYY-MM-DD>/<run_id>.json (so they can be reloaded without
paying again), and the real Apify cost in `spend_log`.
"""
from __future__ import annotations

import json
from pathlib import Path

import psycopg

from .runlog import RAW_DIR, Fetch, error_text, run_logged, save_raw

__all__ = ["RAW_DIR", "error_text", "latest_raw", "load_raw", "run_scrape", "save_raw"]


def load_raw(path: Path) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))["items"]


def latest_raw(source: str) -> Path | None:
    """Newest raw file for a source (by scrape_run id, which only grows)."""
    files = list((RAW_DIR / source).glob("*/*.json"))
    return max(files, key=lambda p: int(p.stem)) if files else None


def run_scrape(conn: psycopg.Connection, source: str, target: str, fetch: Fetch) -> tuple[list[dict], int, Path]:
    """Run an Apify `fetch` inside a logged scrape run. Returns (items, scrape_run_id, raw_path)."""
    return run_logged(conn, source, "apify", target, fetch)
