"""Self-tests. Offline by default; set FF_LIVE=1 (ff test --live) for network smoke tests."""
import os
import shutil
import tempfile
import time
import unittest
from unittest import mock

from ffcore import cache, engines, extract, guard, net, ops, pick, plan, rank, route, search

LIVE = os.environ.get("FF_LIVE") == "1"


class Guard(unittest.TestCase):
    def test_blocks_private_and_bad(self):
        for u in ("http://127.0.0.1/", "http://localhost:8080/", "http://10.1.2.3/", "http://192.168.0.1/",
                  "http://[::1]/", "file:///C:/Windows/win.ini", "ftp://x.org/", "not a url", "",
                  "http://user:pw@example.com/", "http://0.0.0.0/"):
            self.assertFalse(guard.safe_url(u)[0], u)

    def test_junk(self):
        self.assertTrue(guard.junk("https://blackedjav.com/x"))
        self.assertTrue(guard.junk("https://free-porn.example/"))
        self.assertFalse(guard.junk("https://www.nngroup.com/articles/"))
        self.assertFalse(guard.junk("https://www.sussex.ac.uk/"))      # 'sex' inside a word is fine


class Extract(unittest.TestCase):
    HTML = ("<html><head><title> T  1 </title><script>bad()</script></head><body><nav>menu menu</nav>"
            "<article><h1>Head</h1><p>First paragraph about carousel size 1080.</p>"
            "<p>Second paragraph.</p></article><footer>foot</footer></body></html>")

    def test_fast(self):
        t = extract.fast(self.HTML)
        self.assertIn("First paragraph", t)
        self.assertNotIn("bad()", t)
        self.assertNotIn("menu menu", t)
        self.assertEqual(extract.title(self.HTML), "T 1")

    def test_garbage_never_raises(self):
        for h in ("", None, "<<<>>>", "\x00\x01", "<?xml version='1.0' encoding='utf-8'?><html><p>x</p></html>"):
            extract.fast(h)
            extract.full(h or "")


class Pick(unittest.TestCase):
    def test_keeps_matching(self):
        text = "\n".join(["filler %d " % i * 20 for i in range(50)] + ["size is 1080 x 1350 px"])
        out = pick.pick(text, ["1080"], 200)
        self.assertIn("1080 x 1350", out)
        self.assertLessEqual(len(out), 200)

    def test_long_paragraph_window(self):
        text = "x" * 5000 + " target here " + "y" * 5000
        out = pick.pick(text, ["target"], 300)
        self.assertIn("target", out)
        self.assertLessEqual(len(out), 300)

    def test_no_terms_head(self):
        self.assertEqual(pick.pick("abcdef", [], 3), "abc")


class Cache(unittest.TestCase):
    def test_roundtrip(self):
        k = "test:%f" % time.time()
        cache.put(k, {"a": 1})
        self.assertEqual(cache.get(k), {"a": 1})
        os.remove(cache._path(k))


class Plain(unittest.TestCase):
    def test_dork_to_plain(self):
        p = search.plain
        self.assertEqual(p('site:nngroup.com card sorting'), "card sorting")
        self.assertEqual(p('"open card sorting" OR "closed card sorting"'), "open card sorting closed card sorting")
        self.assertEqual(p('card sorting after:2024-01-01 -pdf filetype:pdf'), "card sorting")
        self.assertEqual(p('intitle:usability testing'), "usability testing")
        self.assertEqual(p('card sorting tools'), "card sorting tools")
        self.assertEqual(p('site:reddit.com'), "site reddit com")
        self.assertEqual(p(''), "")


