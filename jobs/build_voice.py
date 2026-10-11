"""Phase 1 voice build: corpus + embeddings into voice_corpus, stats into data/voice/stats.json.

    python jobs/build_voice.py

Run after jobs/scrape_me.py. Safe to re-run: corpus rows are upserted by tweet_id.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from engine.db import connect  # noqa: E402
from engine.voice import corpus, profile  # noqa: E402


def main() -> int:
    with connect() as conn:
        result = corpus.build(conn)
        print(f"corpus: {result}")
        stats = profile.build(conn)
        print(f"stats: {stats['corpus_size']} corpus tweets -> {profile.STATS_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
