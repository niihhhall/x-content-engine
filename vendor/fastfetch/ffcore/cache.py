"""cache - tiny disk cache, 1 hour. Never raises."""
import hashlib
import json
import os
import time

from . import CACHE_DIR

TTL = 3600


def _path(key):
    return os.path.join(CACHE_DIR, hashlib.sha1(key.encode("utf-8")).hexdigest() + ".json")


def get(key):
    try:
        p = _path(key)
        if time.time() - os.path.getmtime(p) < TTL:
            with open(p, encoding="utf-8") as f:
                return json.load(f)
    except Exception:
        pass
    return None


def put(key, value):
    try:
        os.makedirs(CACHE_DIR, exist_ok=True)
        tmp = _path(key) + ".%d.tmp" % os.getpid()
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(value, f, ensure_ascii=False)
        os.replace(tmp, _path(key))
    except Exception:
        pass


def sweep():
    """Delete expired entries and stray temp files."""
    try:
        now = time.time()
        for n in os.listdir(CACHE_DIR):
            p = os.path.join(CACHE_DIR, n)
            if now - os.path.getmtime(p) > TTL or (n.endswith(".tmp") and now - os.path.getmtime(p) > 60):
                os.remove(p)
    except Exception:
        pass