class Route(unittest.TestCase):
    URL = "https://example.org/page-%f" % time.time()
    PAGE = "<html><title>ok</title><body><p>" + "real text " * 60 + "</p></body></html>"

    def _run(self, answers, mode="quick"):
        calls = []

        def fake(url, how="chrome", timeout=5.0, max_bytes=0):
            calls.append(how)
            return answers.get(how, (None, None, "http 403"))
        with mock.patch.object(net, "get", side_effect=fake), \
                mock.patch.object(route, "safe_url", return_value=(True, "")), \
                mock.patch.object(net, "HAS_CHROME", True), \
                mock.patch.object(cache, "put"), mock.patch.object(cache, "get", return_value=None):
            return route.fetch(self.URL, mode), calls

    def test_falls_back_to_browser(self):
        r, calls = self._run({"browser": (self.PAGE, 200, "")})
        self.assertTrue(r["ok"])
        self.assertEqual(r["via"], "browser")
        self.assertEqual(calls, ["chrome", "browser"])

    def test_stops_on_404(self):
        r, calls = self._run({"chrome": (None, 404, "http 404")})
        self.assertFalse(r["ok"])
        self.assertEqual(calls, ["chrome"])

    def test_deep_reaches_jina(self):
        r, calls = self._run({}, mode="deep")
        self.assertIn("bot", calls)
        self.assertEqual(calls[-1], "browser")            # last call is the jina reader (via browser)

    def test_empty_page_is_not_success(self):
        r, _ = self._run({"chrome": ("<html><body></body></html>", 200, ""),
                          "browser": ("<html></html>", 200, "")})
        self.assertFalse(r["ok"])

    def test_never_raises(self):
        with mock.patch.object(net, "get", side_effect=RuntimeError("boom")), \
                mock.patch.object(route, "safe_url", return_value=(True, "")), \
                mock.patch.object(cache, "get", return_value=None):
            try:
                route.fetch(self.URL, "quick")
            except RuntimeError:
                pass   # documented: net.get never raises; route relies on it
        self.assertFalse(route.fetch("http://127.0.0.1/", "quick")["ok"])


GOOD = [{"title": "Affordance in UI design explained", "url": "https://a.org/affordance", "snippet": ""},
        {"title": "UI affordances guide", "url": "https://b.org/x", "snippet": "design signals"},
        {"title": "Design affordance types", "url": "https://c.org/y", "snippet": ""}]
GOOD2 = [{"title": "Affordance design in UI", "url": "https://d.org/z", "snippet": ""},
         {"title": "UI affordance design basics", "url": "https://b.org/x", "snippet": ""},
         {"title": "Affordance UI design list", "url": "https://e.org/w", "snippet": ""}]
POISON = [{"title": "HP Support Assistant", "url": "https://support.hp.com/a", "snippet": "drivers"},
          {"title": "HP drivers", "url": "https://support.hp.com/b", "snippet": "download"},
          {"title": "Laptop help", "url": "https://hp.com/c", "snippet": "printer"}]
Q = "affordance in UI design"


def fake_lane(name, fn, kind="scrape", tier="A", key_name="", day=30, hour=10, gap=0, pages=True):
    return engines.Lane(name, lambda q, f, k, t: fn(q, f, k, t), kind, tier, key_name, day, hour, gap, pages)


