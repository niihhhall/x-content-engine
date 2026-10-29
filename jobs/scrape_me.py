"""Phase 1 scrape: Nihal's full tweet history and his following list.

    python jobs/scrape_me.py              # scrape through Apify (paid), then load
    python jobs/scrape_me.py --from-raw   # reload the newest raw files, no Apify cost

Safe to re-run: accounts and tweets are upserted, never duplicated. Each paid
run adds one scrape_runs row and one spend_log row.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from engine.apify_client import ApifyClient  # noqa: E402
from engine.config import my_handle  # noqa: E402
from engine.db import connect  # noqa: E402
from engine.sources.x_apify import latest_raw, load_raw, run_scrape  # noqa: E402
from engine.sources.x_load import export_following, load_following, load_my_tweets  # noqa: E402

TWEETS_CAP_USD = 0.50
FOLLOWING_CAP_USD = 0.10
# statusesCount minus this many is still a full history (deleted/withheld tweets)
EXPECTED_SHORTFALL = 0.8


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--from-raw", action="store_true", help="reload the newest raw files instead of scraping")
    args = ap.parse_args()

    # the handle is only needed for a paid scrape, so --from-raw works without X_HANDLE
    handle = None if args.from_raw else my_handle()
    client = ApifyClient(timeout=120)
    with connect() as conn:
        if args.from_raw:
            tweets_path, following_path = latest_raw("x_me"), latest_raw("x_following")
            if not tweets_path or not following_path:
                print("no raw files yet: run without --from-raw first")
                return 1
            tweets, following = load_raw(tweets_path), load_raw(following_path)
            print(f"loaded raw: {tweets_path.name} ({len(tweets)}), {following_path.name} ({len(following)})")
        else:
            tweets, run_id, path = run_scrape(
                conn, "x_me", handle, lambda: client.fetch_full_history(handle, max_charge_usd=TWEETS_CAP_USD))
            print(f"x_me run {run_id}: {len(tweets)} tweets -> {path}")
            expected = (tweets[0]["author"].get("statusesCount") or 0) if tweets else 0
            if expected and len(tweets) < expected * EXPECTED_SHORTFALL:
                # /with_replies came back short: try X search once and merge
                more, run_id, path = run_scrape(
                    conn, "x_me", handle, lambda: client.fetch_history_by_search(handle, max_charge_usd=TWEETS_CAP_USD))
                print(f"x_me fallback run {run_id}: {len(more)} tweets -> {path}")
                tweets = list({t["id"]: t for t in tweets + more if t.get("id")}.values())
            following, run_id, path = run_scrape(
                conn, "x_following", handle, lambda: client.fetch_following(handle, max_charge_usd=FOLLOWING_CAP_USD))
            print(f"x_following run {run_id}: {len(following)} accounts -> {path}")

    # fresh connection for the load: Neon's pooler can drop one left idle during a scrape
    with connect() as conn:
        kinds = load_my_tweets(conn, tweets)
        n_following = load_following(conn, following)
        csv_path = export_following(conn)
        print(f"tweets by kind: {kinds}")
        print(f"following accounts loaded: {n_following}; exported {csv_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
