"""Fact check gate, brief enrichment, article reader and run logging. No web calls.

The fact check tests use fastfetch's real `decide` maths (local, no web) with a
fake search and a fake judge, so the gate is tested against the real labels.
"""
import pytest
from fakes import FakeConn

from engine.pipeline import enrich as enrich_mod
from engine.pipeline import factcheck as fc
from engine.research import fastfetch as ff
from engine.sources import news, runlog

TODAY = "2026-10-29"
SITES = ["help.example-a.com", "news.example-b.org", "docs.example-c.net", "blog.example-d.io",
         "press.example-e.com", "ref.example-f.org"]


def fake_research(answer_text="X Articles can be up to 25,000 characters for Premium users."):
    calls = []

    def research(angles, pages=6, **kwargs):
        calls.append((list(angles), pages))
        # distinct wording per site: ff groups near-copies (over 50% shared text) as one source
        words = ["alpha", "bravo", "charlie", "delta", "echo", "foxtrot", "golf", "hotel"]
        found = [{"url": f"https://{s}/x-articles-{len(calls)}", "title": f"Page {i}",
                  "text": f"{answer_text if i == 0 else ''} " + " ".join(
                      f"{w}{i}{j}" for j, w in enumerate(words * 4))}
                 for i, s in enumerate(SITES[:pages])]
        return ff.FFResult("DONE", f"DONE | useful {len(found)}/{pages}", "", found)
    research.calls = calls
    return research


def claim(**kw):
    base = dict(id="c1", text="X Premium long posts can be up to 25,000 characters.",
                answer="25,000 characters", angles=["X Premium post character limit"],
                half_life_days=180, prominence=0.6, stakes=10, expect="reference")
    base.update(kw)
    return fc.Claim(**base)


@pytest.fixture(autouse=True)
def isolate_raw(monkeypatch, tmp_path):
    monkeypatch.setattr(runlog, "RAW_DIR", tmp_path / "raw")
    monkeypatch.setattr(runlog, "WORKSPACE_ROOT", tmp_path)


# ---------- fact check ----------

def test_default_judge_holds_the_draft_without_searching():
    research = fake_research()
    result = fc.check([claim()], research=research, today=TODAY)
    assert not result.passed and result.rounds == 0
    assert result.claims[0].label == "unchecked" and "no judge" in result.claims[0].why
    assert research.calls == []          # no search quota spent


def test_judge_that_never_takes_a_side_ends_unconfirmed():
    result = fc.check([claim()], judge=lambda c, p: [""] * len(p), research=fake_research(),
                      max_rounds=2, today=TODAY)
    assert not result.passed and result.rounds == 2
    assert result.claims[0].label in ("unconfirmed", "not-found", "unsure")


def test_agreeing_independent_sources_pass():
    research = fake_research()
    result = fc.check([claim()], judge=lambda c, pages: [c.answer] * len(pages),
                      research=research, today=TODAY)
    r = result.claims[0]
    assert result.passed, result.held_reasons()
    assert r.label in ("verified", "likely") and len(r.sources) >= 2
    assert research.calls and research.calls[0][0] == ["X Premium post character limit"]


def test_web_disagreeing_with_draft_holds():
    result = fc.check([claim()], judge=lambda c, pages: ["10,000 characters"] * len(pages),
                      research=fake_research(), today=TODAY)
    assert not result.passed
    assert result.claims[0].web_answer == "10,000 characters"
    assert "web says" in result.claims[0].why


def test_personal_fact_needs_story_bank_entry():
    no_ref = fc.check([claim(id="p1", kind="own", text="I built a WhatsApp agent")], today=TODAY)
    assert not no_ref.passed and "story-bank" in no_ref.claims[0].why
    with_ref = fc.check([claim(id="p1", kind="own", text="I built a WhatsApp agent",
                               story_bank_ref="Shipped: WhatsApp agent")], today=TODAY)
    assert with_ref.passed and with_ref.rounds == 0


