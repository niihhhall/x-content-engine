"""Math tests for ffcore.govern and the research pipeline built on it.

Every formula is checked against an independent calculation (exact fractions, closed forms,
seeded Monte Carlo). The last class runs the whole pipeline on hundreds of random fake webs.
"""
import math
import os
import random
import shutil
import tempfile
import time
import unittest
from collections import Counter
from fractions import Fraction
from unittest import mock

from ffcore import cache, govern, pipeline, plan, route, search


def exact_tail(n, p, k):
    """P(X >= k) with exact rational arithmetic - independent of the log-space code."""
    p = Fraction(p).limit_denominator(10 ** 6)
    c = 1
    out = Fraction(0)
    for i in range(0, n + 1):
        if i > 0:
            c = c * (n - i + 1) // i
        if i >= k:
            out += c * p ** i * (1 - p) ** (n - i)
    return float(out)


class Binomial(unittest.TestCase):
    def test_matches_exact_fractions(self):
        for n in (1, 2, 5, 12, 20, 33, 60):
            for p in (0.05, 0.3, 0.5, 0.8, 0.95):
                for k in sorted({0, 1, n // 2, n - 1, n, n + 1}):
                    got, want = govern.binom_tail(n, p, k), (1.0 if k <= 0 else exact_tail(n, p, k))
                    self.assertAlmostEqual(got, want, places=12, msg=(n, p, k))

    def test_edges(self):
        self.assertEqual(govern.binom_tail(10, 0.5, 0), 1.0)
        self.assertEqual(govern.binom_tail(10, 0.5, 11), 0.0)
        self.assertEqual(govern.binom_tail(10, 0, 1), 0.0)
        self.assertEqual(govern.binom_tail(10, 1, 10), 1.0)
        self.assertEqual(govern.binom_tail(10, None, 1), 0.0)

    def test_monotone(self):
        prev = 0.0
        for n in range(20, 70):
            cur = govern.binom_tail(n, 0.6, 20)
            self.assertGreaterEqual(cur, prev - 1e-15)
            prev = cur
        prev = 0.0
        for i in range(1, 100):
            cur = govern.binom_tail(30, i / 100, 20)
            self.assertGreaterEqual(cur, prev - 1e-15)
            prev = cur

    def test_monte_carlo(self):
        rng, n, p, k, trials = random.Random(7), 32, 0.8, 20, 100_000
        hits = sum(sum(rng.random() < p for _ in range(n)) >= k for _ in range(trials))
        est, sd = hits / trials, math.sqrt(0.99 * 0.01 / trials)
        self.assertAlmostEqual(govern.binom_tail(n, p, k), est, delta=5 * sd + 1e-3)

    def test_pages_to_open_is_minimal(self):
        for p in (0.3, 0.5, 0.65, 0.8, 0.9, 0.97):
            for want in (1, 5, 20):
                for conf in (0.9, 0.99, 0.995):
                    n = govern.pages_to_open(p, want, conf, cap=400)
                    self.assertGreaterEqual(govern.binom_tail(n, p, want), conf)
                    if n > want:
                        self.assertLess(govern.binom_tail(n - 1, p, want), conf)

    def test_reference_table_for_20_pages_at_99_percent(self):
        table = {0.9: 27, 0.8: 32, 0.65: 42, 0.5: 57, 0.3: 100}
        for p, n in table.items():
            self.assertEqual(govern.pages_to_open(p, 20, 0.99, cap=200), n, p)

    def test_cap_and_bad_input(self):
        self.assertEqual(govern.pages_to_open(0.3, 20, 0.995, cap=40), 40)
        self.assertEqual(govern.pages_to_open(1.0, 20, 0.995, cap=80), 20)
        self.assertEqual(govern.pages_to_open(-5, 20, 0.995, cap=80), 80)
        self.assertEqual(govern.pages_to_open(0.8, 0, 0.995, cap=80), govern.pages_to_open(0.8, 1, 0.995, cap=80))

    def test_opening_exactly_the_wanted_count_is_a_gamble(self):
        # why sizing exists: with p = 0.8, opening 20 gives 20 useful only about 1 time in 87
        self.assertLess(govern.binom_tail(20, 0.8, 20), 0.02)
        self.assertGreater(govern.binom_tail(govern.pages_to_open(0.8, 20), 0.8, 20), 0.995)


class BetaBelief(unittest.TestCase):
    def test_update_closed_form(self):
        a, b = govern.beta_update(8, 2, 5, 3, window=1000)
        self.assertEqual((a, b), (13, 5))

    def test_window_keeps_ratio_and_size(self):
        a, b = govern.beta_update(30, 10, 20, 0, window=40)
        self.assertAlmostEqual(a + b, 40)
        self.assertAlmostEqual(a / (a + b), 50 / 60)

    def test_negative_and_zero_input_safe(self):
        self.assertEqual(govern.beta_update(8, 2, -5, -1, window=100), (8, 2))
        lo = govern.beta_lower(0, 0)
        self.assertAlmostEqual(lo, 0.8)

    def test_lower_is_cautious_and_tightens_with_evidence(self):
        a, b = 8, 2
        self.assertLess(govern.beta_lower(a, b), a / (a + b))
        self.assertGreater(govern.beta_lower(40, 10), govern.beta_lower(8, 2))        # same mean 0.8
        self.assertGreaterEqual(govern.beta_lower(0.1, 30), 0.05)
        self.assertLessEqual(govern.beta_lower(500, 0.01), 0.99)

    def test_calibration_monte_carlo(self):
        """Truth p ~ Beta(8,2) (the prior itself): then the posterior is exact and
        P(p >= lower) must be about Phi(0.84) = 0.80."""
        rng, ok, trials = random.Random(11), 0, 6000
        for _ in range(trials):
            p = rng.betavariate(8, 2)
            s = sum(rng.random() < p for _ in range(10))
            a, b = govern.beta_update(8, 2, s, 10 - s, window=1e9)
            ok += p >= govern.beta_lower(a, b)
        self.assertTrue(0.74 <= ok / trials <= 0.88, ok / trials)

    def test_learns_a_change(self):
        a, b = 8.0, 2.0
        for _ in range(12):                                   # 12 runs of 20 pages with a 40 % hit rate
            a, b = govern.beta_update(a, b, 8, 12)
        self.assertLess(a / (a + b), 0.5)
        self.assertLess(govern.beta_lower(a, b), 0.45)


class WaitTime(unittest.TestCase):
    def test_rfc6298_worked_example(self):
        s, v = govern.rto_update(None, None, 1.0)               # first sample R: SRTT=R, RTTVAR=R/2
        self.assertEqual((s, v), (1.0, 0.5))
        self.assertAlmostEqual(govern.rto(s, v, 0, 99), 1.0 + govern.K * 0.5)
        s, v = govern.rto_update(s, v, 2.0)                     # RTTVAR=.75*.5+.25*|1-2| ; SRTT=.875*1+.125*2
        self.assertAlmostEqual(v, 0.625)
        self.assertAlmostEqual(s, 1.125)

    def test_constant_latency_converges(self):
        s = v = None
        for _ in range(80):
            s, v = govern.rto_update(s, v, 0.4)
        self.assertAlmostEqual(s, 0.4, places=3)
        self.assertLess(v, 0.01)
        self.assertEqual(govern.rto(s, v, 1.5, 6.0), 1.5)       # floor
        self.assertEqual(govern.rto(s, v, 0.0, 6.0), 0.4 + govern.GRAIN)

    def test_backoff_doubles_and_caps(self):
        w, seq = 1.5, []
        for _ in range(5):
            w = govern.rto_backoff(w, 6.0)
            seq.append(w)
        self.assertEqual(seq, [3.0, 6.0, 6.0, 6.0, 6.0])

    def test_wait_covers_real_latency_shapes(self):
        """After warm-up, the learned wait must cover most later answers (measured, K=6)."""
        shapes = {"exponential": (lambda r: r.expovariate(1 / 0.6), 0.98),
                  "lognormal": (lambda r: r.lognormvariate(-0.5, 0.6), 0.98),
                  "heavy tail": (lambda r: r.paretovariate(2.5) * 0.3, 0.96),
                  "cold-and-warm mix": (lambda r: 2.4 if r.random() < 0.15 else 0.4 + 0.2 * r.random(), 0.95)}
        for name, (draw, need) in shapes.items():
            rng, s, v, cover, total = random.Random(5), None, None, 0, 0
            for i in range(6000):
                r = draw(rng)
                if i >= 100:
                    cover += r <= govern.rto(s, v, 0.0, 99.0)
                    total += 1
                s, v = govern.rto_update(s, v, r)
            self.assertGreaterEqual(cover / total, need, name)


class Spread(unittest.TestCase):
    def test_entropy_bounds_and_uniform(self):
        self.assertEqual(govern.entropy([]), 0.0)
        self.assertEqual(govern.entropy([20]), 0.0)
        for n in (2, 4, 7, 20):
            self.assertAlmostEqual(govern.entropy([3] * n), math.log2(n))
            self.assertAlmostEqual(govern.effective_sources([3] * n), n)
        rng = random.Random(3)
        for _ in range(200):
            c = [rng.randint(0, 9) for _ in range(rng.randint(1, 12))]
            h = govern.entropy(c)
            self.assertGreaterEqual(h, 0.0)
            self.assertLessEqual(h, math.log2(max(1, sum(1 for x in c if x > 0))) + 1e-9)

    def test_skew_lowers_effective_sources(self):
        self.assertLess(govern.effective_sources([17, 1, 1, 1]), govern.effective_sources([5, 5, 5, 5]))
        self.assertAlmostEqual(govern.effective_sources([5, 5, 5, 5]), 4)

    def test_diverse_count(self):
        self.assertEqual(govern.diverse_count(list("aaaaaabbc"), 3), 3 + 2 + 1)
        self.assertEqual(govern.diverse_count([], 3), 0)

    def test_diversify_properties(self):
        rng = random.Random(9)
        for _ in range(300):
            items = [(i, rng.choice("abcdef")) for i in range(rng.randint(0, 40))]
            cap, want = rng.randint(1, 5), rng.randint(1, 25)
            out = govern.diversify(items, lambda x: x[1], cap, want)
            self.assertLessEqual(len(out), want)
            self.assertEqual(len(out), min(want, len(items)))
            self.assertEqual(len(set(out)), len(out))
            if govern.diverse_count([k for _, k in items], cap) >= want:        # enough variety exists
                self.assertTrue(all(c <= cap for c in Counter(k for _, k in out).values()))
                heads = [x for x in out]
                self.assertEqual(heads, sorted(heads, key=lambda x: x[0]))        # order kept


class Relevance(unittest.TestCase):
    Q = govern.stems("affordance design interface")

    def test_stems_and_stopwords(self):
        self.assertEqual(govern.stem("affordances"), govern.stem("affordance"))
        self.assertEqual(govern.stems("the best guide to design"), frozenset({"design"}))
        self.assertEqual(govern.relevance(frozenset(), "t", "x"), (1.0, 1.0))

    def test_on_topic_vs_off_topic(self):
        on = "Affordance in interface design: a button affords pressing. Good design shows affordance. " * 6
        off = "The football league match ended with a late goal. The coach praised the team. " * 6
        part = "Interface speed matters for every app user, and users like speed. " * 6      # 1 of 3 words
        self.assertTrue(govern.on_topic([self.Q], "Affordance", on)[0])
        self.assertFalse(govern.on_topic([self.Q], "Football", off)[0])
        self.assertFalse(govern.on_topic([self.Q], "Speed", part)[0])
        self.assertFalse(govern.on_topic([self.Q], "", "")[0])

    def test_score_grows_with_term_frequency_and_saturates(self):
        s = [govern.relevance(frozenset({"design"}), "", "design " * n + "word " * 300)[0] for n in (1, 2, 4, 8, 32)]
        self.assertEqual(s, sorted(s))
        self.assertLess(s[-1], 1.0)
        self.assertLess(s[-1] - s[-2], s[1] - s[0])                 # diminishing returns

    def test_longer_page_with_same_count_scores_lower(self):
        short = govern.relevance(frozenset({"design"}), "", "design " * 3 + "word " * 100)[0]
        long_ = govern.relevance(frozenset({"design"}), "", "design " * 3 + "word " * 5000)[0]
        self.assertGreater(short, long_)

    def test_any_query_may_match(self):
        qa, qb = govern.stems("card sorting method"), govern.stems("affordance design interface")
        text = "affordance design interface " * 30
        self.assertTrue(govern.on_topic([qa, qb], "x", text)[0])


class Report(unittest.TestCase):
    def test_verdict_and_hint(self):
        self.assertEqual(govern.verdict(20, 20), "DONE")
        self.assertEqual(govern.verdict(25, 20), "DONE")
        self.assertEqual(govern.verdict(7, 20), "SHORT 7/20")
        self.assertEqual(govern.next_hint(20, 20, ["q"]), "")
        h = govern.next_hint(7, 20, ['say "hi" now'])
        self.assertIn("13 more", h)
        self.assertNotIn('"hi"', h)
        line = govern.report("DONE", 5, 5, 31, 20, 20, 2, 12.3, 3.6, 2.71, 1)
        self.assertTrue(line.startswith("DONE | searches 5 (5 answered) | opened 31 | useful 20/20"))


# ---- whole pipeline on random fake webs ------------------------------------------------------

ON = "affordance design interface principles explained with examples. " * 25
OFF = "football league match score coach goal season. " * 25
QUERIES = ["affordance design interface %d" % i for i in range(5)]


class Web:
    """A fake web. Page quality and speed are a pure function of (seed, url), so it is thread-safe."""

    def __init__(self, seed, p_on, p_off, p_fail, hosts, lat):
        self.seed, self.p_on, self.p_off, self.p_fail, self.hosts, self.lat = seed, p_on, p_off, p_fail, hosts, lat
        self.opened = Counter()

    def search(self, query, k=10, first=0, budget=None):
        qi = int(query.split()[-1]) if query.split()[-1].isdigit() else 9
        res = [{"title": "r", "url": "https://h%d.org/%d/%d/%d" % ((i * 5 + qi * 3 + first) % self.hosts, qi, first, i),
                "snippet": "", "lane": "fake"} for i in range(k)]
        return {"query": query, "engine": "fake", "results": res}

    def fetch(self, url, mode="quick", end=None):
        self.opened[url] += 1
        r = random.Random("%s|%s" % (self.seed, url))
        time.sleep(r.expovariate(1 / self.lat))
        x = r.random()
        if x < self.p_fail:
            return {"url": url, "ok": False, "error": "http 403"}
        text = ON if r.random() < self.p_on / max(1e-9, 1 - self.p_fail) else OFF
        return {"url": url, "ok": True, "via": "fake", "title": "t", "text": text, "ms": 1}


class Pipeline(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="ff-gov-")
        self.patches = [mock.patch.object(plan, "PATH", os.path.join(self.tmp, "lanes.json")),
                        mock.patch.object(cache, "sweep"), mock.patch.object(pipeline, "FILL_S", 1.2)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_web(self, web, pages=20, budget=0.5, queries=QUERIES):
        with mock.patch.object(search, "search", web.search), mock.patch.object(route, "fetch", web.fetch):
            t = time.monotonic()
            r = pipeline.research(queries, pages=pages, budget=budget, chars=50)
            r["wall"] = time.monotonic() - t
            return r

    def test_good_web_is_done_fast_and_opens_few_pages(self):
        w = Web("a", p_on=0.8, p_off=0.1, p_fail=0.1, hosts=25, lat=0.01)
        r = self.run_web(w)
        self.assertEqual(r["verdict"], "DONE", r["report"])
        self.assertEqual(len(r["pages"]), 20)
        self.assertLess(r["wall"], 0.5)
        self.assertLessEqual(r["pages_opened"], 60)
        self.assertTrue(all("affordance" in p["text"] for p in r["pages"]))     # off-topic never returned
        self.assertEqual(r["next"], "")

    def test_off_topic_pages_are_counted_not_returned(self):
        w = Web("b", p_on=0.55, p_off=0.35, p_fail=0.1, hosts=25, lat=0.005)
        r = self.run_web(w)
        self.assertGreater(r["pages_off_topic"], 0)
        self.assertTrue(all("football" not in p["text"] for p in r["pages"]))

    def test_short_web_says_short_and_tells_what_to_do(self):
        w = Web("c", p_on=0.1, p_off=0.5, p_fail=0.4, hosts=25, lat=0.005)
        r = self.run_web(w)
        self.assertTrue(r["verdict"].startswith("SHORT"), r["report"])
        self.assertEqual(r["verdict"], "SHORT %d/20" % r["pages_useful"])
        self.assertIn("ff get", r["next"])
        self.assertLess(r["wall"], 1.2 + 0.5)                                    # hard cap holds
        self.assertGreaterEqual(r["rounds"], 2)                                  # it tried to fill on its own

    def test_dead_search_retries_by_itself(self):
        w = Web("d", p_on=0.8, p_off=0.1, p_fail=0.1, hosts=25, lat=0.005)
        calls = Counter()
        real = w.search

        def flaky(query, k=10, first=0, budget=None):
            calls[query] += 1
            if calls[query] == 1:
                return {"query": query, "engine": "", "results": [], "error": "x: too slow"}
            return real(query, k, first, budget)
        with mock.patch.object(search, "search", flaky), mock.patch.object(route, "fetch", w.fetch):
            r = pipeline.research(QUERIES, pages=20, budget=0.4, chars=50)
        self.assertEqual(r["verdict"], "DONE", r["report"])
        self.assertGreaterEqual(r["rounds"], 2)

    def test_site_spread(self):
        w = Web("e", p_on=0.9, p_off=0.0, p_fail=0.05, hosts=40, lat=0.003)
        r = self.run_web(w)
        per = Counter(pipeline.host(p["url"]) for p in r["pages"])
        self.assertLessEqual(max(per.values()), 4)
        self.assertGreaterEqual(r["sources"], 8)

    def test_one_site_web_still_finishes_in_time(self):
        w = Web("f", p_on=0.9, p_off=0.0, p_fail=0.05, hosts=1, lat=0.003)
        r = self.run_web(w, budget=0.6)
        self.assertEqual(r["verdict"], "DONE", r["report"])
        self.assertLess(r["wall"], 0.9)                                          # grace time, not the hard cap

    def test_stuck_pages_do_not_stall_the_fill(self):
        class Stuck(Web):
            def fetch(self, url, mode="quick", end=None):
                if random.Random("stuck|" + url).random() < 0.4:
                    time.sleep(2.5)                                 # never lands inside the time cap
                return Web.fetch(self, url, mode, end)
        w = Stuck("h", p_on=0.9, p_off=0.0, p_fail=0.05, hosts=40, lat=0.003)
        r = self.run_web(w, budget=0.5)
        self.assertEqual(r["verdict"], "DONE", r["report"])
        self.assertLess(r["wall"], 1.0 + 0.4)

    def _lanes(self, *lanes):
        for p in (mock.patch.object(plan, "LANES", tuple(lanes)), mock.patch.object(plan, "keys", lambda: {}),
                  mock.patch.object(cache, "get", return_value=None), mock.patch.object(cache, "put")):
            p.start()
            self.addCleanup(p.stop)

    def test_fill_rounds_never_break_caps(self):
        """Every refill search goes through plan.pick, so the hour cap holds however many rounds run."""
        from ffcore import engines
        calls = Counter()
        hits = [{"title": "affordance design interface guide %d" % i, "url": "https://s%d.org/p" % i, "snippet": "affordance design interface"}
                for i in range(12)]

        def lane_fn(q, f, k, t):
            calls["capped"] += 1
            return hits, ""
        lane = engines.Lane("capped", lane_fn, "keyless", "A", "", 100, 3, 0, True)
        self._lanes(lane)
        dead = {"url": "x", "ok": False, "error": "http 403"}
        with mock.patch.object(route, "fetch", lambda u, m="quick", e=None: dict(dead, url=u)):
            r = pipeline.research(QUERIES, pages=20, budget=0.4, chars=50)
        self.assertLessEqual(calls["capped"], 3)                       # hour cap = 3
        self.assertTrue(r["verdict"].startswith("SHORT"))
        self.assertEqual(plan.status()["capped"]["state"], "capped")

    def test_blocked_lane_is_not_called_again_in_any_round(self):
        from ffcore import engines
        calls = Counter()
        junk = [{"title": "HP Support", "url": "https://hp.com/%d" % i, "snippet": "drivers"} for i in range(10)]
        good = [{"title": "affordance design interface %d" % i, "url": "https://g%d.org/p" % i,
                 "snippet": "affordance design interface"} for i in range(12)]

        def blocked(q, f, k, t):
            calls["bing"] += 1
            return junk, ""
        scrape = engines.Lane("bing", blocked, "scrape", "A", "", 30, 10, 60, True)       # real scrape pace: 60 s
        api = engines.Lane("api", lambda q, f, k, t: (good, ""), "keyless", "A", "", 100, 100, 0, True)
        self._lanes(scrape, api)
        w = Web("j", p_on=0.9, p_off=0.0, p_fail=0.1, hosts=40, lat=0.003)
        with mock.patch.object(route, "fetch", w.fetch):
            pipeline.research(QUERIES, pages=20, budget=0.4, chars=50)
            pipeline.research(QUERIES + ["affordance design interface extra"], pages=20, budget=0.4, chars=50)
        self.assertEqual(calls["bing"], 1)                             # first junk answer -> rests 24 h, never asked again
        self.assertTrue(plan.status()["bing"]["state"].startswith("resting"))

    def test_binary_files_are_never_opened(self):
        w = Web("i", p_on=0.9, p_off=0.0, p_fail=0.0, hosts=40, lat=0.002)
        real = w.search

        def with_pdfs(query, k=10, first=0, budget=None):
            out = real(query, k, first, budget)
            out["results"] = [dict(r, url=r["url"] + ".pdf") if i % 2 == 0 else r for i, r in enumerate(out["results"])]
            return out
        with mock.patch.object(search, "search", with_pdfs), mock.patch.object(route, "fetch", w.fetch):
            r = pipeline.research(QUERIES, pages=20, budget=0.5, chars=50)
        self.assertEqual(r["verdict"], "DONE", r["report"])
        self.assertFalse([u for u in w.opened if u.endswith(".pdf")])

    def test_belief_is_learned_and_saved(self):
        a0 = plan.hit()
        w = Web("g", p_on=0.3, p_off=0.4, p_fail=0.3, hosts=30, lat=0.003)
        for _ in range(3):
            self.run_web(w, budget=0.4)
        a1, b1 = plan.hit()
        self.assertLess(a1 / (a1 + b1), a0[0] / sum(a0))

    def test_simulation_of_random_webs(self):
        """Many random webs. Honesty is absolute; success must match the sizing math."""
        rng = random.Random(2026)
        n_web = good_web = good_done = 0
        stats = {"runs": 0, "lies": 0, "leaks": 0, "late": 0, "over_open": 0}
        for i in range(60):
            p_on = rng.choice([0.9, 0.8, 0.65, 0.5, 0.3, 0.1])
            p_fail = rng.choice([0.0, 0.1, 0.2])
            p_off = max(0.0, min(1 - p_on - p_fail, rng.random() * 0.3))
            w = Web("s%d" % i, p_on, p_off, p_fail, rng.choice([4, 12, 30, 60]), rng.choice([0.002, 0.01, 0.03]))
            r = self.run_web(w, budget=0.5)
            stats["runs"] += 1
            texts_ok = all("affordance" in p["text"] for p in r["pages"])
            stats["leaks"] += not texts_ok
            stats["lies"] += (r["verdict"] == "DONE") != (len(r["pages"]) >= 20)
            stats["late"] += r["wall"] > 1.2 + 0.6
            stats["over_open"] += r["pages_opened"] > pipeline.MAX_OPEN
            n_web += 1
            if p_on >= 0.5 and w.hosts >= 12:                  # a web that can supply 20 useful pages
                good_web += 1
                good_done += r["verdict"] == "DONE"
        self.assertEqual(stats["lies"], 0, stats)
        self.assertEqual(stats["leaks"], 0, stats)
        self.assertEqual(stats["late"], 0, stats)
        self.assertEqual(stats["over_open"], 0, stats)
        self.assertGreaterEqual(good_done / good_web, 0.97, (good_done, good_web))


if __name__ == "__main__":
    unittest.main()
