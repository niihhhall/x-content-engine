#!/usr/bin/env python3
"""Print Phase 1 row counts from Neon (no secrets printed).

    python scripts/db_counts.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from engine.db import connect  # noqa: E402

QUERIES = {
    "accounts (me)": "SELECT count(*) FROM accounts WHERE role = 'me'",
    "accounts (following_list)": "SELECT count(*) FROM accounts WHERE source = 'following_list'",
    "tweets": "SELECT count(*) FROM tweets",
    "tweets distinct ids": "SELECT count(DISTINCT tweet_id) FROM tweets",
    "tweets by kind": "SELECT string_agg(kind || '=' || n, ', ' ORDER BY kind) FROM "
                      "(SELECT kind, count(*) n FROM tweets GROUP BY kind) k",
    "voice_corpus": "SELECT count(*) FROM voice_corpus",
    "voice_corpus with embedding": "SELECT count(*) FROM voice_corpus WHERE embedding IS NOT NULL",
    "voice_corpus by kind": "SELECT string_agg(kind || '=' || n, ', ' ORDER BY kind) FROM "
                            "(SELECT kind, count(*) n FROM voice_corpus GROUP BY kind) k",
    "voice_corpus weight min/max": "SELECT round(min(weight)::numeric, 3) || ' / ' || round(max(weight)::numeric, 3) FROM voice_corpus",
    "voice_profiles": "SELECT count(*) FROM voice_profiles",
    "scrape_runs": "SELECT string_agg(id || ':' || source || ':' || status || ':' || items || ':$' || cost_usd, ', ' ORDER BY id) FROM scrape_runs",
    "spend_log apify total": "SELECT COALESCE(sum(amount_usd), 0) FROM spend_log WHERE service = 'apify'",
}


def main() -> int:
    with connect() as conn:
        for label, sql in QUERIES.items():
            print(f"{label:<30} {conn.execute(sql).fetchone()[0]}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
