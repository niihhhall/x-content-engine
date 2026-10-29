"""plan - decide which search lanes may run, book them, and remember how they did.

One small JSON file (run/lanes.json) holds, per lane: uses today, uses this hour,
last use time, rest-until time. Every read-change-write runs under a cross-process
file lock, so the CLI and the warm helper never spend the same slot.

Rules for one search (LANES order = priority):
  1. skip a lane that needs a key we lack, cannot do page 2, is resting,
     is over its day/hour cap, or was used less than gap_s seconds ago
  2. take one strong lane (tier A); if it is keyless or a page copy, take a
     second tier-A lane too, so one failure does not sink the search
  3. add one weak lane (tier B) to fill gaps

Rest after a failure (growing rests double per failure in a row, with jitter):
  page copy, any block / junk / empty answer  -> 24 h
  any lane, quota used up or key refused       -> 24 h
  API lane, too many requests (429)            -> 10 min, doubling, at most 6 h
  any lane, slower than its wait time          -> no rest for the first 2; the wait time
                                                  doubles instead (TCP rule, RFC 6298). From
                                                  the 3rd in a row: 2 min, doubling, at most 24 h
A lane that answers in time teaches its wait time (smoothed mean + 6 x deviation, 1.5-6 s).
Never raises.
"""
import contextlib
import json
import os
import random
import re
import time

from . import RUN_DIR, govern
from .engines import LANES, keys

PATH = os.path.join(RUN_DIR, "lanes.json")
LOCK_WAIT = 0.4
DAY, SHORT, SLOW, CAP_429, SLOW_STREAK = 86400, 600, 120, 21600, 3
RTO_LO, RTO_HI, RTO_INIT = 1.5, 6.0, 3.0
_BLOCK = re.compile(r"\b(202|403|429)\b|captcha|blocked", re.I)              # the site said stop
_JUNK = re.compile(r"irrelevant|no results", re.I)                         # odd answer, not a block
_QUOTA = re.compile(r"\b(401|402|403|432)\b|quota|credit", re.I)
_WAIT = re.compile(r"\(wait (\d+)s\)")


# ---- state file -----------------------------------------------------------------

def _lock_file(fh):
    if os.name == "nt":
        import msvcrt
        fh.seek(0)
        msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


def _unlock_file(fh):
    try:
        if os.name == "nt":
            import msvcrt
            fh.seek(0)
            msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
    except OSError:
        pass


def snapshot():
    """Read-only copy of the state (no lock needed for a glance)."""
    try:
        with open(PATH, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


@contextlib.contextmanager
def locked():
    """Yield the state dict (lane name -> record), saved on exit. None if busy."""
    fh = None
    try:
        os.makedirs(os.path.dirname(PATH), exist_ok=True)
        fh = open(PATH + ".lock", "a+")
        end = time.monotonic() + LOCK_WAIT
        while True:
            try:
                _lock_file(fh)
                break
            except OSError:
                if time.monotonic() > end:
                    fh.close()
                    fh = None
                    break
                time.sleep(0.01)
    except Exception:
        fh = None
    if fh is None:
        yield None
        return
    try:
        data = snapshot()
        yield data
        try:
            tmp = PATH + ".%d.tmp" % os.getpid()
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f)
            os.replace(tmp, PATH)
        except Exception:
            pass
    finally:
        _unlock_file(fh)
        fh.close()


def record(data, name):
    rec = data.get(name)
    if not isinstance(rec, dict):
        rec = data[name] = {}
    return rec


# ---- caps, pace, rest (pure functions over one lane record) -----------------------

def _slots(now):
    t = time.gmtime(now)
    return time.strftime("%Y-%m-%d", t), time.strftime("%Y-%m-%dT%H", t)


def _n(rec, key):
    """A non-negative counter or timestamp from a record; damaged values read as 0."""
    return govern.num(rec.get(key), 0.0, 0.0, 1e12)


def left(rec, lane, now=None):
    """Uses left right now: the smaller of the day and hour caps."""
    day, hour = _slots(time.time() if now is None else now)
    used_d = _n(rec, "d") if rec.get("day") == day else 0
    used_h = _n(rec, "h") if rec.get("hour") == hour else 0
    return max(0, min(lane.day_cap - used_d, lane.hour_cap - used_h))


def spend(rec, now=None):
    now = time.time() if now is None else now
    day, hour = _slots(now)
    rec["d"] = (_n(rec, "d") if rec.get("day") == day else 0) + 1
    rec["h"] = (_n(rec, "h") if rec.get("hour") == hour else 0) + 1
    rec["day"], rec["hour"], rec["last"] = day, hour, now


def paced(rec, lane, now=None):
    """True when the minimum gap since the last use has passed."""
    return (time.time() if now is None else now) - _n(rec, "last") >= lane.gap_s


def awake(rec, now=None):
    """True when the lane is not resting."""
    return (time.time() if now is None else now) >= _n(rec, "rest")


def _jitter(secs, rand):
    """Equal jitter: half fixed, half random, so clients do not return in step."""
    return secs * (0.5 + 0.5 * min(1.0, max(0.0, rand())))


