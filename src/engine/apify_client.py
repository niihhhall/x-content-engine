"""Apify read client for the X Content Engine.

Given a handle or a niche query, pull tweets with their author and engagement:
the user's own history (voice corpus) and approved competitors' tweets. Uses the run-sync-get-dataset-items endpoint (one HTTP
request, no polling).

Auth: APIFY_TOKEN env var (or constructor arg). Get one at
https://console.apify.com/account/integrations (free tier included).

Actor (verified live 2026-07-14): xquik/x-tweet-scraper. Accepts twitterHandles,
searchTerms, startUrls (tweet/profile/search URLs), or tweetIds, and returns
tweets with author {userName, followers}, likeCount, replyCount, viewCount,
conversationId, isReply, createdAt. ~$0.15 per 1,000 tweets, no cookies.

What X does NOT expose reliably: the list of who LIKED a tweet (X gates
like-visibility). The engagement signal here is REPLIERS and tweet performance,
not likers. That is a platform wall, not a client limitation.

Caching: in-process LRU (256 entries, 6h TTL). force_refresh=True to bypass.
Retries transient 429/5xx (3 attempts, exponential backoff + jitter).

Batch jobs (full history, following list) use run_actor(): it starts the run
async, polls it, and reads usageTotalUsd so the real cost can be logged. The
token travels in the Authorization header, never in a URL, so it cannot leak
into an exception message or a log line.
"""
from __future__ import annotations
import os
import random
import time
from collections import OrderedDict
from typing import Any, Optional

import requests
from ._env import load_env

ACTOR = "xquik~x-tweet-scraper"
FOLLOWER_ACTOR = "xquik~x-follower-scraper"
RUN_SYNC = "https://api.apify.com/v2/acts/{actor}/run-sync-get-dataset-items"
RUN_START = "https://api.apify.com/v2/acts/{actor}/runs"
RUN_STATUS = "https://api.apify.com/v2/actor-runs/{run_id}"
RUN_ABORT = "https://api.apify.com/v2/actor-runs/{run_id}/abort"
DATASET_ITEMS = "https://api.apify.com/v2/datasets/{dataset_id}/items"
TERMINAL_STATUSES = {"SUCCEEDED", "FAILED", "ABORTED", "TIMED-OUT"}
RETRYABLE_STATUSES = {429, 500, 502, 503, 504}
CACHE_MAX_ENTRIES = 256
CACHE_TTL_SECONDS = 6 * 60 * 60
SIGNUP_URL = "https://console.apify.com/account/integrations"


class ApifyError(RuntimeError):
    pass


class ApifyAuthError(ApifyError):
    """No token configured. Message explains the free path + paste fallback."""


def _retry(attempts: int = 3, base_delay: float = 0.6):
    def decorator(fn):
        def wrapper(*args, **kwargs):
            last: Optional[Exception] = None
            for i in range(attempts):
                try:
                    return fn(*args, **kwargs)
                except ApifyError as e:
                    if getattr(e, "status", None) not in RETRYABLE_STATUSES or i == attempts - 1:
                        raise
                    last = e
                    time.sleep(base_delay * (2 ** i) + random.uniform(0, 0.3))
            if last:
                raise last
        return wrapper
    return decorator


def _tweet(t: dict) -> dict:
    au = t.get("author") or {}
    handle = au.get("username") or au.get("userName") or au.get("screen_name")
    return {
        "id": t.get("id"),
        "text": t.get("text") or t.get("fullText"),
        "author": handle,
        "author_name": au.get("name"),
        "author_followers": au.get("followers"),
        "likes": t.get("likeCount", 0),
        "replies": t.get("replyCount", 0),
        "reposts": t.get("retweetCount", t.get("quoteCount", 0)),
        "views": t.get("viewCount"),
        "is_reply": t.get("isReply", False),
        "conversation_id": t.get("conversationId"),
        "created_at": t.get("createdAt"),
        "url": (f"https://x.com/{handle}/status/{t.get('id')}"
                if handle and t.get("id") else None),
    }


