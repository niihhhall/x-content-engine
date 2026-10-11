"""Load scraped X items into `accounts` and `tweets`. Every write is an upsert."""
from __future__ import annotations

import csv
import re
from datetime import datetime
from pathlib import Path
from typing import Iterable

import psycopg
from psycopg.types.json import Jsonb

from .._env import WORKSPACE_ROOT

EXPORT_DIR = WORKSPACE_ROOT / "data" / "exports"
X_DATE_FORMAT = "%a %b %d %H:%M:%S %z %Y"   # 'Wed Oct 07 10:12:55 +0000 2026'
LEADING_MENTIONS = re.compile(r"^(?:@\w{1,15}\s*)+")


def parse_x_date(value: str) -> datetime:
    return datetime.strptime(value, X_DATE_FORMAT)


def full_text(item: dict) -> str:
    """Long (note) tweets can carry the untruncated text in noteTweet."""
    text = item.get("text") or ""
    note = (item.get("noteTweet") or {}).get("text") or ""
    return note if len(note) > len(text) else text


def strip_leading_mentions(text: str) -> str:
    return LEADING_MENTIONS.sub("", text).strip()


def is_article(item: dict) -> bool:
    return bool(item.get("article")) or item.get("type") == "article"


def classify_kinds(items: Iterable[dict], my_user_id: str) -> dict[str, str]:
    """Map tweet id -> kind (post, thread, reply, quote, retweet, article).

    A self-thread is a chain of my own replies running back, hop by hop, to a
    non-reply post of mine (the conversation root). Both the head (id ==
    conversationId) and every continuation are 'thread'. If any hop is someone
    else's tweet or my reply to someone else, the chain is a conversation, not
    a thread, and my replies in it stay 'reply'.
    """
    items = [i for i in items if i.get("id")]
    by_id = {i["id"]: i for i in items}
    my_user_id = str(my_user_id)

    def replies_to_me(i: dict) -> bool:
        return bool(i.get("isReply")) and str(i.get("inReplyToUserId") or "") == my_user_id

    def self_thread_continuation(i: dict) -> bool:
        if not replies_to_me(i):
            return False
        conv = i.get("conversationId")
        parent_id, seen = i.get("inReplyToId"), {i["id"]}
        while parent_id and parent_id not in seen:
            parent = by_id.get(parent_id)
            if parent is None:
                # a hop is missing from the scrape, so the chain cannot be
                # checked: count it only if the reply carries no leading @mentions
                return (i.get("displayTextRange") or [0])[0] == 0
            if parent_id == conv:
                return not parent.get("isReply")
            if not replies_to_me(parent):
                return False
            seen.add(parent_id)
            parent_id = parent.get("inReplyToId")
        return False

    continuations = {i["id"] for i in items if self_thread_continuation(i)}
    heads = {i.get("conversationId") for i in items if i["id"] in continuations}

    kinds: dict[str, str] = {}
    for i in items:
        tid = i["id"]
        if i.get("isRetweet"):
            kinds[tid] = "retweet"
        elif is_article(i):
            kinds[tid] = "article"
        elif tid in continuations or (tid in heads and not i.get("isReply")):
            kinds[tid] = "thread"
        elif i.get("isQuoteStatus"):
            kinds[tid] = "quote"
        elif i.get("isReply"):
            kinds[tid] = "reply"
        else:
            kinds[tid] = "post"
    return kinds


def account_conflict_target(user: dict) -> str:
    """The stable X user id when the scrape has it (survives a rename), else the handle."""
    return "x_user_id" if user.get("id") not in (None, "") else "handle"