def rest_for(lane, why, streak=1, rand=random.random):
    """Seconds to rest after this failure (0 = no rest). `streak` = failures in a row.

    slow          : none for the first 2 (the wait time grows instead), then 120 s x 2^(n-3)
    page copy     : block (202 / 403 / 429 / captcha) -> 24 h (site terms, never hurry back)
                    junk or empty answer -> 600 s x 2^(n-1), at most 24 h (one odd page is
                    not a block; measured: Bing gave 0 then 10 results on two calls a minute apart)
    quota / key   : 24 h
    429 on an API : 600 s x 2^(n-1), at most 6 h
    All growing rests carry jitter."""
    why, streak = why or "", max(1, int(streak))
    if why == "too slow":
        if streak < SLOW_STREAK:
            return 0
        return _jitter(min(DAY, SLOW * 2 ** (streak - SLOW_STREAK)), rand)
    if lane.kind == "scrape":
        if _BLOCK.search(why):
            return DAY
        return _jitter(min(DAY, SHORT * 2 ** (streak - 1)), rand) if _JUNK.search(why) else 0
    if _QUOTA.search(why):
        return DAY
    if re.search(r"\b429\b", why):
        return _jitter(min(CAP_429, SHORT * 2 ** (streak - 1)), rand)
    return 0


def server_wait(why):
    """The server's own Retry-After, carried in the reason as '(wait Ns)'. 0 if none.
    Used as a floor only: it can make a rest longer, never shorter. At most one day."""
    m = _WAIT.search(why or "")
    return min(DAY, int(m.group(1)[:9])) if m else 0


def rest(rec, secs, now=None):
    if secs > 0:
        rec["rest"] = max(_n(rec, "rest"), (time.time() if now is None else now) + secs)


# ---- the three calls search.py makes ----------------------------------------------

def pick(first=0):
    """Book the best free lanes for one search. Returns [(lane, key), ...]."""
    try:
        have = keys()
        with locked() as st:
            if st is None:
                return []
            chosen, strong, weak, lead_kind = [], 0, False, ""
            for lane in LANES:
                key = have.get(lane.key_name, "") if lane.key_name else ""
                if (lane.kind == "key" and not key) or (first and not lane.pages):
                    continue
                rec = record(st, lane.name)
                if not (awake(rec) and left(rec, lane) > 0 and paced(rec, lane)):
                    continue
                if lane.tier == "A":
                    if strong >= 2 or lead_kind == "key":
                        continue
                    strong += 1
                    lead_kind = lead_kind or lane.kind
                elif weak:
                    continue
                else:
                    weak = True
                spend(rec)
                chosen.append((lane, key))
            return chosen
    except Exception:
        return []


def _num(v, default):
    """A finite number from a stored value; anything else (text, NaN, inf, bool) reads as `default`."""
    return default if isinstance(v, bool) else govern.num(v, default)


def rto_of(lane, snap=None):
    """Seconds to wait for this lane: learned from its real answer times (RFC 6298)."""
    rec = (snap if snap is not None else snapshot()).get(lane.name)
    cur = _num(rec.get("rto") if isinstance(rec, dict) else None, RTO_INIT)
    return min(RTO_HI, max(RTO_LO, cur))


def settle(events):
    """Record outcomes of one search under a single lock.

    ("ok", lane, seconds)           answered in time -> update smoothed time, clear the streak
    ("fail", lane, why, waited)     blocked / junk / slow -> grow the wait, count the streak, rest
    Never raises."""
    try:
        with locked() as st:
            if st is None:
                return
            for ev in events:
                lane, rec = ev[1], record(st, ev[1].name)
                if ev[0] == "ok":
                    s, v = govern.rto_update(rec.get("srtt"), rec.get("rttvar"), ev[2])
                    rec.update(srtt=s, rttvar=v, rto=govern.rto(s, v, RTO_LO, RTO_HI), fails=0)
                    continue
                why = str(ev[2])
                waited = govern.num(ev[3], 0.0, 0.0, 3600.0) if len(ev) > 3 else 0.0
                rec["fails"] = int(min(30, _num(rec.get("fails"), 0) + 1))
                if why == "too slow":
                    rec["rto"] = govern.rto_backoff(max(_num(rec.get("rto"), RTO_INIT), waited), RTO_HI)
                rest(rec, max(rest_for(lane, why, rec["fails"]), server_wait(why)))
    except Exception:
        pass


def report(lane, why, waited=0.0):
    settle([("fail", lane, why, waited)])


# ---- learned share of useful pages (one Beta belief, kept beside the lanes) ------------

def hit():
    """(a, b) of the Beta belief about how often an opened page is useful."""
    rec = snapshot().get("_hit")
    a, b = (_num(rec.get("a"), 0), _num(rec.get("b"), 0)) if isinstance(rec, dict) else (0, 0)
    return govern.beta_update(a, b, 0, 0) if a > 0 and b > 0 else govern.PRIOR


def hit_learn(useful, wasted):
    useful, wasted = govern.num(useful, 0.0, 0.0, 1e6), govern.num(wasted, 0.0, 0.0, 1e6)
    if useful + wasted < 5:                     # too few pages to say anything
        return
    try:
        with locked() as st:
            if st is not None:
                rec = record(st, "_hit")
                a, b = _num(rec.get("a"), govern.PRIOR[0]), _num(rec.get("b"), govern.PRIOR[1])
                rec["a"], rec["b"] = govern.beta_update(a, b, useful, wasted)
    except Exception:
        pass


def status():
    """Per lane: ready / resting / capped / no key, uses left, learned wait time."""
    have, snap, now, out = keys(), snapshot(), time.time(), {}
    for lane in LANES:
        rec = snap.get(lane.name) if isinstance(snap.get(lane.name), dict) else {}
        if lane.kind == "key" and not have.get(lane.key_name):
            s = "no key"
        elif not awake(rec, now):
            s = "resting %d min" % ((_n(rec, "rest") - now) // 60 + 1)
        elif left(rec, lane, now) <= 0:
            s = "capped"
        else:
            s = "ready"
        out[lane.name] = {"state": s, "left": left(rec, lane, now), "kind": lane.kind,
                          "wait_s": round(rto_of(lane, snap), 2)}
    return out