def test_failed_search_holds(monkeypatch):
    def broken(angles, **kw):
        raise ff.FastfetchError("ff research failed: no free lane right now")
    result = fc.check([claim()], judge=lambda c, p: [c.answer] * len(p), research=broken, today=TODAY)
    assert not result.passed


def test_claim_ids_are_validated():
    with pytest.raises(ValueError):
        fc.check([claim(id="c1"), claim(id="c1")])
    with pytest.raises(ValueError):
        fc.check([claim(id="x" * 61)])


def test_research_calls_are_logged_when_a_connection_is_given():
    conn = FakeConn()
    fc.check([claim()], judge=lambda c, p: [c.answer] * len(p), research=fake_research(),
             conn=conn, today=TODAY)
    inserts = [p for s, p in conn.sql if s.startswith("INSERT INTO scrape_runs")]
    assert inserts and inserts[0][:2] == ("factcheck", "fastfetch")
    assert set(conn.statuses()) == {"ok"}


def test_as_json_is_serializable():
    import json
    result = fc.check([claim(id="p1", kind="own", story_bank_ref="Receipts")], today=TODAY)
    assert json.loads(json.dumps(result.as_json()))["passed"] is True


# ---------- enrichment ----------

def test_enrich_dedupes_citations_and_logs():
    def research(angles, **kw):
        pages = [{"url": "https://a.example/1", "title": "A"}, {"url": "https://a.example/1", "title": "A"},
                 {"url": "https://b.example/2", "title": "B"}]
        return ff.FFResult("DONE", "DONE | useful 3/8", "", pages)
    conn = FakeConn()
    ev = enrich_mod.enrich(["a", "b", "c"], conn=conn, research=research)
    assert ev.done and ev.scrape_run_id == 1
    assert ev.citations() == [{"url": "https://a.example/1", "title": "A"},
                              {"url": "https://b.example/2", "title": "B"}]


def test_enrich_failure_is_short_not_an_exception():
    def broken(angles, **kw):
        raise ff.FastfetchError("timed out")
    ev = enrich_mod.enrich(["a"], research=broken)
    assert not ev.done and "timed out" in ev.report


# ---------- article reader ----------

ARTICLE = "A long article body about AI agents. " * 20


def fake_get(pages, verdict="DONE"):
    def get(urls, **kw):
        assert kw["deep"] and kw["topic"]
        return ff.FFResult(verdict, f"{verdict} | opened 1", "", pages)
    return get


def test_read_article_stores_on_topic_page():
    conn = FakeConn()
    page = {"url": "https://n.example/a", "title": "T", "text": ARTICLE, "ok": True, "on_topic": True}
    res = news.read_article(conn, "https://n.example/a", "AI agents", get=fake_get([page]))
    assert (res.item_id, res.status) == (7, "stored")
    insert = next(p for s, p in conn.sql if s.startswith("INSERT INTO source_items"))
    assert insert[:4] == ("news", "https://n.example/a", "T", ARTICLE)
    assert conn.statuses() == ["ok"]


def test_read_article_skips_off_topic_and_short():
    conn = FakeConn()
    off = {"url": "https://n.example/a", "text": ARTICLE, "on_topic": False}
    assert news.read_article(conn, "https://n.example/a", "AI", get=fake_get([off])).status == "off_topic"
    stub = {"url": "https://n.example/a", "text": "Subscribe to read.", "on_topic": True}
    assert news.read_article(conn, "https://n.example/a", "AI", get=fake_get([stub])).status == "short"
    assert not any(s.startswith("INSERT INTO source_items") for s, _ in conn.sql)


def test_read_article_skips_known_url_without_fetching():
    def never(*a, **k):
        raise AssertionError("must not fetch")
    res = news.read_article(FakeConn(existing_item=42), "https://n.example/a", "AI", get=never)
    assert (res.item_id, res.status) == (42, "exists")


