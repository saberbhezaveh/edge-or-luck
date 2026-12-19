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
                            out=out.append, up=lambda address: False)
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
