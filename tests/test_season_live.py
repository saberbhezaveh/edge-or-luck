import json
from datetime import date, timedelta
from pathlib import Path

from analysis.directory import season_live as SL, season_plan as P


def _league(n=6, played_share=0.5):
    teams = ["T{}".format(i) for i in range(n)]
    rows, k = [], 0
    for i, h in enumerate(teams):
        for j, a in enumerate(teams):
            if i != j:
                k += 1
                rows.append({"date": "2026-{:02d}-{:02d}".format(9 + k // 28 % 4, 1 + k % 28), "home": h,
                             "away": a, "ft": None, "season": "2026-27", "league": "en.1"})
    rows.sort(key=lambda r: r["date"])
    for r in rows[:int(len(rows) * played_share)]:
        r["ft"] = [2, 1] if r["home"] < r["away"] else [0, 1]
    return rows


def test_the_weekly_slot_follows_the_plan():
    assert SL.slot(date(2027, 1, 2)) == ("en.1", "first")
    assert SL.slot(date(2027, 1, 9)) == ("en.1", "top4")
    assert SL.slot(date(2027, 1, 23)) == ("de.1", "first")
    assert SL.slot(date(2027, 1, 2) + timedelta(days=7 * 15)) == ("en.1", "first")
    assert SL.slot(date(2027, 1, 3)) is None and SL.slot(date(2026, 12, 26)) is None


def test_forecast_keeps_and_resolves(monkeypatch):
    rows = _league()
    monkeypatch.setattr(SL.F, "stale", lambda r, t: False)
    new = SL.forecast({"en.1": rows}, [], date(2027, 1, 2))
    assert len(new) == 1
    f = new[0]
    assert abs(sum(f["probs"].values()) - 1) < 0.01 and f["result"] is None
    assert SL.forecast({"en.1": rows}, new, date(2027, 1, 2)) == []     # not twice
    for r in rows:
        r["ft"] = r["ft"] or [1, 0]
    assert SL.score({"en.1": rows}, new) == 1
    assert new[0]["result"]["brier"] >= 0 and sum(new[0]["result"]["outcome"].values()) == 1
    assert SL.score({"en.1": rows}, new) == 0


def test_a_season_nearly_over_is_not_forecast(monkeypatch):
    rows = _league(played_share=0.97)
    monkeypatch.setattr(SL.F, "stale", lambda r, t: False)
    assert SL.forecast({"en.1": rows}, [], date(2027, 1, 2)) == []


def test_pages_are_written(monkeypatch, tmp_path):
    rows = _league()
    monkeypatch.setattr(SL.F, "stale", lambda r, t: False)
    f = SL.forecast({"en.1": rows}, [], date(2027, 1, 2))
    monkeypatch.setattr(P, "STORE", str(tmp_path / "s.json"))
    assert SL.write(tmp_path) == []
    SL.save(f)
    out = SL.write(tmp_path)
    assert len(out) == 2 and "Too early" in out[1].read_text()
