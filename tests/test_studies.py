"""The Form 4 study's words, page and posting: numbers add up, texts fit, a
page that is not up stops the posts, and nothing is said twice."""
import json
from pathlib import Path

import pytest

from analysis.directory import links, post, posts, publish, publish_study, studies

RESULT = {
    "not_graded_for_open_volume": 162,
    "people_who_sold_more_than_they_bought_on_the_market": 22708,
    "persons_with_open_market_fills": 33327,
    "pools": {"10": 169, "100": 9, "25": 41, "50": 17},
    "population": 169,
    "quarters": ["2026q3", "2026q2", "2026q1", "2025q4", "2025q3", "2025q2",
                 "2025q1", "2024q4", "2024q3", "2024q2", "2024q1", "2023q4"],
    "span_days_median": 649,
    "stages": {"a line could not be read": 5, "cleared_luck_below_bar": 2},
    "trips_median": 15,
    "verdicts": {"not_proven": 7},
}


def test_the_recorded_result_adds_up():
    f = studies.facts(RESULT)
    assert f["graded"] == 7 and f["passed"] == 0 and f["failed"] == 7
    bad = dict(RESULT, not_graded_for_open_volume=100)
    with pytest.raises(studies.Inconsistent):
        studies.facts(bad)


def test_every_text_fits_and_names_the_source():
    said = studies.texts(RESULT)
    assert len(said["bluesky"]) <= posts.BLUESKY_LIMIT
    assert posts.mastodon_length(said["mastodon"]) <= 390
    assert len(said["telegram"]) <= posts.TELEGRAM_LIMIT
    for key in ("bluesky", "mastodon", "telegram"):
        assert "SEC Form 4" in said[key]
        assert publish_study.sane(said[key], 100000) == []
    title, body = said["devto"]
    assert "SEC Form 4" in body and "162" in title
    # nothing overclaims
    blob = json.dumps(said).lower()
    assert "skilled" not in blob and "insiders are" not in blob


def test_the_page_says_the_same_numbers_and_holds_no_name():
    html = studies.page(RESULT)
    for needle in ("169", "162", "33,327", "22,708", "form4-study.json",
                   "preregistration-form4-study.md"):
        assert needle in html
    assert "Jane" not in html


def test_a_page_that_is_not_up_stops_the_posts(tmp_path):
    out = []
    got = publish_study.say(RESULT, live=True, environ={}, store=tmp_path / "p.json",
                            out=out.append, up=lambda address: False, sleep=lambda s: None)
    assert got[0]["detail"] == "page not up" and not (tmp_path / "p.json").exists()


def test_a_dry_run_says_nothing_and_writes_nothing(tmp_path):
    out = []
    got = publish_study.say(RESULT, live=False, environ={},
                            store=tmp_path / "p.json", out=out.append)
    assert {r["detail"] for r in got} == {"dry run"}
    assert not (tmp_path / "p.json").exists()


def test_it_says_each_platform_once_and_never_twice(tmp_path, monkeypatch):
    sent = []

    def ok(name):
        def go(*a, **k):
            sent.append(name)
            return {"ok": True, "id": name + "-1",
                    "url": "https://example.org/" + name, "detail": "posted"}
        return go
    monkeypatch.setattr(post, "telegram", ok("telegram"))
    monkeypatch.setattr(post, "mastodon", ok("mastodon"))
    monkeypatch.setattr(post, "devto", ok("devto"))
    monkeypatch.setattr(publish, "_bluesky", lambda *a, **k: ok("bluesky")())
    monkeypatch.setattr(post, "bluesky_session", lambda e, s: {})
    monkeypatch.setattr(publish, "_link", lambda *a, **k: [])
    monkeypatch.setattr(publish, "_settled", lambda *a, **k: False)
    store = tmp_path / "posts.json"
    kw = dict(live=True, environ={}, store=store, out=lambda s: None,
              up=lambda address: True, sleep=lambda s: None)
    publish_study.say(RESULT, **kw)
    publish_study.say(RESULT, **kw)
    assert sorted(sent) == ["bluesky", "devto", "mastodon", "telegram"]
    held = links.load(store)
    assert set(held["runs"][studies.FORM4_ID]) == set(links.PLATFORMS)


