"""Build the voice corpus from Nihal's own tweets.

Selection (docs/PRD.md 6.1): posts, threads, articles and quotes at weight 1.0;
replies at voice.reply_weight when voice.include_replies is on; retweets never.
Replies that are only @mentions, or under MIN_REPLY_CHARS once the mentions are
gone, are dropped.

Weight = base * (1 + normalized engagement), where engagement is
(likes + 2*replies + 2*reposts + 3*bookmarks) / max(followers, 1), min-max
normalized to 0..1 across the selected tweets.

The tweets table keeps the original text; only the corpus text (what gets
embedded and shown as an example) has leading @mentions and trailing
media/quote links removed.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import psycopg

from ..config import load_settings
from ..sources.x_load import strip_leading_mentions
from .embeddings import embed

MIN_REPLY_CHARS = 15
BASE_WEIGHTS = {"post": 1.0, "thread": 1.0, "article": 1.0, "quote": 1.0}
TCO = re.compile(r"https://t\.co/\w+")


@dataclass
class Candidate:
    tweet_id: str
    kind: str
    text: str            # original text from tweets
    likes: int
    replies: int
    reposts: int
    bookmarks: int
    linked_urls: tuple[str, ...] = ()   # t.co links that are real links (entities.urls)


def corpus_text(c: Candidate) -> str:
    """Text used for embedding: no leading @mentions on replies, no trailing
    media or quoted-tweet t.co links (real links stay)."""
    text = strip_leading_mentions(c.text) if c.kind == "reply" else c.text
    while True:
        m = re.search(r"\s*(https://t\.co/\w+)\s*$", text)
        if not m or m.group(1) in c.linked_urls:
            break
        text = text[:m.start()]
    return text.strip()


def keep(c: Candidate, include_replies: bool) -> bool:
    if c.kind == "retweet":
        return False
    if c.kind == "reply":
        if not include_replies:
            return False
        bare = TCO.sub("", strip_leading_mentions(c.text)).strip()
        return len(bare) >= MIN_REPLY_CHARS
    return bool(corpus_text(c))


def engagement(c: Candidate, followers: int) -> float:
    return (c.likes + 2 * c.replies + 2 * c.reposts + 3 * c.bookmarks) / max(followers or 0, 1)


def weights(cands: list[Candidate], followers: int, reply_weight: float) -> dict[str, float]:
    raw = {c.tweet_id: engagement(c, followers) for c in cands}
    lo, hi = (min(raw.values()), max(raw.values())) if raw else (0.0, 0.0)
    span = hi - lo
    out = {}
    for c in cands:
        norm = (raw[c.tweet_id] - lo) / span if span > 0 else 0.0
        base = reply_weight if c.kind == "reply" else BASE_WEIGHTS.get(c.kind, 1.0)
        out[c.tweet_id] = base * (1 + norm)
    return out


def fetch_candidates(conn: psycopg.Connection) -> tuple[list[Candidate], int]:
    followers = conn.execute("SELECT COALESCE(followers, 0) FROM accounts WHERE role = 'me'").fetchone()
    if followers is None:
        raise SystemExit("no 'me' account yet: run jobs/scrape_me.py first")
    rows = conn.execute(
        """
        SELECT t.tweet_id, t.kind, t.text, t.likes, t.replies, t.reposts, t.bookmarks,
               COALESCE(ARRAY(SELECT u->>'url' FROM jsonb_array_elements(t.raw->'entities'->'urls') u), '{}')
        FROM tweets t JOIN accounts a ON a.id = t.account_id
        WHERE a.role = 'me'
        ORDER BY t.created_at
        """
    ).fetchall()
    cands = [Candidate(r[0], r[1], r[2], r[3] or 0, r[4] or 0, r[5] or 0, r[6] or 0, tuple(r[7] or ()))
             for r in rows]
    return cands, followers[0]


def build(conn: psycopg.Connection) -> dict:
    voice = load_settings()["voice"]
    cands, followers = fetch_candidates(conn)
    selected = [c for c in cands if keep(c, bool(voice.get("include_replies", True)))]
    w = weights(selected, followers, float(voice.get("reply_weight", 0.5)))
    texts = [corpus_text(c) for c in selected]
    vectors = embed(texts, voice["embedding_model"]) if texts else []

    with conn.cursor() as cur:
        cur.executemany(
            """
            INSERT INTO voice_corpus (tweet_id, text, kind, weight, embedding)
            VALUES (%s, %s, %s, %s, %s)
            ON CONFLICT (tweet_id) DO UPDATE SET
              text = EXCLUDED.text, kind = EXCLUDED.kind,
              weight = EXCLUDED.weight, embedding = EXCLUDED.embedding
            """,
            [(c.tweet_id, text, c.kind, w[c.tweet_id], vec)
             for c, text, vec in zip(selected, texts, vectors)],
        )
    # tweets that no longer qualify leave the corpus (draft rows are untouched)
    removed = conn.execute(
        "DELETE FROM voice_corpus WHERE tweet_id IS NOT NULL AND NOT (tweet_id = ANY(%s))",
        ([c.tweet_id for c in selected],),
    ).rowcount
    conn.commit()

    by_kind: dict[str, int] = {}
    for c in selected:
        by_kind[c.kind] = by_kind.get(c.kind, 0) + 1
    return {"candidates": len(cands), "selected": len(selected), "by_kind": by_kind,
            "removed_stale": removed, "followers": followers}
