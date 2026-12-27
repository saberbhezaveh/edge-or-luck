"""Series 2 (how much the prices knew) and the queue of series."""
import datetime as dt
import json
import re
from pathlib import Path

import pytest

from analysis.directory import (calib, calibtopics as T, entries, posts,
                                publish_study, series as S, seriesqueue as Q,
                                seriestopics as K)

ROOT = Path(__file__).resolve().parents[1]
DOC = (ROOT / S.P.DOC).read_text(encoding="utf-8")


def _flat(text):
    return re.sub(r"\s+", " ", text)


def _entry():
    e = {"window_from": "2026-10-25T18:15:52+00:00",
         "window_to": "2026-12-20T18:15:52+00:00", "counted": 1000,
         "groups": {n: T._blank() for n in T._names()}, "total": T._blank()}

    def fill(group, n, price, share, horizon="1"):
        for i in range(n):
            yes = i < round(n * share)
            calib.add(e["groups"][group][horizon], price, None, yes)
            calib.add(e["total"][horizon], price, None, yes)
    for group, n, p_day, p_week in (("Crypto", 400, 0.55, 0.52),
                                    ("Sports", 300, 0.8, 0.65),
                                    ("Politics and elections", 200, 0.9, 0.7)):
        fill(group, n, p_day, 0.9 if group != "Crypto" else 0.5, "1")
        fill(group, n, p_week, 0.9 if group != "Crypto" else 0.5, "7")
    return e


def test_the_document_agrees_with_series_2():
    d = _flat(DOC)
    assert "## Series 2" in d
    assert "**Under 25%, 25% to 50%, 50% to 75%, Over 75%**" in d
    assert K.POLL_DAY == ("Under 25%", "25% to 50%", "50% to 75%", "Over 75%")
    assert "**A lot more, A little more, About the same, Less**" in d
    assert K.POLL_WEEK == ("A lot more", "A little more", "About the same", "Less")
    assert "**A lot more** is 10 points or more" in d and K.A_LOT == 10.0
    assert "within 2 points" in d and K.ABOUT == 2.0
    assert "at least **100** markets" in d and K.FEWEST_IN_GROUP == 100
    assert "never sorted by value" in d
    assert "not a ranking" in d.lower()
    assert "the next starts on the first Monday" in d


def test_knowing_is_one_minus_brier_over_a_quarter():
    assert K.knew(0.25 * 10, 10) == pytest.approx(0.0)
    assert K.knew(0.0, 10) == pytest.approx(1.0)
    assert K.knew(0.0, 0) is None


def test_the_facts_are_pooled_first_then_topics_in_the_fixed_order():
    f = K.facts(_entry())
    assert f["rows"][0]["group"] == "All topics"
    assert [r["group"] for r in f["rows"]][1:] == [
        "Crypto", "Sports", "Politics and elections"]
    assert f["change"] is not None and f["ready"]
    assert all(r["day"] is not None for r in f["rows"])
    assert K.change_word(10) == "A lot more" and K.change_word(2) == "A little more"
    assert K.change_word(0) == "About the same" and K.change_word(-3) == "Less"


def test_texts_fit_are_neutral_and_say_it_is_not_a_ranking():
    f = K.facts(_entry())
    for n in range(4):
        p = K.Post(n, f)
        said = p.texts()
        assert len(said["bluesky"]) <= posts.BLUESKY_LIMIT - 30, (p.ID, said["bluesky"])
        assert posts.mastodon_length(said["mastodon"]) <= posts.MASTODON_LIMIT
        assert len(said["telegram"]) <= posts.TELEGRAM_LIMIT
        for platform in ("bluesky", "mastodon", "telegram"):
            assert not publish_study.sane(said[platform], 10_000, len,
                                          "Polymarket"), (p.ID, platform)
        assert not entries.ADDRESS.search(json.dumps(said))
        if p.kind.startswith("answer"):
            assert "ranking" in said["telegram"].lower()
            assert "Not advice" in said["telegram"]
    text = K.Post(1, f).texts()["telegram"]
    # the order of the topics is the plan's, not the values'
    assert text.index("Crypto") < text.index("Sports") < text.index("Politics")


def test_pictures_are_drawn(tmp_path):
    f = K.facts(_entry())
    for n in range(4):
        got = K.Post(n, f).make_charts(tmp_path)
        assert got.exists() and got.stat().st_size > 5_000