def test_the_workflow_and_the_site_hook_exist():
    root = Path(__file__).resolve().parents[1]
    text = (root / ".github" / "workflows" / "post-study.yml").read_text(
        encoding="utf-8")
    assert "analysis.directory.publish_study" in text and "coin-flip" in text
    assert "workflow_dispatch" in text and "schedule" not in text
    assert "studies.write" in (root / "analysis" / "directory"
                               / "render.py").read_text(encoding="utf-8")


def test_telegram_links_are_set_apart():
    from analysis.directory import voices
    urls = {"telegram": "t", "mastodon": "m", "devto": "d", "bluesky": "b"}
    assert voices.also_on("telegram", urls) == "Also: Mastodon: m\n\nDev.to: d\n\nBluesky: b"
    assert "\n\nMastodon" not in voices.also_on("devto", urls)


def test_venue_notes_are_counted_by_kind_without_addresses():
    from analysis.directory import run
    got = run._kinds([
        {"said": ["forward page 0: attempt 1: status 429 body ''"]},
        {"said": ["attempt 1: status 429 body ''", "attempt 2: status 500 body ''"]},
        {"said": ["forward: stopped after 40 pages"]}, {"said": []}])
    assert got == "status 429: 2, status 500: 1, stopped early: 1"


# --- the coin-flip study --------------------------------------------------

import json as _json
from pathlib import Path as _Path

from analysis.directory import coinflip, publish_study, posts as _posts


def _bench():
    return _json.loads((_Path(__file__).resolve().parents[1] / "data" /
                        "directory" / "null-benchmark.json").read_text())


def test_coin_flip_texts_fit_and_say_where_the_data_is_from():
    said = coinflip.texts(_bench())
    link = coinflip.article_url()
    assert publish_study.sane(said["bluesky"], _posts.BLUESKY_LIMIT,
                              marker=coinflip.MARKER) == []
    assert publish_study.sane(said["mastodon"], _posts.MASTODON_LIMIT,
                              _posts.mastodon_length, coinflip.MARKER) == []
    assert publish_study.sane(said["telegram"], _posts.TELEGRAM_LIMIT,
                              marker=coinflip.MARKER) == []
    title, body = said["devto"]
    assert publish_study.sane(body, _posts.DEVTO_LIMIT,
                              marker=coinflip.MARKER) == []
    assert link in said["telegram"] and "1.6%" in said["telegram"]
    assert "0.0%" not in said["telegram"]       # disposition: not graded


def test_coin_flip_refuses_numbers_that_do_not_add_up():
    import copy
    import pytest
    bad = copy.deepcopy(_bench())
    bad["kinds"]["fair"]["passed"] = 400
    with pytest.raises(coinflip.Inconsistent):
        coinflip.texts(bad)
    bad = copy.deepcopy(_bench())
    bad["may_publish"] = False
    with pytest.raises(coinflip.Inconsistent):
        coinflip.texts(bad)


def test_coin_flip_page_holds_no_address_and_lists_every_kind():
    text = coinflip.page(_bench())
    assert text.count("<tr>") == 6
    assert "0x" not in text


# --- the front page, the articles page and the menu ---------------------------

from analysis.directory import home


def _runs():
    import datetime as dt
    from analysis.directory import run
    one = lambda src, h, m, status, read, passed: run._entry(
        src, dt.datetime(2026, 12, 19, h, m), status, read_end_to_end=read,
        taken=25, usable=read, verdicts={"proven": passed,
                                         "not_proven": read - passed})
    return [one("polymarket", 8, 2, "published", 18, 2),
            one("hip3", 8, 29, "published", 24, 2),
            one("hip3", 5, 32, "held", 23, 0)]


def test_front_page_links_every_part_and_hides_held_runs():
    page = home.page(_runs())
    for target in ("directory.html", "inspect.html", "articles.html",
                   "door-one.html", "posts/polymarket-20261219T0802.html"):
        assert target in page
    assert "hip3-20261219T0532" not in page
    assert "builder-deployed" in page


