"""Kind classifier, with fixtures shaped like xquik~x-tweet-scraper rich output."""
from engine.sources.x_load import (account_conflict_target, classify_kinds, full_text, parse_x_date,
                                    strip_leading_mentions)

ME = "1031468557773590528"
OTHER = "1068152415210430464"


def item(tid, text="hello", *, conv=None, reply_to_user=None, reply_to=None, display_start=0,
         retweet=False, quote=False, **extra):
    data = {
        "id": tid, "text": text, "conversationId": conv or tid,
        "isReply": reply_to_user is not None, "isRetweet": retweet, "isQuoteStatus": quote,
        "displayTextRange": [display_start, len(text)],
        "createdAt": "Wed Oct 07 10:12:55 +0000 2026",
        "author": {"id": ME, "username": "example_user", "followers": 47},
    }
    if reply_to_user:
        data.update(inReplyToUserId=reply_to_user, inReplyToId=reply_to)
    data.update(extra)
    return data


def test_post_retweet_quote():
    kinds = classify_kinds([item("1"), item("2", "RT @x: hi", retweet=True), item("3", quote=True)], ME)
    assert kinds == {"1": "post", "2": "retweet", "3": "quote"}


def test_retweet_of_a_quote_is_retweet():
    assert classify_kinds([item("1", retweet=True, quote=True)], ME) == {"1": "retweet"}


def test_reply_to_someone_else():
    r = item("2", "@lets_dig_deeper IRA", conv="100", reply_to_user=OTHER, reply_to="100", display_start=17)
    assert classify_kinds([r], ME) == {"2": "reply"}


def test_self_thread_marks_head_and_continuations():
    head = item("10", "1/ a thread")
    c1 = item("11", "2/ more", conv="10", reply_to_user=ME, reply_to="10")
    c2 = item("12", "3/ end", conv="10", reply_to_user=ME, reply_to="11")
    assert classify_kinds([head, c1, c2], ME) == {"10": "thread", "11": "thread", "12": "thread"}


def test_true_self_thread_walks_every_hop_back_to_root():
    head = item("30", "1/ a thread")
    hops = [item(str(31 + n), f"{n + 2}/ more", conv="30", reply_to_user=ME, reply_to=str(30 + n))
            for n in range(3)]
    other_post = item("40", "unrelated post")
    kinds = classify_kinds([head, *hops, other_post], ME)
    assert kinds == {"30": "thread", "31": "thread", "32": "thread", "33": "thread", "40": "post"}


def test_reply_chain_through_someone_else_is_not_thread():
    # my post -> @someone replies (not in my scrape) -> my reply to them -> my reply to my reply
    post = item("50", "a post")
    to_them = item("52", "@someone good point", conv="50", reply_to_user=OTHER, reply_to="51",
                   display_start=9)
    to_me = item("53", "@someone also this", conv="50", reply_to_user=ME, reply_to="52",
                 display_start=9)
    assert classify_kinds([post, to_them, to_me], ME) == {"50": "post", "52": "reply", "53": "reply"}
    # same chain without the leading mention still is not a thread: hop 52 is a reply to someone else
    to_me_clean = item("53", "also this", conv="50", reply_to_user=ME, reply_to="52")
    assert classify_kinds([post, to_them, to_me_clean], ME)["50"] == "post"


def test_account_conflict_target():
    assert account_conflict_target({"id": "123", "username": "a"}) == "x_user_id"
    assert account_conflict_target({"username": "a"}) == "handle"
    assert account_conflict_target({"id": None, "username": "a"}) == "handle"


def test_self_reply_under_someone_elses_conversation_is_reply():
    # replying to my own reply in another user's thread: root not mine, leading mention present
    r = item("21", "@someone also this", conv="500", reply_to_user=ME, reply_to="20", display_start=9)
    assert classify_kinds([r], ME) == {"21": "reply"}


def test_article():
    assert classify_kinds([item("1", article={"title": "x"})], ME) == {"1": "article"}


def test_lone_post_is_not_thread():
    # a post nobody (including me) replied to stays a post
    assert classify_kinds([item("1"), item("2", conv="2")], ME) == {"1": "post", "2": "post"}


def test_helpers():
    assert strip_leading_mentions("@a @b_c  joined the waitlist") == "joined the waitlist"
    assert parse_x_date("Wed Oct 07 10:12:55 +0000 2026").isoformat() == "2026-10-07T10:12:55+00:00"
    long = item("1", "short", noteTweet={"text": "short but much longer"})
    assert full_text(long) == "short but much longer"