def test_the_page_names_no_market_and_says_what_it_does_not_say(monkeypatch):
    monkeypatch.setattr(S, "edition", lambda state=None: _entry())
    html = _flat(K.page({}))
    assert "What this does not say" in html and "not a ranking" in html.lower()
    assert "better or worse" in html
    assert "Politics and elections" in html


class _Mod:
    def __init__(self, slug, ready, days=(0, 3, 7, 10), rounds=1):
        self.SLUG, self.DAYS, self.LATE_DAYS = slug, days, 3
        self._ready = ready
        self._rounds = rounds

    def rounds(self):
        return self._rounds

    def posts_of(self):
        ready = self._ready

        class P:
            number, kind = 0, "question-x"

            def ready(self_):
                return ready
        return [P()]


def test_the_next_series_starts_the_first_monday_after_the_last_is_over():
    a, b, c = _Mod("a", True), _Mod("b", True), _Mod("c", True)
    state = {}
    # nothing has started: the first starts on the next Monday
    state = Q.next_state(dt.date(2026, 12, 24), state, [a, b, c])
    assert state["a"]["start"] == "2026-12-28"
    # while a runs (its last day 28 Dec + 10 + 3 grace = 10 Jan), nothing starts
    assert Q.next_state(dt.date(2027, 1, 7), state, [a, b, c]) == state
    assert Q.next_state(dt.date(2027, 1, 10), state, [a, b, c]) == state
    # the first Monday after, b starts
    state = Q.next_state(dt.date(2027, 1, 11), state, [a, b, c])
    assert state["b"]["start"] == "2027-01-11" and "c" not in state
    # then c, after b is over
    state = Q.next_state(dt.date(2027, 1, 25), state, [a, b, c])
    assert state["c"]["start"] == "2027-01-25"


def test_a_series_that_cannot_be_said_yet_does_not_hold_the_others_back():
    a, b = _Mod("a", False), _Mod("b", True)
    assert Q.next_state(dt.date(2026, 12, 28), {}, [a, b])["b"]["start"] \
        == "2026-12-28"
    assert Q.next_state(dt.date(2026, 12, 28), {}, [a]) == {}


def test_the_workflow_runs_the_queue_and_tests_both_series():
    flow = (ROOT / ".github" / "workflows" / "series.yml").read_text(
        encoding="utf-8")
    assert "analysis.directory.seriesqueue" in flow
    assert "tests/test_seriestopics.py" in flow


def test_when_all_series_are_over_the_queue_starts_again_on_the_next_edition():
    a, b = _Mod("a", True, rounds=2), _Mod("b", True, rounds=2)
    state = Q.next_state(dt.date(2027, 1, 4), {}, [a, b])
    assert state["a"]["start"] == "2027-01-04"
    state = Q.next_state(dt.date(2027, 1, 18), state, [a, b])
    assert state["b"]["start"] == "2027-01-18"
    # round 2 is next, after b is over, with its own key
    state = Q.next_state(dt.date(2027, 2, 1), state, [a, b])
    assert state["a-r2"]["start"] == "2027-02-01"
    state = Q.next_state(dt.date(2027, 2, 15), state, [a, b])
    assert state["b-r2"]["start"] == "2027-02-15"
    # nothing after the last edition: it waits, and starts nothing
    assert Q.next_state(dt.date(2027, 6, 1), state, [a, b]) == state


def test_a_round_without_its_edition_waits_and_never_repeats_an_old_one():
    a = _Mod("a", True, rounds=1)
    state = Q.next_state(dt.date(2027, 1, 4), {}, [a])
    assert Q.next_state(dt.date(2027, 9, 6), state, [a]) == state


