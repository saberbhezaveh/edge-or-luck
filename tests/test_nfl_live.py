import json
from datetime import date
from pathlib import Path

from analysis.directory import nfl as N, nfl_live as L, nfl_plan as P


def _g(i, home, away, ft, day, season=2026, ml=None):
    return {"id": str(i), "season": season, "date": day, "week": 1, "type": "REG", "home": home,
            "away": away, "ft": ft, "neutral": False, "ml": ml}


def _rows():
    past = [_g(i, "KC", "BUF", [27, 20], "2026-09-{:02d}".format(1 + i)) for i in range(5)]
    return past + [_g(10, "KC", "DEN", None, "2026-12-30", ml=[-300, 250]),
                   _g(11, "BUF", "MIA", None, "2027-02-20"),            # too far ahead
                   _g(12, "DEN", "MIA", None, "2026-12-28")]            # under 24 hours


def test_forecast_window_market_and_no_repeat():
    rows, today = _rows(), date(2026, 12, 27)
    new = L.forecast(rows, [], today)
    assert [f["id"] for f in new] == ["nfl-2026-12-30-den-kc"] and new[0]["market"] is not None
    assert 0.5 < new[0]["p_home"] < 1 and new[0]["result"] is None
    assert L.forecast(rows, new, today) == []


def test_stale_source_gives_no_forecast():
    rows = _rows() + [_g(20, "SEA", "SF", None, "2026-12-20")]
    assert L.stale(rows, date(2026, 12, 27))
    assert L.forecast(rows, [], date(2026, 12, 27)) == []


def test_score_and_scoreboard():
    rows, today = _rows(), date(2026, 12, 27)
    kept = L.forecast(rows, [], today)
    rows[5]["ft"] = [21, 24]
    assert L.score(rows, kept) == 1 and L.score(rows, kept) == 0
    r = kept[0]["result"]
    assert r["outcome"] == "away" and r["brier"] > 0.25 and r["brier_market"] is not None
    b = L.scoreboard(kept)
    assert b["scored"] == 1 and b["verdict"] == "too early" and b["market_n"] == 1


def test_pages_and_names(tmp_path, monkeypatch):
    rows, today = _rows(), date(2026, 12, 27)
    kept = L.forecast(rows, [], today)
    monkeypatch.setattr(P, "STORE", str(tmp_path / "f.json"))
    assert L.write(tmp_path) == []
    L.save(kept)
    out = L.write(tmp_path)
    assert len(out) == 2
    text = out[1].read_text()
    assert "Kansas City Chiefs" in text and "betting line is better than our model" in text
    assert P.CREDIT in text and "not betting advice" in text
    assert L.nick("SF") == "49ers" and L.nick("LAC") == "Chargers"
    assert set(L.TEAMS) >= {"LV", "LA", "LAC", "WAS"} and len(L.TEAMS) == 32
