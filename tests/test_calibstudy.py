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


def test_the_chart_is_a_png_of_the_standard_size_and_is_not_redrawn(tmp_path):
    from analysis.directory import charts
    state = _state(1)
    first = state["weeks"][0]["id"]
    one = calibstudy.make_chart(state, 0, first, tmp_path)
    charts.check_image(one)
    stamp = one.stat().st_mtime_ns
    assert calibstudy.make_chart(state, 0, first, tmp_path) == one
    assert one.stat().st_mtime_ns == stamp            # never redrawn
    assert one.parent.name.startswith("study-polymarket-calibration-")


def test_an_edition_hands_its_chart_to_the_posts(tmp_path, monkeypatch):
    from analysis.directory import charts
    monkeypatch.setattr(charts, "CHARTS", tmp_path)
    state = _state(1)
    ed = calibstudy.Edition(state, 0, state["weeks"][0]["id"])
    [(name, data, alt)] = ed.images()
    assert name == "reliability" and data.startswith(b"\x89PNG")
    assert "Two charts" in alt and "1 day before close" in alt
    assert ed.cover_url().endswith("/{}/reliability.png".format(ed.ID))


def test_a_study_with_charts_sends_them_to_every_platform(monkeypatch):
    from analysis.directory import post, publish
    seen = {}

    class Study:
        ID = "study-x"
        MARKER = "Polymarket"

        def texts(self, result):
            return {"telegram": "Polymarket t", "mastodon": "Polymarket m",
                    "bluesky": "Polymarket b", "devto": ("Polymarket", "Polymarket body")}

        def article_url(self):
            return "https://x.example/a.html"

        def images(self, result):
            return [("c", b"\x89PNG", "alt")]

        def cover_url(self):
            return "https://x.example/c.png"

    monkeypatch.setattr(post, "telegram", lambda t, im, *a, **k: seen.update(
        telegram=im) or {"ok": True, "id": "1", "detail": "ok"})
    monkeypatch.setattr(post, "mastodon", lambda t, im, *a, **k: seen.update(
        mastodon=im) or {"ok": True, "id": "2", "detail": "ok"})
    monkeypatch.setattr(post, "devto", lambda t, b, e, s, cover: seen.update(
        cover=cover) or {"ok": True, "id": "3", "detail": "ok"})
    monkeypatch.setattr(publish, "_bluesky", lambda s, t, a, im, *r: seen.update(
        bluesky=im) or {"ok": True, "id": "4", "detail": "ok"})
    monkeypatch.setattr(publish, "_settled", lambda *a: False)
    monkeypatch.setattr(post, "bluesky_session", lambda *a, **k: {})
    import tempfile, pathlib
    store = pathlib.Path(tempfile.mkdtemp()) / "posts.json"
    publish_study.say({}, live=True, study=Study(), environ={},
                      store=store, out=lambda *a: None,
                      up=lambda url: True)
    assert seen["telegram"] and seen["mastodon"] and seen["bluesky"]
    assert seen["cover"] == "https://x.example/c.png"


def test_the_documents_say_the_charts_and_the_disclosure():
    flat = re.sub(r"\s+", " ", DOC)
    assert "Fifth amendment" in flat and "studycharts.py" in flat


def test_the_bulk_study_shows_two_charts_and_discloses_the_variation(tmp_path):
    import json as _json
    from analysis.directory import bulkstudy, charts
    path = Path(__file__).resolve().parents[1] / "data" / "directory" / "bulk" \
        / "backfill-2026-11.json"
    if not path.exists():
        pytest.skip("the first backfill is not in this checkout")
    result = _json.loads(path.read_text(encoding="utf-8"))
    made = bulkstudy.make_charts(result, tmp_path)
    for one in made.values():
        charts.check_image(one)
    said = bulkstudy.texts(result)
    assert bulkstudy.VARIATION in said["telegram"]
    assert bulkstudy.VARIATION in said["devto"][1]
    assert bulkstudy.VARIATION in bulkstudy.page(result)
    flat = re.sub(r"\s+", " ", (Path(__file__).resolve().parents[1]
                                / bulkstudy.PLAN_DOC).read_text(encoding="utf-8"))
    assert "3,160, 3,125 and 3,137" in flat


def test_the_site_build_draws_nothing_and_shows_no_picture_that_is_not_there(
        tmp_path, monkeypatch):
    from analysis.directory import charts, studycharts
    monkeypatch.setattr(charts, "CHARTS", tmp_path / "none")

    def no_drawing(*a, **k):
        raise AssertionError("the site build must not draw")
    monkeypatch.setattr(studycharts, "draw_reliability", no_drawing)
    state = _state(1)
    monkeypatch.setattr(calibstudy, "released",
                        lambda *a, **k: state["weeks"][0]["id"])
    assert "reliability.png" not in calibstudy.page(state)