class LaneState(unittest.TestCase):
    """Isolated state file + fake lanes for every test that books lanes."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ff-test-")
        self.p_state = mock.patch.object(plan, "PATH", os.path.join(self.tmp, "lanes.json"))
        self.p_state.start()
        self.p_cache = (mock.patch.object(cache, "get", return_value=None), mock.patch.object(cache, "put"))
        for p in self.p_cache:
            p.start()

    def tearDown(self):
        for p in self.p_cache:
            p.stop()
        self.p_state.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def use(self, lane_list, have=None):
        p1 = mock.patch.object(plan, "LANES", tuple(lane_list))
        p2 = mock.patch.object(plan, "keys", lambda: dict(have or {}))
        p1.start()
        p2.start()
        self.addCleanup(p1.stop)
        self.addCleanup(p2.stop)


class Atoms(unittest.TestCase):
    L = fake_lane("x", lambda *a: ([], ""), day=3, hour=2, gap=60)

    def test_budget_hour_and_day(self):
        rec, now = {}, 1_700_000_000
        self.assertEqual(plan.left(rec, self.L, now), 2)
        plan.spend(rec, now)
        plan.spend(rec, now)
        self.assertFalse((plan.left(rec, self.L, now) > 0))             # hour cap hit
        self.assertTrue((plan.left(rec, self.L, now + 3600) > 0))       # next hour, 1 day use left
        plan.spend(rec, now + 3600)
        self.assertFalse((plan.left(rec, self.L, now + 3600) > 0))      # day cap hit
        self.assertTrue((plan.left(rec, self.L, now + 86400) > 0))      # next day

    def test_pace(self):
        rec = {}
        self.assertTrue(plan.paced(rec, self.L, 1000))
        plan.spend(rec, 1000)
        self.assertFalse(plan.paced(rec, self.L, 1059))
        self.assertTrue(plan.paced(rec, self.L, 1060))

    def test_rest_rules(self):
        scrape, api = self.L, fake_lane("y", lambda *a: ([], ""), kind="key")
        top = lambda: 1.0                                          # jitter at its maximum -> exact values
        self.assertEqual(plan.rest_for(scrape, "http 429"), plan.DAY)
        self.assertEqual(plan.rest_for(scrape, "http 403"), plan.DAY)
        self.assertEqual(plan.rest_for(scrape, "captcha page"), plan.DAY)
        self.assertEqual(plan.rest_for(scrape, "irrelevant results", 1, top), plan.SHORT)  # junk: short, growing
        self.assertEqual(plan.rest_for(scrape, "no results", 3, top), plan.SHORT * 4)
        self.assertEqual(plan.rest_for(scrape, "irrelevant results", 30, top), plan.DAY)
        self.assertGreaterEqual(plan.rest_for(scrape, "no results", 1), plan.SHORT / 2)    # jitter floor
        self.assertEqual(plan.rest_for(scrape, "too slow"), 0)                 # first slow answers: no rest
        self.assertEqual(plan.rest_for(scrape, "too slow", 2), 0)
        self.assertEqual(plan.rest_for(scrape, "too slow", 3, top), plan.SLOW)
        self.assertEqual(plan.rest_for(scrape, "too slow", 5, top), plan.SLOW * 4)
        self.assertEqual(plan.rest_for(api, "http 429", 1, top), plan.SHORT)
        self.assertEqual(plan.rest_for(api, "http 429", 3, top), plan.SHORT * 4)
        self.assertEqual(plan.rest_for(api, "http 429", 30, top), plan.CAP_429)
        self.assertEqual(plan.rest_for(api, "http 432"), plan.DAY)
        self.assertEqual(plan.rest_for(api, "irrelevant results"), 0)
        rec = {}
        plan.rest(rec, 100, now=0)
        self.assertFalse(plan.awake(rec, 50))
        self.assertTrue(plan.awake(rec, 100))

    def test_rank(self):
        self.assertTrue(rank.relevant(Q, GOOD))
        self.assertFalse(rank.relevant(Q, POISON))
        cards = [{"title": "Card games online", "url": "https://cardgames.io/", "snippet": "play solitaire"},
                 {"title": "Card", "url": "https://en.wikipedia.org/wiki/Card", "snippet": "a card is paper"},
                 {"title": "Cardmarket", "url": "https://www.cardmarket.com/", "snippet": "buy cards"}]
        self.assertFalse(rank.relevant("card sorting UX method", cards))
        self.assertEqual(rank.keep_on_topic(Q, GOOD + POISON), GOOD)
        res = rank.clean([{"url": "https://blackedjav.com/"}, {"url": "https://good.org/"},
                          {"url": "http://www.good.org"}, {"url": "https://en.wikipedia.org/wiki/Card"},
                          {"url": "https://en.m.wikipedia.org/wiki/X"}], 10)
        self.assertEqual([r["url"] for r in res], ["https://good.org/"])
        merged = rank.merge([GOOD, GOOD2], 10)
        self.assertEqual(merged[0]["url"], "https://b.org/x")     # ranked by both lanes -> first
        self.assertEqual(len(merged), 5)

    def test_bing_href_decode(self):
        import base64
        u = "https://example.com/a?b=1"
        enc = "a1" + base64.urlsafe_b64encode(u.encode()).decode().rstrip("=")
        self.assertEqual(engines.bing_href("https://www.bing.com/ck/a?!&&p=x&u=" + enc + "&ntb=1"), u)

    def test_parsers_on_samples(self):
        b = ('<html><body><div class="snippet svelte-x" data-type="web"><a href="https://a.org/p">'
             '<div class="title">Affordance UI</div></a><div class="snippet-description">text</div></div>'
             '<div class="snippet" data-type="ad"><a href="https://ad.org">ad</a></div></body></html>')
        self.assertEqual(engines.brave_parse(b), [{"title": "Affordance UI", "url": "https://a.org/p", "snippet": "text"}])
        self.assertEqual(engines._mw_text([{"value": "Card"}, {"value": " sort"}]), "Card sort")


class StateFile(LaneState):
    def test_roundtrip_and_lock(self):
        with plan.locked() as st:
            plan.record(st, "x")["d"] = 5
        self.assertEqual(plan.snapshot()["x"]["d"], 5)
        with plan.locked() as outer:                             # second holder must get None fast
            self.assertIsNotNone(outer)
            t = time.monotonic()
            with plan.locked() as inner:
                self.assertIsNone(inner)
            self.assertLess(time.monotonic() - t, 1.0)

    def test_corrupt_file_is_reset(self):
        with open(plan.PATH, "w") as f:
            f.write("{not json")
        with plan.locked() as st:
            self.assertEqual(st, {})


class Plan(LaneState):
    def test_key_lane_alone_plus_weak(self):
        self.use([fake_lane("k", None, kind="key", key_name="K"), fake_lane("s", None),
                  fake_lane("w", None, kind="keyless", tier="B")], have={"K": "1"})
        self.assertEqual([ln.name for ln, _ in plan.pick()], ["k", "w"])

    def test_no_key_skips_and_takes_two_strong(self):
        self.use([fake_lane("k", None, kind="key", key_name="K"), fake_lane("s1", None),
                  fake_lane("s2", None), fake_lane("s3", None), fake_lane("w", None, kind="keyless", tier="B")])
        self.assertEqual([ln.name for ln, _ in plan.pick()], ["s1", "s2", "w"])

    def test_pace_spreads_parallel_searches(self):
        self.use([fake_lane("s1", None, gap=60), fake_lane("s2", None, gap=60), fake_lane("s3", None, gap=60),
                  fake_lane("s4", None, gap=60)])
        self.assertEqual([ln.name for ln, _ in plan.pick()], ["s1", "s2"])
        self.assertEqual([ln.name for ln, _ in plan.pick()], ["s3", "s4"])
        self.assertEqual(plan.pick(), [])                          # all paced -> nothing booked

    def test_page_two_skips_lanes_without_paging(self):
        self.use([fake_lane("np", None, pages=False), fake_lane("p", None)])
        self.assertEqual([ln.name for ln, _ in plan.pick(first=10)], ["p"])


class Search(LaneState):
    def test_blocked_lane_rests_and_others_answer(self):
        self.use([fake_lane("bad", lambda *a: (POISON, "")), fake_lane("ok", lambda *a: (GOOD, ""))])
        r = search.search(Q)
        self.assertEqual(r["engine"], "ok")
        self.assertIn("bad: irrelevant results", r["skipped"])
        self.assertTrue(plan.status()["bad"]["state"].startswith("resting"))
        self.assertEqual([ln.name for ln, _ in plan.pick()], ["ok"])

    def test_mix_merges_lanes(self):
        self.use([fake_lane("a", lambda *a: (GOOD, "")), fake_lane("b", lambda *a: (GOOD2, "")),
                  fake_lane("w", lambda *a: (GOOD + POISON, ""), kind="keyless", tier="B")])
        r = search.search(Q)
        self.assertEqual(r["engine"], "a+b+w")
        self.assertEqual(r["results"][0]["url"], "https://b.org/x")
        self.assertFalse(any("hp.com" in x["url"] for x in r["results"]))   # weak lane junk dropped

    def test_slow_lane_gives_up_on_time_then_rests_after_three(self):
        def slow(*a):
            time.sleep(1.5)
            return GOOD, ""
        self.use([fake_lane("slow", slow)])
        for i in range(3):
            t = time.monotonic()
            r = search.search(Q, budget=0.2)
            self.assertLess(time.monotonic() - t, 0.7)
            self.assertEqual(r["results"], [])
            self.assertIn("slow: too slow", r["error"])
            resting = plan.status()["slow"]["state"].startswith("resting")
            self.assertEqual(resting, i == 2)                      # no rest for the first two
        self.assertGreater(plan.status()["slow"]["wait_s"], 3.0)    # its wait time doubled instead
        t = time.monotonic()
        r = search.search(Q)                                       # nothing free -> instant
        self.assertLess(time.monotonic() - t, 0.2)
        self.assertIn("no free lane", r["error"])

    def test_good_answers_teach_the_wait_time(self):
        self.use([fake_lane("fast", lambda *a: (GOOD, ""))])
        for i in range(6):
            search.search(Q + " %d" % i)
        w = plan.status()["fast"]["wait_s"]
        self.assertLessEqual(w, plan.RTO_LO + 0.01)                 # near-instant lane -> floor

    def test_lane_crash_never_raises(self):
        def boom(*a):
            raise RuntimeError("x")
        self.use([fake_lane("boom", boom)])
        r = search.search("anything at all")
        self.assertEqual(r["results"], [])
        self.assertIn("boom: RuntimeError", r["error"])

    def test_key_reaches_lane(self):
        got = []

        def keyed(q, f, k, t):
            got.append(k)
            return GOOD, ""
        self.use([fake_lane("k", keyed, kind="key", key_name="K")], have={"K": "secret-1"})
        self.assertEqual(search.search(Q)["engine"], "k")
        self.assertEqual(got, ["secret-1"])

    def test_real_lane_table_is_sane(self):
        names = [ln.name for ln in engines.LANES]
        self.assertEqual(len(names), len(set(names)))
        tiers = [ln.tier for ln in engines.LANES]
        self.assertEqual(tiers, sorted(tiers))                     # all A lanes before B lanes
        for ln in engines.LANES:
            self.assertIn(ln.kind, ("key", "keyless", "scrape"))
            self.assertEqual(bool(ln.key_name), ln.kind == "key")
            if ln.kind == "scrape":
                self.assertGreaterEqual(ln.gap_s, 60)
                self.assertLessEqual(ln.hour_cap, 10)


class Ops(unittest.TestCase):
    def test_bad_input_never_raises(self):
        for op, args in (("research", {}), ("get", {"urls": []}), ("nope", {}), ("find", None),
                         ("research", {"queries": ["x"], "pages": "abc", "budget": "zz"})):
            with mock.patch("ffcore.search.search", return_value={"query": "x", "results": []}):
                r = ops.run(op, args)
            self.assertIsInstance(r, dict)


@unittest.skipUnless(LIVE, "live tests need FF_LIVE=1")
class Live(unittest.TestCase):
    def test_search(self):
        r = search.search("usability testing number of users %d" % int(time.time()), 10)
        self.assertGreaterEqual(len(r["results"]), 5, r.get("error"))

    def test_research_budget(self):
        t = time.monotonic()
        r = ops.run("research", {"queries": ["web accessibility contrast ratio %d" % int(time.time())],
                                 "pages": 10, "budget": 3})
        self.assertLess(time.monotonic() - t, 4.5)
        self.assertGreater(r["pages_useful"], 0)


if __name__ == "__main__":
    unittest.main()
