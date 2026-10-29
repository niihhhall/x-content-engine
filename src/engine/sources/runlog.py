"""Run any fetch inside a logged `scrape_runs` row, for every backend.

Each run writes a `scrape_runs` row (source, backend, target, status, items,
cost), saves the raw items to data/raw/<source>/<YYYY-MM-DD>/<run_id>.json so
they can be reloaded without paying again, and logs any real cost to
`spend_log`. A failure of any kind closes the row as 'failed' and re-raises.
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
SECRET_ENV_VARS = ("APIFY_TOKEN", "DATABASE_URL", "FF_SERPER_KEY", "FF_PARALLEL_KEY",
                   "FF_TAVILY_KEY", "FF_BRAVE_KEY")
# backend -> spend_log service, for backends that bill per run
SPEND_SERVICE = {"apify": "apify", "firecrawl": "firecrawl"}

Fetch = Callable[[], tuple[list[dict], dict]]


def save_raw(source: str, run_id: int, items: list[dict], run_info: dict, target: str) -> Path:
    day = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    folder = RAW_DIR / source / day
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{run_id}.json"
    payload = {"source": source, "target": target, "scrape_run_id": run_id,
               "run": run_info, "items": items}
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=1, default=str), encoding="utf-8")
    return path


def error_text(exc: BaseException) -> str:
    """Exception type and a short message, with any configured secret masked."""
    msg = f"{type(exc).__name__}: {exc}"
    for key in SECRET_ENV_VARS:
        value = os.environ.get(key)
        if value:
            msg = msg.replace(value, f"<{key}>")
    return msg[:500]


def _ref(info: dict) -> str:
    """Provider run id for the spend_log row, e.g. "apify_run:abc"."""
    if info.get("ref"):
        return str(info["ref"])
    return f"apify_run:{info['apify_run_id']}" if info.get("apify_run_id") else ""


def _log_spend(conn: psycopg.Connection, service: str, cost: float, run_id: int, info: dict) -> None:
    conn.execute(
        "INSERT INTO spend_log (service, amount_usd, ref) VALUES (%s, %s, %s)",
        (service, cost, f"scrape_runs:{run_id} {_ref(info)}".strip()),
    )


def run_logged(conn: psycopg.Connection, source: str, backend: str, target: str,
               fetch: Fetch) -> tuple[list[dict], int, Path]:
    """Run `fetch` inside a logged scrape run. Returns (items, scrape_run_id, raw_path).

    `fetch` returns (items, info). `info["usage_total_usd"]` is the real cost, if
    any; `info["ref"]` or `info["apify_run_id"]` goes into the spend_log row.

    Transactions: this helper takes over `conn`. It commits before `fetch()` runs
    (so the 'running' row is visible), commits after it, and on failure rolls the
    whole connection back before marking the row failed. Pass a connection with
    no pending writes, and do not write through `conn` inside `fetch`.
    """
    run_id = conn.execute(
        "INSERT INTO scrape_runs (source, backend, target, status) "
        "VALUES (%s, %s, %s, 'running') RETURNING id",
        (source, backend, target),
    ).fetchone()[0]
    conn.commit()
    service = SPEND_SERVICE.get(backend)
    info: dict = {}
    try:
        items, info = fetch()
        path = save_raw(source, run_id, items, info, target)
        cost = float(info.get("usage_total_usd") or 0.0)
        conn.execute(
            "UPDATE scrape_runs SET status='ok', items=%s, cost_usd=%s, raw_path=%s, finished_at=now() "
            "WHERE id=%s",
            (len(items), cost, path.relative_to(WORKSPACE_ROOT).as_posix(), run_id),
        )
        if service:
            _log_spend(conn, service, cost, run_id, info)
        conn.commit()
        return items, run_id, path
    except Exception as exc:
        # close the run on any failure, so no row is left at 'running'
        info = getattr(exc, "run_info", None) or info or {}
        cost = float(info.get("usage_total_usd") or 0.0)
        conn.rollback()  # a failed statement leaves the transaction unusable
        conn.execute(
            "UPDATE scrape_runs SET status='failed', error=%s, cost_usd=%s, finished_at=now() WHERE id=%s",
            (error_text(exc), cost, run_id),
        )
        if service and cost:
            _log_spend(conn, service, cost, run_id, info)
        conn.commit()
        raise
