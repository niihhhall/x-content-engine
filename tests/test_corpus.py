"""Corpus selection and engagement weighting."""
import pytest

from engine.voice.corpus import Candidate, corpus_text, engagement, keep, weights


def cand(tid, kind="post", text="a real tweet with words", likes=0, replies=0, reposts=0, bookmarks=0,
         links=()):
    return Candidate(tid, kind, text, likes, replies, reposts, bookmarks, tuple(links))


def test_engagement_formula():
    c = cand("1", likes=4, replies=1, reposts=2, bookmarks=3)
    assert engagement(c, 47) == pytest.approx((4 + 2 + 4 + 9) / 47)
    assert engagement(c, 0) == 19  # followers floor of 1


def test_weights_normalize_and_reply_base():
    cands = [cand("lo"), cand("hi", likes=10), cand("mid", likes=5), cand("r", "reply", likes=10)]
    w = weights(cands, 47, reply_weight=0.5)
    assert w["lo"] == pytest.approx(1.0)
    assert w["hi"] == pytest.approx(2.0)
    assert w["mid"] == pytest.approx(1.5)
    assert w["r"] == pytest.approx(0.5 * 2.0)


def test_weights_all_equal_engagement():
    w = weights([cand("a"), cand("b")], 47, 0.5)
    assert w == {"a": 1.0, "b": 1.0}


def test_keep_rules():
    assert not keep(cand("1", "retweet"), True)
    assert not keep(cand("2", "reply", "@justinsunyt 👀"), True)
    assert not keep(cand("3", "reply", "@a @b short one"), True)          # 9 chars after mentions
    assert keep(cand("4", "reply", "@acadictive joined the waitlist! 👀"), True)
    assert not keep(cand("5", "reply", "@acadictive joined the waitlist! 👀"), False)
    assert keep(cand("6", "quote"), True)
    assert not keep(cand("7", "post", "https://t.co/abc123"), True)       # media only


def test_corpus_text_strips_mentions_and_media_links():
    r = cand("1", "reply", "@a @b this is the point https://t.co/media1")
    assert corpus_text(r) == "this is the point"
    p = cand("2", "post", "read this https://t.co/link1", links=["https://t.co/link1"])
    assert corpus_text(p) == "read this https://t.co/link1"
    # posts keep a leading mention (only replies are stripped)
    assert corpus_text(cand("3", "post", "@agentmail shipped it")) == "@agentmail shipped it"
