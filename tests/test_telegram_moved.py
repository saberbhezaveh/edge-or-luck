import json

from analysis.directory import telegram_moved as T


def _send(feed_has, calls):
    def send(url, body, headers, method="POST"):
        calls.append(url.rsplit("/", 1)[-1].split("?")[0])
        if "createSession" in url:
            return 200, json.dumps({"accessJwt": "t", "did": "did:x"})
        if "getAuthorFeed" in url:
            return 200, (T.MARK if feed_has else "[]")
        return 200, json.dumps({"uri": "at://did:x/app.bsky.feed.post/abc", "cid": "c"})
    return send


ENV = {"BLUESKY_HANDLE": "h.bsky.social", "BLUESKY_APP_PASSWORD": "p"}


def test_says_it_once_and_not_twice():
    calls = []
    assert T.run(ENV, _send(False, calls), lambda s: None, live=True) == 0
    assert calls[-1] == "com.atproto.repo.createRecord"
    calls = []
    assert T.run(ENV, _send(True, calls), lambda s: None, live=True) == 0
    assert "com.atproto.repo.createRecord" not in calls


def test_a_dry_run_posts_nothing():
    calls = []
    assert T.run(ENV, _send(False, calls), lambda s: None, live=False) == 0
    assert calls == []


def test_the_new_address_is_a_link_and_the_text_fits():
    assert len(T.TEXT) <= 300
    from analysis.directory import post
    assert post.link_facet(T.TEXT, T.LABEL, T.LINK)