def test_read_article_validates_input():
    with pytest.raises(ValueError):
        news.read_article(FakeConn(), "ftp://x", "AI")
    with pytest.raises(ValueError):
        news.read_article(FakeConn(), "https://x.example", "  ")
    with pytest.raises(ValueError):
        news.read_article(FakeConn(), "https://x.example", "AI", source="youtube")


# ---------- run logging ----------

def test_run_logged_failure_closes_the_row_and_reraises():
    conn = FakeConn()

    def boom():
        raise KeyError("data")
    with pytest.raises(KeyError):
        runlog.run_logged(conn, "news", "fastfetch", "https://x", boom)
    assert conn.statuses() == ["failed"] and conn.rollbacks == 1
    assert not any(s.startswith("INSERT INTO spend_log") for s, _ in conn.sql)


def test_run_logged_logs_apify_spend_with_run_ref():
    conn = FakeConn()
    runlog.run_logged(conn, "x_me", "apify", "h", lambda: ([{"id": 1}], {"usage_total_usd": 0.05,
                                                                          "apify_run_id": "r9"}))
    spend = next(p for s, p in conn.sql if s.startswith("INSERT INTO spend_log"))
    assert spend == ("apify", 0.05, "scrape_runs:1 apify_run:r9")


# ---------- review fixes ----------

def test_enrich_never_raises_on_bad_angles():
    calls = []

    def research(angles, **kw):
        calls.append(list(angles))
        return ff.FFResult("DONE", "DONE", "", [])
    assert not enrich_mod.enrich(["", "  "], research=research).done
    enrich_mod.enrich([f"a{i}" for i in range(8)], research=research)
    assert calls == [["a0", "a1", "a2", "a3", "a4"]]          # capped at 5


def test_max_rounds_zero_means_no_search():
    research = fake_research()
    result = fc.check([claim()], judge=lambda c, p: [c.answer] * len(p), research=research,
                      max_rounds=0, today=TODAY)
    assert not result.passed and result.rounds == 0 and research.calls == []


def test_personal_kind_is_case_insensitive():
    result = fc.check([claim(id="p1", kind="Own", text="I built it")], today=TODAY)
    assert not result.passed and "story-bank" in result.claims[0].why


def test_public_claim_without_stated_value_is_held():
    result = fc.check([claim(answer="")], judge=lambda c, p: ["25,000 characters"] * len(p),
                      research=fake_research(), today=TODAY)
    assert not result.passed and "no value" in result.claims[0].why


def test_blank_angles_hold_instead_of_crashing():
    result = fc.check([claim(angles=[""], text="  ")], judge=lambda c, p: [c.answer] * len(p),
                      research=fake_research(), today=TODAY)
    assert not result.passed


def test_url_is_normalized_for_dedupe_and_storage():
    assert news.normalize_url("HTTPS://News.Example/Story/#top") == "https://news.example/Story"
    conn = FakeConn()
    page = {"url": "https://n.example/a/", "title": "T", "text": ARTICLE, "on_topic": True}
    news.read_article(conn, "HTTPS://N.example/a/", "AI", get=fake_get([page]))
    insert = next(p for s, p in conn.sql if s.startswith("INSERT INTO source_items"))
    assert insert[1] == "https://n.example/a"


def test_failed_fetch_report_masks_secrets(monkeypatch):
    monkeypatch.setenv("FF_SERPER_KEY", "sekret-value-123")

    def get(urls, **kw):
        raise ff.FastfetchError("lane failed with key sekret-value-123")
    res = news.read_article(FakeConn(), "https://n.example/a", "AI", get=get)
    assert res.status == "failed" and "sekret-value-123" not in res.report and "<FF_SERPER_KEY>" in res.report


def test_read_article_ignores_pages_for_other_urls():
    other = {"url": "https://other.example/b", "text": ARTICLE, "on_topic": True}
    res = news.read_article(FakeConn(), "https://n.example/a", "AI", get=fake_get([other]))
    assert res.status == "short" and res.item_id is None