def test_a_second_round_has_its_own_names_page_and_data(monkeypatch):
    first, second = _entry(), _entry()
    second["window_from"], second["window_to"] = (
        "2026-12-20T18:15:52+00:00", "2027-03-20T18:15:52+00:00")
    monkeypatch.setattr(T, "load", lambda *a, **k: {"editions": [first, second]})
    assert S.rounds() == 2 and K.rounds() == 2
    ids = {}
    for k in (0, 1):
        with S.R.use(k):
            assert S.edition()["window_to"][:10] == (
                "2026-12-20" if k == 0 else "2027-03-20")
            ids[k] = ([p.ID for p in S.posts_of()]
                      + [p.ID for p in K.posts_of()])
            ids[k, "url"] = (S.article_url(), K.article_url())
    assert not set(ids[0]) & set(ids[1])
    assert ids[0][0] == "series-nineties-1-question-high"
    assert ids[1][0] == "series-nineties-r2-1-question-high"
    assert ids[1][4] == "series-knew-r2-1-question-day"
    assert ids[0, "url"][0].endswith("series/nineties.html")
    assert ids[1, "url"][0].endswith("series/nineties-r2.html")
    assert ids[1, "url"][1].endswith("how-much-the-prices-knew-r2.html")
    assert S.R.index() == 0                       # the context is left behind


def test_the_document_says_how_the_series_go_on_for_good():
    d = _flat(DOC)
    assert "Rounds" in d and "r2" in d and "90 days" in d


def test_a_part_names_the_earlier_parts_on_each_platform(tmp_path):
    from analysis.directory import links as L, publish_study
    f = K.facts(_entry())
    third = K.Post(2, f)
    assert [a for a, _ in third.EARLIER] == ["Part 1", "Part 2"]
    held = {"runs": {}}
    for label, rid in third.EARLIER:
        for platform in L.PLATFORMS:
            L.put(held, rid, platform, {
                "id": "x", "url": "https://example.org/{}/{}".format(
                    platform, rid), "attempts": 0})
    said, markdown, blue = publish_study.with_earlier(
        third, held, third.texts())
    assert "Earlier in this series" in said["telegram"]
    assert "https://example.org/telegram/series-knew-1-question-day" \
        in said["telegram"]
    assert "Earlier in this series" in said["mastodon"]
    assert said["bluesky"].endswith("Part 1 · Part 2")
    assert [a for a, _ in blue] == ["Part 1", "Part 2"]
    assert len(said["bluesky"]) <= 300


def test_the_first_part_names_nothing_and_a_missing_part_is_left_out():
    from analysis.directory import publish_study
    f = K.facts(_entry())
    first = K.Post(0, f)
    assert first.EARLIER == []
    said, md, blue = publish_study.with_earlier(first, {"runs": {}},
                                                first.texts())
    assert said["telegram"] == first.texts()["telegram"] and blue == []
    fourth = K.Post(3, f)
    said, md, blue = publish_study.with_earlier(fourth, {"runs": {}},
                                                fourth.texts())
    assert said["bluesky"] == fourth.texts()["bluesky"] and blue == []


def test_a_long_text_never_grows_past_its_limit_for_the_earlier_parts():
    from analysis.directory import links as L, posts, publish_study
    f = K.facts(_entry())
    p = K.Post(3, f)
    held = {"runs": {}}
    for _, rid in p.EARLIER:
        L.put(held, rid, "bluesky", {"id": "x", "attempts": 0,
                                     "url": "https://bsky.app/profile/a/post/b"})
    long_ = dict(p.texts(), bluesky="x" * 290)
    said, md, blue = publish_study.with_earlier(p, held, long_)
    assert said["bluesky"] == "x" * 290 and blue == []


def test_a_changed_brand_redraws_the_pictures_not_yet_said(tmp_path, monkeypatch):
    from analysis.directory import charts as C, links as L
    monkeypatch.setattr(C, "CHARTS", tmp_path)
    monkeypatch.setattr(T, "load", lambda *a, **k: {"editions": [_entry()]})
    ids = [p.ID for p in S.posts_of()] + [p.ID for p in K.posts_of()]
    for one in ids:
        (tmp_path / one).mkdir()
        (tmp_path / one / "chart.png").write_bytes(b"old")
    held = {"runs": {}}
    L.put(held, ids[1], "telegram", {"id": "7", "attempts": 0,
                                     "url": "https://t.me/x/7"})
    gone = Q.refresh_charts(held)
    assert ids[1] not in gone and (tmp_path / ids[1] / "chart.png").exists()
    assert set(gone) == set(ids) - {ids[1]}
    assert not any((tmp_path / one / "chart.png").exists()
                   for one in gone)
    assert (tmp_path / "brand.txt").read_text().strip() == C.BRAND == "QOIROT"
    assert Q.refresh_charts(held) == []                 # once, not every week