class ApifyClient:
    def __init__(self, token: Optional[str] = None, timeout: int = 120):
        load_env()
        self.token = token or os.environ.get("APIFY_TOKEN")
        self.timeout = timeout
        self._cache: "OrderedDict[str, tuple[float, Any]]" = OrderedDict()

    def _require(self) -> str:
        if not self.token:
            raise ApifyAuthError(
                "No APIFY_TOKEN set. Get one free at "
                f"{SIGNUP_URL}. Or paste the tweets/replies you already have and "
                "the skill will run the same analysis on them."
            )
        return self.token

    def _cget(self, k):
        h = self._cache.get(k)
        if h and (time.time() - h[0]) < CACHE_TTL_SECONDS:
            self._cache.move_to_end(k)
            return h[1]
        return None

    def _cput(self, k, v):
        self._cache[k] = (time.time(), v)
        self._cache.move_to_end(k)
        while len(self._cache) > CACHE_MAX_ENTRIES:
            self._cache.popitem(last=False)

    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self._require()}"}

    @_retry()
    def _request(self, method: str, url: str, **kwargs) -> Any:
        try:
            r = requests.request(method, url, headers=self._headers(),
                                 timeout=self.timeout, **kwargs)
        except requests.RequestException as e:
            # type name only: requests messages can echo the URL
            err = ApifyError(f"network error: {type(e).__name__}"); err.status = 503; raise err
        if r.status_code >= 400:
            err = ApifyError(f"Apify returned {r.status_code}: {r.text[:200]}")
            err.status = r.status_code; raise err
        return r.json()

    @staticmethod
    def _check_items(data: Any) -> list[dict]:
        if not isinstance(data, list):
            raise ApifyError(f"unexpected response shape: {str(data)[:150]}")
        # the actor emits a single diagnostic object when the input is empty/invalid
        if data and isinstance(data[0], dict) and data[0].get("resultType") == "diagnostic":
            raise ApifyError(f"actor diagnostic: {data[0].get('message')}")
        return data

    def _run(self, payload: dict, actor: str = ACTOR) -> list[dict]:
        data = self._request("POST", RUN_SYNC.format(actor=actor), json=payload)
        return self._check_items(data)

    @staticmethod
    def _run_info(run: dict) -> dict:
        return {
            "apify_run_id": run.get("id"),
            "status": run.get("status"),
            "status_message": run.get("statusMessage"),
            "usage_total_usd": float(run.get("usageTotalUsd") or 0.0),
            "dataset_id": run.get("defaultDatasetId"),
            "started_at": run.get("startedAt"),
            "finished_at": run.get("finishedAt"),
        }

    def run_actor(self, payload: dict, actor: str = ACTOR, max_charge_usd: float = 0.10,
                  poll_seconds: float = 5.0, max_wait_seconds: float = 900) -> tuple[list[dict], dict]:
        """Start an async run, wait for it, return (items, run_info).

        run_info carries the Apify run id, status and the real usageTotalUsd.
        The spend cap goes to Apify as maxTotalChargeUsd, so a run can never
        cost more than max_charge_usd.
        """
        run = self._request("POST", RUN_START.format(actor=actor), json=payload,
                            params={"maxTotalChargeUsd": max_charge_usd})["data"]
        deadline = time.time() + max_wait_seconds
        while run.get("status") not in TERMINAL_STATUSES:
            if time.time() > deadline:
                # stop the run so it cannot keep billing, then read what it cost
                last_status = run.get("status")
                try:
                    self._request("POST", RUN_ABORT.format(run_id=run["id"]))
                except ApifyError:
                    pass  # it may have just finished; the status read below tells us
                time.sleep(2)
                info = self._run_info(
                    self._request("GET", RUN_STATUS.format(run_id=run["id"]))["data"])
                err = ApifyError(f"run {info['apify_run_id']} still {last_status} after "
                                 f"{max_wait_seconds}s, aborted (now {info['status']})")
                err.run_info = info
                raise err
            time.sleep(poll_seconds)
            run = self._request("GET", RUN_STATUS.format(run_id=run["id"]))["data"]
        # usage is settled a moment after the run ends; read it once more
        time.sleep(2)
        run = self._request("GET", RUN_STATUS.format(run_id=run["id"]))["data"]
        info = self._run_info(run)
        if run.get("status") != "SUCCEEDED":
            err = ApifyError(f"run {info['apify_run_id']} ended {info['status']}: {info['status_message']}")
            err.run_info = info
            raise err
        items = self._request("GET", DATASET_ITEMS.format(dataset_id=info["dataset_id"]),
                              params={"clean": "true", "format": "json"})
        items = [i for i in self._check_items(items) if isinstance(i, dict)]
        return items, info

    # ---- batch methods (real cost reported) ----
    def fetch_full_history(self, handle: str, max_items: int = 2000,
                           max_charge_usd: float = 0.50) -> tuple[list[dict], dict]:
        """Every tweet the handle wrote: posts, threads, replies, quotes and
        reposts, read from the profile's /with_replies tab."""
        h = handle.lstrip("@")
        return self.run_actor({
            "startUrls": [f"https://x.com/{h}/with_replies"],
            "respectProfileSubpages": True,
            "maxItems": max_items,
            "outputVariant": "rich",
        }, ACTOR, max_charge_usd)

    def fetch_history_by_search(self, handle: str, max_items: int = 2000,
                                max_charge_usd: float = 0.50) -> tuple[list[dict], dict]:
        """Fallback for fetch_full_history: X search for from:<handle>."""
        h = handle.lstrip("@")
        return self.run_actor({
            "searchTerms": [f"from:{h}"],
            "queryType": "Latest",
            "maxItems": max_items,
            "outputVariant": "rich",
        }, ACTOR, max_charge_usd)

    def fetch_following(self, handle: str, max_items: int = 1000,
                        max_charge_usd: float = 0.10) -> tuple[list[dict], dict]:
        """Accounts the handle follows, with full profile fields."""
        h = handle.lstrip("@")
        return self.run_actor({
            "twitterHandles": [h],
            "relation": "following",
            "maxItems": max_items,
            "outputMode": "full",
        }, FOLLOWER_ACTOR, max_charge_usd)

    # ---- public read methods ----
    def fetch_user_tweets(self, handle: str, max_items: int = 30,
                          force_refresh: bool = False) -> list[dict]:
        """A handle's recent tweets (self or competitor). Verified path."""
        h = handle.lstrip("@")
        ck = f"user:{h}:{max_items}"
        if not force_refresh and (c := self._cget(ck)) is not None:
            return c
        # No queryType here: the actor ignores it for account timelines.
        rows = self._run({"twitterHandles": [h], "maxItems": max_items}, ACTOR)
        out = [_tweet(t) for t in rows if isinstance(t, dict) and t.get("id")]
        self._cput(ck, out)
        return out

    QUERY_TYPES = ("Top", "Latest", "Latest + Top")

    def fetch_niche_top(self, query: str, max_items: int = 30, sort: str = "Top",
                        force_refresh: bool = False) -> list[dict]:
        """Top/latest tweets for a niche query. Search reliability on X varies;
        prefer fetch_user_tweets on known accounts when search returns nothing.

        `sort` is one of QUERY_TYPES and reaches the actor as `queryType`. The
        actor silently ignores unknown keys (a `sort` key would run every search
        as Latest), so scripts/check_actor_inputs.py verifies the keys against
        the actor's schema.
        """
        if sort not in self.QUERY_TYPES:
            raise ValueError(f"sort must be one of {self.QUERY_TYPES}, got {sort!r}")
        ck = f"search:{query}:{max_items}:{sort}"
        if not force_refresh and (c := self._cget(ck)) is not None:
            return c
        rows = self._run({"searchTerms": [query], "maxItems": max_items, "queryType": sort}, ACTOR)
        out = [_tweet(t) for t in rows if isinstance(t, dict) and t.get("id")]
        self._cput(ck, out)
        return out

    def fetch_tweet_replies(self, tweet_url: str, max_items: int = 50,
                           force_refresh: bool = False) -> list[dict]:
        """Replies on a tweet (the X engagement signal, since likers are gated).
        Pulls the conversation via the tweet URL and keeps the replies."""
        ck = f"replies:{tweet_url}:{max_items}"
        if not force_refresh and (c := self._cget(ck)) is not None:
            return c
        rows = self._run({"startUrls": [tweet_url], "maxItems": max_items}, ACTOR)
        out = [_tweet(t) for t in rows if isinstance(t, dict) and t.get("id") and t.get("isReply")]
        self._cput(ck, out)
        return out


if __name__ == "__main__":
    import json as _json
    print(_json.dumps(ApifyClient().fetch_user_tweets("naval", 3), indent=2))
