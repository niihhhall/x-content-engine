"""Scrape X through Apify and record every run.

Each scrape writes a `scrape_runs` row, saves the raw items to
data/raw/<source>/<YYYY-MM-DD>/<run_id>.json (so they can be reloaded without
paying again), and logs the real Apify cost to `spend_log`.
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

import psycopg

from .._env import WORKSPACE_ROOT
RAW_DIR = WORKSPACE_ROOT / "data" / "raw"
SECRET_ENV_VARS = ("APIFY_TOKEN", "DATABASE_URL")

Fetch = Callable[[], tuple[list[dict], dict]]


def save_raw(source: str, run_id: int, items: list[dict], run_info: dict, target: str) -> Path:
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    folder = RAW_DIR / source / day
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{run_id}.json"
    payload = {"source": source, "target": target, "scrape_run_id": run_id,
               "run": run_info, "items": items}
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")
    return path


def load_raw(path: Path) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))["items"]


def latest_raw(source: str) -> Path | None:
    """Newest raw file for a source (by scrape_run id, which only grows)."""
    files = list((RAW_DIR / source).glob("*/*.json"))
    return max(files, key=lambda p: int(p.stem)) if files else None


def run_scrape(conn: psycopg.Connection, source: str, target: str, fetch: Fetch) -> tuple[list[dict], int, Path]:
    """Run `fetch` inside a logged scrape run. Returns (items, scrape_run_id, raw_path)."""
    run_id = conn.execute(
        "INSERT INTO scrape_runs (source, backend, target, status) "
        "VALUES (%s, 'apify', %s, 'running') RETURNING id",
        (source, target),
    ).fetchone()[0]
    conn.commit()
    info: dict = {}
    try:
        items, info = fetch()
        path = save_raw(source, run_id, items, info, target)
        cost = info.get("usage_total_usd", 0.0)
        conn.execute(
            "UPDATE scrape_runs SET status='ok', items=%s, cost_usd=%s, raw_path=%s, finished_at=now() "
            "WHERE id=%s",
            (len(items), cost, path.relative_to(WORKSPACE_ROOT).as_posix(), run_id),
        )
        _log_spend(conn, cost, run_id, info)
        conn.commit()
        return items, run_id, path
    except Exception as exc:
        # close the run on any failure, so no row is left at 'running'
        info = getattr(exc, "run_info", None) or info or {}
        cost = info.get("usage_total_usd", 0.0)
        conn.rollback()  # a failed statement leaves the transaction unusable
        conn.execute(
            "UPDATE scrape_runs SET status='failed', error=%s, cost_usd=%s, finished_at=now() WHERE id=%s",
            (error_text(exc), cost, run_id),
        )
        if cost:
            _log_spend(conn, cost, run_id, info)
        conn.commit()
        raise


def error_text(exc: BaseException) -> str:
    """Exception type and a short message, with any configured secret masked."""
    msg = f"{type(exc).__name__}: {exc}"
    for key in SECRET_ENV_VARS:
        value = os.environ.get(key)
        if value:
            msg = msg.replace(value, f"<{key}>")
    return msg[:500]


def _log_spend(conn: psycopg.Connection, cost: float, run_id: int, info: dict) -> None:
    conn.execute(
        "INSERT INTO spend_log (service, amount_usd, ref) VALUES ('apify', %s, %s)",
        (cost, f"scrape_runs:{run_id} apify_run:{info.get('apify_run_id')}"),
    )
