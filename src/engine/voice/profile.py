"""Voice statistics from the corpus, written to data/voice/stats.json.

These numbers feed the x-humanizer profile mode. The voice_profiles row is
written later, when the profile itself is drafted and approved.
"""
from __future__ import annotations

import json
import re
import statistics
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import psycopg

from .._env import WORKSPACE_ROOT
from ..config import load_settings

STATS_PATH = WORKSPACE_ROOT / "data" / "voice" / "stats.json"

URL = re.compile(r"https?://\S+")
MENTION = re.compile(r"@\w{1,15}")
HASHTAG = re.compile(r"#\w+")
WORD = re.compile(r"[a-z][a-z'\-]*[a-z]|[a-z]")
SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+|\n+")
EMOJI = re.compile(
    "[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F1E6-\U0001F1FF\U00002B00-\U00002BFF]"
)

STOPWORDS = set("""
a about above after again against all am an and any are aren't as at be because been before being
below between both but by can can't cannot could couldn't did didn't do does doesn't doing don't down
during each few for from further had hadn't has hasn't have haven't having he he'd he'll he's her here
here's hers herself him himself his how how's i i'd i'll i'm i've if in into is isn't it it's its itself
let's me more most mustn't my myself no nor not of off on once only or other ought our ours ourselves
out over own same shan't she she'd she'll she's should shouldn't so some such than that that's the their
theirs them themselves then there there's these they they'd they'll they're they've this those through
to too under until up very was wasn't we we'd we'll we're we've were weren't what what's when when's
where where's which while who who's whom why why's with won't would wouldn't you you'd you'll you're
you've your yours yourself yourselves just get got will also like one really now even still im ive dont
thats its u ur rt amp gonna wanna lot much many way go going s t
""".split())


def _words(text: str) -> list[str]:
    clean = URL.sub(" ", MENTION.sub(" ", text.lower().replace("\u2019", "'")))
    return WORD.findall(clean)


def _content_words(text: str) -> list[str]:
    return [w for w in _words(text) if w not in STOPWORDS and len(w) > 2]


def _sentences(text: str) -> list[str]:
    return [s for s in (p.strip() for p in SENTENCE_SPLIT.split(URL.sub("", text))) if _words(s)]


def _pct(n: int, d: int) -> float:
    return round(100.0 * n / d, 1) if d else 0.0


def _summary(values: list[float]) -> dict:
    if not values:
        return {"avg": 0, "median": 0}
    return {"avg": round(statistics.mean(values), 1), "median": round(statistics.median(values), 1)}


