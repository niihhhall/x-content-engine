"""Caps fit a 31-day month; Retry-After is read, can only lengthen a rest, and never breaks old rules."""
import json
import os
import shutil
import tempfile
import time
import unittest
from email.utils import formatdate
from unittest import mock

from ffcore import engines, net, plan

# Free monthly amount per lane (provider docs, 23 Oct 2026). None = no published monthly quota.
MONTHLY = {"parallel": 5000, "tavily": 1000, "brave_api": 1000, "firecrawl": 500, "mwmbl": 2000}
LANE = {ln.name: ln for ln in engines.LANES}
TOP = lambda: 1.0                                                   # fixed jitter for exact sums


class _R:
    def __init__(self, status, headers=None):
        self.status_code, self.headers = status, headers


class Caps(unittest.TestCase):
    def test_longest_month_stays_inside_free_amount(self):
        for name, monthly in MONTHLY.items():
            ln = LANE[name]
            self.assertLessEqual(ln.day_cap * 31, monthly, name)
            self.assertLessEqual(ln.hour_cap, ln.day_cap, name)

    def test_every_cap_positive_and_sane(self):
        for ln in engines.LANES:
            self.assertGreater(ln.day_cap, 0, ln.name)
            self.assertTrue(0 < ln.hour_cap <= ln.day_cap, ln.name)


class RetryAfterHeader(unittest.TestCase):
    def test_seconds(self):
        self.assertEqual(net.retry_after({"retry-after": "120"}), 120)
        self.assertEqual(net.retry_after({"Retry-After": " 7 "}), 7)
        self.assertEqual(net.retry_after({"retry-after": "0"}), 0)

    def test_http_date(self):
        future = formatdate(time.time() + 300, usegmt=True)
        self.assertTrue(295 <= net.retry_after({"retry-after": future}) <= 301)
        past = formatdate(time.time() - 300, usegmt=True)
        self.assertEqual(net.retry_after({"retry-after": past}), 0)

    def test_capped_at_one_day(self):
        self.assertEqual(net.retry_after({"retry-after": "999999999999"}), net.RETRY_MAX)
        far = formatdate(time.time() + 10 ** 8, usegmt=True)
        self.assertEqual(net.retry_after({"retry-after": far}), net.RETRY_MAX)

    def test_garbage_never_raises(self):
        for h in (None, {}, [], 5, "x", {"retry-after": ""}, {"retry-after": "-5"}, {"retry-after": "1.5"},
                  {"retry-after": "soon"}, {"retry-after": "Mon, 99 Foo"}, {"retry-after": None},
                  {"retry-after": "NaN"}, {"retry-after": "1e9"}):
            self.assertEqual(net.retry_after(h), 0, h)

    def test_real_httpx_headers_are_case_blind(self):
        import httpx
        self.assertEqual(net.retry_after(httpx.Headers({"RETRY-AFTER": "42"})), 42)


class FailString(unittest.TestCase):
    def test_shapes(self):
        self.assertEqual(engines._fail(_R(429)), "http 429")                    # no headers at all
        self.assertEqual(engines._fail(_R(503, {})), "http 503")
        self.assertEqual(engines._fail(_R(429, {"retry-after": "60"})), "http 429 (wait 60s)")

    def test_api_lanes_carry_the_wait(self):
        c = mock.Mock()
        c.get.return_value = c.post.return_value = _R(429, {"retry-after": "90"})
        with mock.patch.object(net, "hx", lambda: c):
            for name in ("serper", "parallel", "tavily", "brave_api", "mwmbl", "marginalia", "firecrawl", "ddg"):
                res, err = LANE[name].run("q", 0, "k", 2.0)
                self.assertEqual((res, err), ([], "http 429 (wait 90s)"), name)


class OldRulesUntouched(unittest.TestCase):
    """The '(wait Ns)' tail must never change what rest_for decides, for any wait value."""

    def test_tail_never_changes_rest_for(self):
        codes = ("http 202", "http 401", "http 402", "http 403", "http 429", "http 432", "http 500", "http 503")
        kinds = [LANE["parallel"], LANE["firecrawl"], LANE["bing"], LANE["mwmbl"]]
        waits = list(range(1, 1001)) + list(range(1001, 86401, 7)) + [86400]
        for ln in kinds:
            for code in codes:
                base = [plan.rest_for(ln, code, s, TOP) for s in (1, 3)]
                for w in waits:
                    why = "%s (wait %ds)" % (code, w)
                    self.assertEqual([plan.rest_for(ln, why, s, TOP) for s in (1, 3)], base, (ln.name, why))

    def test_server_wait_parse(self):
        self.assertEqual(plan.server_wait("http 429 (wait 120s)"), 120)
        self.assertEqual(plan.server_wait("http 429"), 0)
        self.assertEqual(plan.server_wait(""), 0)
        self.assertEqual(plan.server_wait(None), 0)
        self.assertEqual(plan.server_wait("http 503 (wait 999999999999s)"), plan.DAY)
        self.assertEqual(plan.server_wait("too slow"), 0)


class SettleUsesServerWait(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ff-ra-")
        self.path = os.path.join(self.tmp, "lanes.json")
        for p in (mock.patch.object(plan, "PATH", self.path), mock.patch.object(plan, "keys", lambda: {})):
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def _rest_after(self, why, lane):
        if os.path.exists(self.path):
            os.remove(self.path)
        t = time.time()
        plan.settle([("fail", lane, why, 1.0)])
        with open(self.path) as f:
            return json.load(f).get(lane.name, {}).get("rest", 0) - t

    def test_longer_server_wait_wins(self):
        r = self._rest_after("http 503 (wait 300s)", LANE["marginalia"])          # 503 alone = no rest
        self.assertTrue(299 <= r <= 301, r)

    def test_shorter_server_wait_never_shortens(self):
        r = self._rest_after("http 429 (wait 5s)", LANE["marginalia"])             # ours: 300..600 s
        self.assertTrue(plan.SHORT / 2 - 1 <= r <= plan.SHORT + 1, r)
        r = self._rest_after("http 403 (wait 5s)", LANE["bing"])                   # page block: 24 h
        self.assertTrue(plan.DAY - 2 <= r <= plan.DAY + 1, r)

    def test_no_header_is_old_behaviour(self):
        self.assertLessEqual(self._rest_after("http 503", LANE["marginalia"]), 0)    # still no rest
        r = self._rest_after("http 429", LANE["marginalia"])
        self.assertTrue(plan.SHORT / 2 - 1 <= r <= plan.SHORT + 1, r)


if __name__ == "__main__":
    unittest.main()
