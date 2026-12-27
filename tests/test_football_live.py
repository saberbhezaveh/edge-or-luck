"""Live football forecasts: kept as they were, made ahead, scored after."""
import json
from datetime import date, datetime, timezone
from pathlib import Path

import pytest

from analysis.directory import football as F
from analysis.directory import football_live as L
from analysis.directory import football_plan as P

NOW = datetime(2026, 12, 27, 8, 0, tzinfo=timezone.utc)
TODAY = date(2026, 12, 27)


def _data(future_days=(1, 2, 5, 9)):
    teams = ["Alpha FC", "Beta FC", "Gamma FC", "Delta FC"]
    rows = []
    day = date(2026, 8, 1)
    n = 0
    while len(rows) < 60:
        for i, h in enumerate(teams):
            a = teams[(i + 1 + n % 3) % 4]
            if a != h:
                rows.append({"date": day.isoformat(), "home": h, "away": a, "league": "en.1",
                             "season": "2026-27", "ft": [(i + n) % 3, n % 2]})
        day = date.fromordinal(day.toordinal() + 3)
        n += 1
    for d in future_days:
        rows.append({"date": date.fromordinal(TODAY.toordinal() + d).isoformat(),
                     "home": "Alpha FC", "away": "Beta FC", "league": "en.1",
                     "season": "2026-27", "ft": None})
    return {"en.1": rows}


def test_only_matches_at_least_a_day_ahead_and_inside_the_window():
    new = L.forecast(_data(), [], TODAY, NOW)
    days = sorted((date.fromisoformat(f["date"]) - TODAY).days for f in new)
    assert days == [2, 5]                   # not tomorrow, not 9 days ahead


def test_a_forecast_is_never_changed_or_repeated():
    data = _data()
    first = L.forecast(data, [], TODAY, NOW)
    again = L.forecast(data, first, TODAY, NOW)
    assert again == []
    kept = json.loads(json.dumps(first))
    # more results arrive: the kept forecasts do not move
    data["en.1"][0]["ft"] = [5, 5]
    assert L.forecast(data, kept, TODAY, NOW) == []
    assert kept == first


def test_probabilities_add_to_one_and_the_time_is_recorded():
    f = L.forecast(_data(), [], TODAY, NOW)[0]
    assert abs(sum(f["probs"]) - 1) < 1e-3
    assert f["made_at"] == "2026-12-27T08:00:00Z"
    assert f["result"] is None


def test_scoring_adds_a_result_block_once():
    data = _data()
    kept = L.forecast(data, [], TODAY, NOW)
    played = [r for r in data["en.1"] if r["ft"] is None and L.fid(r) == kept[0]["id"]][0]
    played["ft"] = [2, 0]
    before = json.loads(json.dumps(kept[0]["probs"]))
    assert L.score(data, kept) == 1
    assert kept[0]["probs"] == before
    assert kept[0]["result"]["outcome"] == "home"
    assert L.score(data, kept) == 0


def test_verdict_waits_for_enough_matches():
    f = {"result": {"brier": 0.5, "brier_third": 0.67, "brier_base_b": 0.65}}
    assert L.scoreboard([f] * (P.FEWEST_LIVE - 1))["verdict"] == "too early"
    assert L.scoreboard([f] * P.FEWEST_LIVE)["verdict"] == "better than both baselines"
    g = {"result": {"brier": 0.7, "brier_third": 0.67, "brier_base_b": 0.65}}
    assert L.scoreboard([g] * P.FEWEST_LIVE)["verdict"] == "not better than both baselines"


def test_nothing_is_forecast_if_the_backtest_failed(monkeypatch, tmp_path):
    bad = tmp_path / "b.json"
    bad.write_text(json.dumps({"passes": False}))
    with pytest.raises(RuntimeError):
        L.frozen(str(bad))


def test_the_page_has_what_the_plan_promises():
    f = L.forecast(_data(), [], TODAY, NOW)[0]
    text = L.page(f, L.scoreboard([f]))
    for must in ("Where the numbers come from", "openfootball", "never edited",
                 "Past frequencies", "One third each", "Why this model may be used",
                 "do not claim to beat the market", "not betting advice",
                 "Too early to say", "pre-registration", P.LIVE_CREDIT):
        assert must in text, must
    assert "Source and analysis, in short" in text.split("Where the numbers come from")[0]
    assert "After the match" not in text
    f["result"] = {"ft": [1, 1], "outcome": "draw", "brier": 0.5, "brier_third": 0.67,
                   "brier_base_b": 0.65}
    assert "After the match" in L.page(f, L.scoreboard([f]))


