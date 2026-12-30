from analysis.directory import fix_links as F, links, post


def _held():
    return {"version": 1, "runs": {
        "a": {"mastodon": {"id": "1", "media": ["9"], "text": "x t.me/qoirot_research/5"},
              "devto": {"id": "2", "text": "y t.me/qoirot_research/5"}},
        "b": {"mastodon": {"id": "3", "media": [], "text": "no telegram here"}}}}


def test_only_posts_still_showing_the_old_address_are_edited(monkeypatch):
    monkeypatch.setattr(links, "load", lambda *a, **k: _held())
    seen = []
    monkeypatch.setattr(F, "_get", lambda url: (
        {"content": "t.me/QARBEQ/5"} if "statuses" in url
        else {"body_markdown": "t.me/QARBEQ/5", "title": "T", "cover_image": None}))
    monkeypatch.setattr(post, "mastodon_edit", lambda i, t, m, e: seen.append(("m", i, t, m)) or {"ok": True, "detail": "ok"})
    monkeypatch.setattr(post, "devto_edit", lambda i, ti, t, e, cover="": seen.append(("d", i, ti, t)) or {"ok": True, "detail": "ok"})
    bad = F.run(environ={"MASTODON_INSTANCE": "https://m.example"}, out=lambda s: None, sleep=lambda s: None, live=True)
    assert bad == 0
    assert seen == [("m", "1", "x t.me/qoirot_research/5", ["9"]), ("d", "2", "T", "y t.me/qoirot_research/5")]


def test_a_dry_run_and_an_already_right_post_change_nothing(monkeypatch):
    monkeypatch.setattr(links, "load", lambda *a, **k: _held())
    monkeypatch.setattr(F, "_get", lambda url: {"content": "t.me/qoirot_research/5", "body_markdown": "t.me/qoirot_research/5", "title": "T"})
    monkeypatch.setattr(post, "mastodon_edit", lambda *a, **k: (_ for _ in ()).throw(AssertionError("edited")))
    monkeypatch.setattr(post, "devto_edit", lambda *a, **k: (_ for _ in ()).throw(AssertionError("edited")))
    assert F.run(environ={"MASTODON_INSTANCE": "https://m.example"}, out=lambda s: None, sleep=lambda s: None, live=True) == 0
    assert F.run(environ={"MASTODON_INSTANCE": "https://m.example"}, out=lambda s: None, sleep=lambda s: None, live=False) == 0
