import datetime as dt

from analysis.directory import football_weekly as W, posts, charts, links


def _f(i, day, probs, outcome, ft):
    brier = sum((p - (1 if k == ["home", "draw", "away"].index(outcome) else 0)) ** 2
                for k, p in enumerate(probs))
    return {"id": "football-en1-{}-a{}-b{}".format(day, i, i), "league": "en.1", "date": day,
            "home": "Alpha {} FC".format(i), "away": "Beta {} FC".format(i), "probs": probs,
            "result": {"ft": ft, "outcome": outcome, "brier": brier, "brier_third": 0.6667,
                       "brier_base_b": 0.65}}


def _kept(n=8):
    return [_f(i, "2027-01-0{}".format(1 + i % 3), [0.6, 0.25, 0.15], "home" if i % 2 else "away",
               [2, 0] if i % 2 else [0, 1]) for i in range(n)]


def test_the_window_and_the_monday():
    kept = _kept()
    mon = dt.date(2027, 1, 4)
    assert mon.weekday() == 0
    assert len(W.this_week(kept, mon)) == 8 and W.this_week(kept, dt.date(2027, 1, 11)) == []
    assert W.due(kept, {"runs": {}}, dt.date(2027, 1, 5)) is None


def test_the_article_says_what_was_approved():
    kept = _kept()
    mon = dt.date(2027, 1, 4)
    title, md = W.article(W.this_week(kept, mon), kept, mon)
    assert title.startswith("QOIROT football forecasts, week of 2026-12-28: mean Brier") and "8 scored" in title
    for part in ("## What was measured", "## This week", "## Calibration so far",
                 "## Best and worst forecasts", "## Season forecasts open", "## Skill or luck?",
                 "## How to read it", "## Check it yourself", "not evidence about betting markets",
                 "Football-Data.org", "Too early to say."):
        assert part in md
    assert "6,873" in md and "needs at least 30 scored matches" in md


def test_calibration_and_wilson():
    lo, hi = W.wilson(50, 100)
    assert 0.40 < lo < 0.41 and 0.59 < hi < 0.60
    kept = _kept()
    rows = W.calibration(kept)
    assert sum(r[2] for r in rows) == 3 * len(kept)
    assert all(r[6] in ("empty", "too few") for r in rows)       # nothing reaches 30 here


def test_gap_interval_after_thirty():
    kept = _kept(40)
    gap, lo, hi = W.gap_interval(kept)
    assert lo <= gap <= hi
    mon = dt.date(2027, 1, 4)
    _, md = W.article(W.this_week(kept, mon), kept, mon)
    assert "bootstrap range" in md


def test_chart_drawn_once_and_due(tmp_path, monkeypatch):
    monkeypatch.setattr(charts, "CHARTS", tmp_path)
    kept = _kept()
    mon = dt.date(2027, 1, 4)
    assert W.due(kept, {"runs": {}}, mon) is None
    assert W.prepare(kept, mon) and not W.prepare(kept, mon)
    one = W.due(kept, {"runs": {}}, mon)
    assert one and one.ID == "fweek-2027-01-04" and one.SKIP == W.SKIP
    said = {"runs": {one.ID: {"devto": {"id": "5", "url": "u"}}}}
    assert W.due(kept, said, mon) is None
    title, md = one.texts()["devto"]
    assert one.MARKER in md
    assert W.prepare(kept, dt.date(2027, 1, 5)) is False
