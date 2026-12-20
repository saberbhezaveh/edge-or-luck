"""The calibration, said: the words come from the counts and nothing else, and
nothing is shown or said before the owner releases the first edition."""
import datetime as dt
import json
import re
from pathlib import Path

import pytest

from analysis.directory import (calib, calibstudy, entries, links, posts,
                                publish_study)
from tests.test_calibration_weekly import Venue, _market, UTC

DOC = (Path(__file__).resolve().parents[1] / calibstudy.PLAN_DOC).read_text(
    encoding="utf-8")


def _state(weeks=2):
    """Real weeks, counted by the real code from a fake venue."""
    state = {}
    opened = dt.datetime(2026, 12, 22, 14, tzinfo=UTC)
    for w in range(weeks):
        now = opened + dt.timedelta(days=7 * w)
        markets = [_market(1000 * w + i,
                           closed=now - dt.timedelta(days=2, minutes=i),
                           yes=(i % 3 == 0)) for i in range(120)]
        entry = calib.run(Venue(markets, lambda t, a: (a - 60, 0.1 + (int(
            re.sub(r"\D", "", t)) % 80) / 100)), now, state)
        state = calib.record(state, entry)
    return state


def _free(tmp_path, state, first_index=0):
    path = tmp_path / "released.json"
    path.write_text(json.dumps({"first": state["weeks"][first_index]["id"]}))
    return path


def test_nothing_is_shown_before_the_owner_releases_the_first_edition(tmp_path):
    state = _state(1)
    assert calibstudy.released(tmp_path / "none.json") is None
    saved = tmp_path / "s.json"
    calib.save(state, saved)
    assert calibstudy.load(saved, tmp_path / "none.json") is None
    path = _free(tmp_path, state)
    assert calibstudy.load(saved, path) is not None


def test_a_week_before_the_released_one_is_not_shown(tmp_path):
    state = _state(2)
    first = state["weeks"][1]["id"]
    got = calibstudy.shown(state, first)
    assert [w["id"] for w in got] == [first]


def test_the_texts_fit_their_platforms_and_say_where_the_data_comes_from(tmp_path):
    state = _state(2)
    first = state["weeks"][0]["id"]
    for upto in (0, 1):
        said = calibstudy.Edition(state, upto, first).texts()
        title, markdown = said["devto"]
        link = calibstudy.article_url()
        assert publish_study.sane(said["bluesky"], posts.BLUESKY_LIMIT, len,
                                  calibstudy.MARKER) == []
        assert publish_study.sane(said["mastodon"], posts.MASTODON_LIMIT,
                                  posts.mastodon_length, calibstudy.MARKER) == []
        assert publish_study.sane(said["telegram"], posts.TELEGRAM_LIMIT, len,
                                  calibstudy.MARKER) == []
        assert publish_study.sane(markdown, posts.DEVTO_LIMIT, len,
                                  calibstudy.MARKER) == []
        assert link in said["mastodon"] and link in said["telegram"]
        assert "Full Article (Method, every bin and data)" in said["telegram"]
        assert posts.REPO in said["telegram"] and posts.REPO in said["mastodon"]
        assert "profit" in said["telegram"]       # says what it does not say


def test_the_first_edition_and_a_later_one_are_worded_differently():
    state = _state(2)
    first = state["weeks"][0]["id"]
    one = calibstudy.Edition(state, 0, first).texts()["telegram"]
    two = calibstudy.Edition(state, 1, first).texts()["telegram"]
    assert "more markets this week" in two and "more markets this week" not in one
    assert calibstudy.Edition(state, 0, first).ID != \
        calibstudy.Edition(state, 1, first).ID


def test_a_week_with_too_few_markets_is_not_said():
    state = _state(2)
    state["weeks"][1]["status"] = entries.TOO_FEW
    got = calibstudy.editions(state, state["weeks"][0]["id"])
    assert len(got) == 1


def test_counts_that_do_not_add_up_stop_the_words():
    state = _state(1)
    state["weeks"][0]["listed"] += 1
    with pytest.raises(calibstudy.Inconsistent):
        calibstudy.facts(state, None, state["weeks"][0]["id"])
    state = _state(1)
    state["weeks"][0]["horizons"]["1"]["bins"][0]["n"] += 1
    with pytest.raises(calibstudy.Inconsistent):
        calibstudy.facts(state, None, state["weeks"][0]["id"])


def test_the_page_holds_the_tables_and_no_address():
    state = _state(2)
    text = calibstudy.page(state, {}, state["weeks"][0]["id"])
    assert "1 day before close" in text and "7 days before close" in text
    assert "Wilson" in text and "0.25" in text
    assert not entries.ADDRESS.search(text)
    assert "tok" not in text                      # no market id is kept


def test_the_document_says_what_is_said_and_when():
    flat = re.sub(r"\s+", " ", DOC)
    assert "released.json" in flat
    assert "every Tuesday" in flat and "status `published`" in flat
    assert "Fourth amendment" in flat