def compute(rows: list[dict], all_kinds: dict[str, int], followers: int, tz: str,
            following: list[dict]) -> dict:
    """rows: corpus entries with text, kind, weight, created_at, likes, replies,
    reposts, bookmarks, views, url."""
    texts = [r["text"] for r in rows]
    n = len(texts)
    zone = ZoneInfo(tz)

    first_alpha = [re.search(r"[A-Za-z]", t) for t in texts]
    lower_starts = sum(1 for m in first_alpha if m and m.group().islower())
    emojis = Counter(e for t in texts for e in EMOJI.findall(t))
    sentences = [s for t in texts for s in _sentences(t)]
    content = Counter(w for t in texts for w in _content_words(t))
    bigrams = Counter()
    for t in texts:
        cw = _content_words(t)
        bigrams.update(f"{a} {b}" for a, b in zip(cw, cw[1:]))
    weighted = Counter()
    for r in rows:
        for w in set(_content_words(r["text"])):
            weighted[w] += r["weight"]
    first_words = Counter()
    first_two = Counter()
    for t in texts:
        ws = _words(t)
        if ws:
            first_words[ws[0]] += 1
        if len(ws) > 1:
            first_two[" ".join(ws[:2])] += 1
    hours = Counter(r["created_at"].astimezone(zone).hour for r in rows)
    ranked = sorted(rows, key=lambda r: engagement_row(r, followers), reverse=True)[:15]
    hashtags = Counter(h.lower() for t in texts for h in HASHTAG.findall(t))
    mentions = Counter(m.lower() for t in texts for m in MENTION.findall(t))

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "timezone": tz,
        "followers": followers,
        "tweets_by_kind_all": all_kinds,
        "corpus_by_kind": dict(Counter(r["kind"] for r in rows)),
        "corpus_size": n,
        "chars": _summary([len(t) for t in texts]),
        "words": _summary([len(_words(t)) for t in texts]),
        "sentence_words": _summary([len(_words(s)) for s in sentences]),
        "sentences_per_tweet": round(len(sentences) / n, 2) if n else 0,
        "lowercase_start_pct": _pct(lower_starts, sum(1 for m in first_alpha if m)),
        "emoji": {
            "tweets_with_emoji_pct": _pct(sum(1 for t in texts if EMOJI.search(t)), n),
            "per_tweet": round(sum(emojis.values()) / n, 2) if n else 0,
            "top": emojis.most_common(10),
        },
        "hashtag_tweets_pct": _pct(sum(1 for t in texts if HASHTAG.search(t)), n),
        "top_hashtags": hashtags.most_common(10),
        "em_dash_tweets_pct": _pct(sum(1 for t in texts if "\u2014" in t), n),
        "double_dot_tweets_pct": _pct(sum(1 for t in texts if re.search(r"(?<!\.)\.\.(?!\.)", t)), n),
        "ellipsis_tweets_pct": _pct(sum(1 for t in texts if "..." in t or "\u2026" in t), n),
        "line_break_tweets_pct": _pct(sum(1 for t in texts if "\n" in t), n),
        "blank_line_tweets_pct": _pct(sum(1 for t in texts if "\n\n" in t), n),
        "question_tweets_pct": _pct(sum(1 for t in texts if "?" in t), n),
        "exclamation_tweets_pct": _pct(sum(1 for t in texts if "!" in t), n),
        "link_tweets_pct": _pct(sum(1 for t in texts if URL.search(t)), n),
        "top_words": content.most_common(40),
        "top_bigrams": bigrams.most_common(25),
        "keywords_by_weight": [(w, round(s, 2)) for w, s in weighted.most_common(25)],
        "top_mentions": mentions.most_common(15),
        "opening_words": first_words.most_common(15),
        "opening_two_words": first_two.most_common(15),
        "posting_hours_local": {f"{h:02d}": hours.get(h, 0) for h in range(24)},
        "top_tweets": [
            {"text": r["text"], "kind": r["kind"], "url": r["url"],
             "created_at": r["created_at"].isoformat(),
             "likes": r["likes"], "replies": r["replies"], "reposts": r["reposts"],
             "bookmarks": r["bookmarks"], "views": r["views"],
             "engagement": round(engagement_row(r, followers), 3)}
            for r in ranked
        ],
        "following": {
            "count": len(following),
            "accounts": following,
        },
    }


def engagement_row(r: dict, followers: int) -> float:
    return (r["likes"] + 2 * r["replies"] + 2 * r["reposts"] + 3 * r["bookmarks"]) / max(followers or 0, 1)


def build(conn: psycopg.Connection, path: Path = STATS_PATH) -> dict:
    tz = load_settings()["me"]["timezone"]
    followers = conn.execute("SELECT COALESCE(followers, 0) FROM accounts WHERE role = 'me'").fetchone()[0]
    cols = ["text", "kind", "weight", "created_at", "likes", "replies", "reposts", "bookmarks", "views", "url"]
    rows = [dict(zip(cols, r)) for r in conn.execute(
        """
        SELECT v.text, v.kind, v.weight, t.created_at, t.likes, t.replies, t.reposts,
               t.bookmarks, t.views, t.url
        FROM voice_corpus v JOIN tweets t ON t.tweet_id = v.tweet_id
        ORDER BY t.created_at
        """
    ).fetchall()]
    all_kinds = dict(conn.execute(
        "SELECT t.kind, count(*) FROM tweets t JOIN accounts a ON a.id = t.account_id "
        "WHERE a.role = 'me' GROUP BY 1 ORDER BY 2 DESC"
    ).fetchall())
    following = [
        {"handle": h, "name": n, "followers": f, "bio": b}
        for h, n, f, b in conn.execute(
            "SELECT handle, display_name, followers, bio FROM accounts "
            "WHERE source = 'following_list' ORDER BY followers DESC NULLS LAST"
        ).fetchall()
    ]
    stats = compute(rows, all_kinds, followers, tz, following)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(stats, ensure_ascii=False, indent=2), encoding="utf-8")
    return stats