def test_the_index_carries_the_credit():
    f = L.forecast(_data(), [], TODAY, NOW)[0]
    assert P.LIVE_CREDIT in L.index_page([f])


def test_no_empty_page_before_any_forecast(tmp_path, monkeypatch):
    monkeypatch.setattr(L, "STORE", str(tmp_path / "none.json"))
    assert L.write(tmp_path) == []


def test_the_plan_says_the_same_as_the_code():
    doc = " ".join(Path(P.DOC).read_text().split())
    assert "at least 24 hours" in doc and L.MIN_DAYS_AHEAD * 24 >= 24
    assert "never edited" in doc


def test_no_forecast_from_a_stale_league():
    data = _data()
    data["en.1"].append({"date": "2026-09-20", "home": "Alpha FC", "away": "Beta FC",
                         "league": "en.1", "season": "2026-27", "ft": None})
    assert L.forecast(data, [], TODAY, NOW) == []


def test_the_daily_run_end_to_end(tmp_path, monkeypatch):
    from analysis.directory import charts
    from analysis.directory import football_current as C

    class Day(date):
        @classmethod
        def today(cls):
            return TODAY

    data = _data()
    monkeypatch.setattr(L, "date", Day)
    monkeypatch.setattr(L.F, "refresh", lambda today=None: data)
    monkeypatch.setattr(C, "merged", lambda d, t: (d, {}))
    monkeypatch.setattr(L, "STORE", str(tmp_path / "forecasts.json"))
    monkeypatch.setattr(L, "STAMP", str(tmp_path / "version.txt"))
    monkeypatch.setattr("analysis.directory.season_plan.STORE", str(tmp_path / "season.json"))
    monkeypatch.setattr(charts, "CHARTS", tmp_path / "charts")
    assert L.main() == 0
    kept = L.load()
    assert len(kept) == 2
    assert all(L.chart_path(f).exists() for f in kept)
    first = json.loads(json.dumps(kept))
    assert L.main() == 0                    # a second run changes nothing already kept
    assert L.load() == first
    out = tmp_path / "site"
    out.mkdir()
    written = L.write(out)
    assert (out / L.INDEX) in written and len(written) == 3 + len(L.LEAGUE_NAMES)


def test_pictures_not_yet_said_are_redrawn_when_the_way_of_drawing_changes(tmp_path, monkeypatch):
    from analysis.directory import charts, links
    monkeypatch.setattr(charts, "CHARTS", tmp_path / "charts")
    stamp = tmp_path / "version.txt"
    a, b = L.forecast(_data(), [], TODAY, NOW)
    for f in (a, b):
        L.draw(f, L.chart_path(f))
    held = links.empty()
    links.put(held, "fpost-" + a["id"], "telegram", {"id": "1", "url": "https://t.me/x/1", "media": [],
              "text": "x", "posted_at": "2026-12-26T14:00:00+00:00", "attempts": 0,
              "linked": False, "detail": "posted"})
    assert L.refresh_charts([a, b], held, str(stamp), "1") == 1      # b only: a went out with a post
    assert L.chart_path(a).exists() and not L.chart_path(b).exists()
    assert L.refresh_charts([a, b], held, str(stamp), "1") == 0      # same version: nothing
    assert L.refresh_charts([a, b], held, str(stamp), "2") == 0      # a is kept for good


def test_a_long_name_does_not_run_under_the_pill(tmp_path):
    from analysis.directory import charts
    f = L.forecast(_data(), [], TODAY, NOW)[0]
    f.update(home="Rayo Vallecano de Madrid", away="Club Atletico de Madrid de Futbol")
    plt = charts._plt()
    fig = charts._frame(plt, "{} vs {}".format(f["home"], f["away"]), "s", "a", "b")
    L._fit_title(fig)
    assert fig.texts[0].get_window_extent(fig.canvas.get_renderer()).width <= 830
