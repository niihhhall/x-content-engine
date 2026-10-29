"""Offline tests for the lanes added on 2026-10-23 (marginalia, firecrawl). Network is mocked."""
import json
import unittest
from unittest import mock

from ffcore import engines, net, plan, rank


class _Resp:
    def __init__(self, status, body):
        self.status_code, self._body = status, body

    def json(self):
        if isinstance(self._body, str):
            return json.loads(self._body)        # garbage text raises like httpx does
        return self._body


class _Client:
    """Stands in for net.hx(); records the last call."""
    def __init__(self, resp=None, exc=None):
        self.resp, self.exc, self.calls = resp, exc, []

    def _go(self, method, url, **kw):
        self.calls.append((method, url, kw))
        if self.exc:
            raise self.exc
        return self.resp

    def get(self, url, **kw):
        return self._go("GET", url, **kw)

    def post(self, url, **kw):
        return self._go("POST", url, **kw)


MARGINALIA_OK = {"query": "linear b", "license": "CC-BY-NC-SA 4.0", "results": [
    {"url": "https://example.org/linear-b", "title": "Linear B script", "description": "About linear b."},
    {"url": "https://example.net/b", "title": "Linear B tablets", "description": "Tablets."}]}
FIRECRAWL_OK = {"success": True, "data": {"web": [
    {"url": "https://www.firecrawl.dev/", "title": "Firecrawl", "description": "Web data API.", "position": 1},
    {"url": "https://github.com/firecrawl/firecrawl", "title": "firecrawl/firecrawl", "description": "Repo.",
     "position": 2}]}}
GARBAGE = ("<html>busy</html>", "", "null", "[]", "42", '"text"', '{"results": "x"}',
           '{"results": [1, null, "a"]}', '{"data": null}', '{"data": {"web": {"a": 1}}}')


def _run(fn, resp=None, exc=None, first=0, key=""):
    c = _Client(resp, exc)
    with mock.patch.object(net, "hx", lambda: c):
        out = fn("linear b", first, key, 2.5)
    return out, c


class NewLaneShared(unittest.TestCase):
    CASES = ((engines.marginalia, MARGINALIA_OK), (engines.firecrawl, FIRECRAWL_OK))

    def test_parses_sample_and_passes_clean(self):
        for fn, body in self.CASES:
            (res, err), _ = _run(fn, _Resp(200, body))
            self.assertEqual(err, "", fn.__name__)
            self.assertEqual(len(res), 2, fn.__name__)
            for r in res:
                self.assertEqual(set(r), {"title", "url", "snippet"})
                self.assertTrue(all(isinstance(v, str) for v in r.values()))
            self.assertEqual(len(rank.clean(res, 10)), 2, fn.__name__)

    def test_status_codes_map_to_known_strings(self):
        for fn, _ in self.CASES:
            for code in (429, 503, 403, 402):
                (res, err), _ = _run(fn, _Resp(code, {}))
                self.assertEqual((res, err), ([], "http %d" % code), fn.__name__)

    def test_empty_answer_is_no_results(self):
        for fn, body in ((engines.marginalia, {"results": []}), (engines.firecrawl, {"data": {"web": []}})):
            (res, err), _ = _run(fn, _Resp(200, body))
            self.assertEqual((res, err), ([], "no results"), fn.__name__)

    def test_garbage_never_raises(self):
        for fn, _ in self.CASES:
            for g in GARBAGE:
                (res, err), _ = _run(fn, _Resp(200, g))
                self.assertEqual(res, [], (fn.__name__, g))
                self.assertEqual(err, "no results", (fn.__name__, g))

    def test_network_error_never_raises(self):
        for fn, _ in self.CASES:
            (res, err), _ = _run(fn, exc=TimeoutError("timed out"))
            self.assertEqual((res, err), ([], "TimeoutError"), fn.__name__)

    def test_timeout_argument_is_used(self):
        for fn, body in self.CASES:
            _, c = _run(fn, _Resp(200, body))
            self.assertEqual(c.calls[-1][2]["timeout"], 2.5, fn.__name__)

    def test_errors_get_the_planned_rest(self):
        """503 = busy (no rest), 429 = short growing rest, 402 = quota (24 h)."""
        for name in ("marginalia", "firecrawl"):
            ln = next(x for x in engines.LANES if x.name == name)
            self.assertEqual(plan.rest_for(ln, "http 503"), 0)
            self.assertEqual(plan.rest_for(ln, "no results"), 0)
            self.assertEqual(plan.rest_for(ln, "http 402"), plan.DAY)
            r = plan.rest_for(ln, "http 429", 1, rand=lambda: 1.0)
            self.assertEqual(r, plan.SHORT)


class Marginalia(unittest.TestCase):
    def test_request_shape(self):
        _, c = _run(engines.marginalia, _Resp(200, MARGINALIA_OK), first=10)
        method, url, kw = c.calls[-1]
        self.assertEqual((method, url), ("GET", "https://api2.marginalia-search.com/search"))
        self.assertEqual(kw["headers"]["API-Key"], "public")
        self.assertEqual(kw["params"], {"query": "linear b", "count": 10, "page": 2})


class Firecrawl(unittest.TestCase):
    def test_request_shape_is_keyless(self):
        _, c = _run(engines.firecrawl, _Resp(200, FIRECRAWL_OK))
        method, url, kw = c.calls[-1]
        self.assertEqual((method, url), ("POST", "https://api.firecrawl.dev/v2/search"))
        self.assertNotIn("Authorization", kw["headers"])
        self.assertEqual(json.loads(kw["content"]), {"query": "linear b", "limit": 10})

    def test_old_list_shape_also_parses(self):
        body = {"success": True, "data": FIRECRAWL_OK["data"]["web"]}
        (res, err), _ = _run(engines.firecrawl, _Resp(200, body))
        self.assertEqual((len(res), err), (2, ""))


class NewLaneTable(unittest.TestCase):
    def test_placement_and_caps(self):
        names = [ln.name for ln in engines.LANES]
        old = ["serper", "parallel", "tavily", "brave_api", "tavily_free", "bing", "brave", "ddg", "mwmbl"]
        self.assertEqual([n for n in names if n in old], old)        # old order untouched
        self.assertEqual(names.index("firecrawl"), names.index("ddg") + 1)   # end of tier A
        self.assertEqual(names[-1], "marginalia")                    # end of tier B, after mwmbl
        for name, monthly in (("firecrawl", 500), ("marginalia", 1000)):
            ln = next(x for x in engines.LANES if x.name == name)
            self.assertEqual(ln.kind, "keyless")
            self.assertLessEqual(ln.day_cap * 30, monthly)
            self.assertLessEqual(ln.hour_cap, ln.day_cap)
            self.assertGreaterEqual(ln.gap_s, 1)


if __name__ == "__main__":
    unittest.main()