def upsert_account(conn: psycopg.Connection, user: dict, role: str, source: str) -> int:
    """Insert or refresh an account. An existing role is kept unless this is 'me',
    so manual review decisions (competitor, ignored) survive a re-scrape.
    Keyed on x_user_id when present, so a renamed account updates its handle."""
    bio = user.get("description") or (user.get("profile_bio") or {}).get("description")
    target = account_conflict_target(user)
    key_update = ("handle = EXCLUDED.handle" if target == "x_user_id"
                  else "x_user_id = COALESCE(EXCLUDED.x_user_id, accounts.x_user_id)")
    x_user_id = str(user["id"]) if target == "x_user_id" else None
    return conn.execute(
        f"""
        INSERT INTO accounts (x_user_id, handle, display_name, bio, followers, following,
                              tweet_count, role, source, last_scraped_at, raw)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, now(), %s)
        ON CONFLICT ({target}) DO UPDATE SET
          {key_update},
          display_name = EXCLUDED.display_name,
          bio = EXCLUDED.bio,
          followers = EXCLUDED.followers,
          following = EXCLUDED.following,
          tweet_count = EXCLUDED.tweet_count,
          role = CASE WHEN EXCLUDED.role = 'me' THEN 'me' ELSE accounts.role END,
          source = COALESCE(accounts.source, EXCLUDED.source),
          last_scraped_at = now(),
          raw = EXCLUDED.raw,
          updated_at = now()
        RETURNING id
        """,
        (x_user_id, user["username"], user.get("name"), bio,
         user.get("followers"), user.get("following"), user.get("statusesCount"),
         role, source, Jsonb(user)),
    ).fetchone()[0]


def load_my_tweets(conn: psycopg.Connection, items: list[dict]) -> dict[str, int]:
    """Upsert Nihal's account and every tweet. Returns counts per kind."""
    items = [i for i in items if isinstance(i, dict) and i.get("id")]
    if not items:
        return {}
    me = items[0]["author"]
    account_id = upsert_account(conn, me, "me", "self")
    kinds = classify_kinds(items, me["id"])
    counts: dict[str, int] = {}
    for kind in kinds.values():
        counts[kind] = counts.get(kind, 0) + 1
    # one pipelined batch instead of a round-trip per tweet
    with conn.cursor() as cur:
        cur.executemany(
            """
            INSERT INTO tweets (tweet_id, account_id, kind, text, conversation_id, in_reply_to_id,
                                url, lang, created_at, likes, reposts, replies, quotes,
                                bookmarks, views, raw, scraped_at)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, now())
            ON CONFLICT (tweet_id) DO UPDATE SET
              kind = EXCLUDED.kind,
              text = EXCLUDED.text,
              likes = EXCLUDED.likes,
              reposts = EXCLUDED.reposts,
              replies = EXCLUDED.replies,
              quotes = EXCLUDED.quotes,
              bookmarks = EXCLUDED.bookmarks,
              views = EXCLUDED.views,
              raw = EXCLUDED.raw,
              scraped_at = now()
            """,
            [(i["id"], account_id, kinds[i["id"]], full_text(i), i.get("conversationId"),
              i.get("inReplyToId"), i.get("url"), i.get("lang"), parse_x_date(i["createdAt"]),
              i.get("likeCount") or 0, i.get("retweetCount") or 0, i.get("replyCount") or 0,
              i.get("quoteCount") or 0, i.get("bookmarkCount") or 0, i.get("viewCount"),
              Jsonb(i)) for i in items],
        )
    conn.commit()
    return counts


def load_following(conn: psycopg.Connection, users: list[dict]) -> int:
    n = 0
    for u in users:
        if not isinstance(u, dict) or not u.get("username") or u.get("resultType", "user") != "user":
            continue
        upsert_account(conn, u, "candidate", "following_list")
        n += 1
    conn.commit()
    return n


def export_following(conn: psycopg.Connection, path: Path = EXPORT_DIR / "following.csv") -> Path:
    rows = conn.execute(
        "SELECT handle, display_name, followers, following, tweet_count, bio, role "
        "FROM accounts WHERE source = 'following_list' ORDER BY followers DESC NULLS LAST"
    ).fetchall()
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["handle", "name", "followers", "following", "tweet_count", "bio", "role"])
        w.writerows(rows)
    return path