def test_menu_is_added_once_and_only_to_pages_without_one(tmp_path):
    (tmp_path / "posts").mkdir()
    one = tmp_path / "posts" / "x.html"
    one.write_text("<html><head><style>a{}</style></head><body><h1>x</h1>",
                   encoding="utf-8")
    tool = tmp_path / "inspect.html"
    tool.write_text("<html><head><style>a{}</style></head><body>t",
                    encoding="utf-8")
    own = tmp_path / "index.html"
    own.write_text("<html><head><style>a{}</style></head><body>mine",
                   encoding="utf-8")
    home.add_menu(tmp_path)
    home.add_menu(tmp_path)
    text = one.read_text(encoding="utf-8")
    assert text.count("site-menu") == 1 and 'href="../index.html"' in text
    assert "site-menu" in tool.read_text(encoding="utf-8")
    assert "site-menu" not in own.read_text(encoding="utf-8")


def test_the_name_in_the_menu_is_not_a_link_and_home_is():
    line = home.menu("index.html")
    assert '<span class="brand" role="img" aria-label="QOIROT"><svg' in line
    assert 'class="brand" href' not in line
    assert '<a href="index.html" class="on">Home</a>' in line


def test_no_address_a_post_already_links_to_goes_missing(tmp_path):
    """The posts on four platforms link to these. They must stay."""
    from analysis.directory import render
    render.write(tmp_path, _runs())
    for name in ("directory.html", "index.html", "articles.html",
                 "studies/coin-flip.html"):
        assert (tmp_path / name).exists(), name
    assert (tmp_path / "posts" / "polymarket-20261219T0802.html").exists()


def test_a_page_that_shows_up_a_little_late_is_waited_for(tmp_path):
    seen = []
    naps = []
    def up(address):
        seen.append(address)
        return len(seen) >= 3
    got = publish_study.say(RESULT, live=True, environ={}, store=tmp_path / "p.json",
                            out=lambda *a: None, up=up, sleep=naps.append)
    assert len(seen) == 3 and naps == [30, 30] and not any(g.get("detail") == "page not up" for g in got)


def test_a_page_that_never_comes_up_is_reported_so_the_run_can_go_red(tmp_path):
    got = publish_study.say(RESULT, live=True, environ={}, store=tmp_path / "p.json",
                            out=lambda *a: None, up=lambda address: False, sleep=lambda s: None)
    assert publish_study.page_missing(got) is True
    assert publish_study.page_missing([{"platform": "telegram", "ok": True}]) is False
    assert publish_study.page_missing(None) is False


def test_a_platform_that_is_down_for_a_moment_is_tried_again_in_the_same_run():
    assert publish_study.transient("status 503 <!DOCTYPE html>") and publish_study.transient("URLError(timed out)")
    assert not publish_study.transient("status 422 text too long") and not publish_study.transient("not sent: x")
    assert publish_study.RETRY_WAITS == (30, 90, 240) and "telegram" not in publish_study.RETRY_PLATFORMS


def test_mastodon_down_then_up_is_said_in_one_run(tmp_path, monkeypatch):
    from analysis.directory import post, publish
    calls = {"mastodon": 0}
    def good(name):
        return lambda *a, **k: {"ok": True, "id": name + "-1", "url": "https://example.org/" + name, "detail": "posted"}
    def mastodon(*a, **k):
        calls["mastodon"] += 1
        if calls["mastodon"] < 3:
            return {"ok": False, "detail": "status 503 <!DOCTYPE html>"}
        return {"ok": True, "id": "m-1", "url": "https://example.org/m", "detail": "posted"}
    monkeypatch.setattr(post, "telegram", good("telegram"))
    monkeypatch.setattr(post, "mastodon", mastodon)
    monkeypatch.setattr(post, "devto", good("devto"))
    monkeypatch.setattr(publish, "_bluesky", lambda *a, **k: good("bluesky")())
    monkeypatch.setattr(post, "bluesky_session", lambda e, s: {})
    monkeypatch.setattr(publish, "_link", lambda *a, **k: [])
    monkeypatch.setattr(publish, "_settled", lambda *a, **k: False)
    naps, store = [], tmp_path / "posts.json"
    publish_study.say(RESULT, live=True, environ={}, store=store, out=lambda s: None,
                      up=lambda address: True, sleep=naps.append)
    assert calls["mastodon"] == 3 and naps == [30, 90]
    assert links.load(store)["runs"][studies.FORM4_ID]["mastodon"]["id"] == "m-1"
