import json
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from analysis.directory import claims as C, claims_live as L, claims_plan as P
from tests.test_claims import _fig

NOW = datetime(2027, 1, 4, 14, 0, tzinfo=timezone.utc)


def _world():
    fig = _fig(1987, 2026)
    return fig, max(fig)


def test_the_target_is_the_first_saturday_five_or_more_days_ahead():
    assert L.next_target(date(2026, 12, 26)) == date(2027, 1, 2)     # a Saturday: a week ahead
    assert L.next_target(date(2026, 12, 27)) == date(2027, 1, 2)
    assert L.next_target(date(2026, 12, 28)) == date(2027, 1, 2)
    assert L.next_target(date(2027, 1, 2)) == date(2027, 1, 9)
    for k in range(60):
        t = date(2026, 12, 1) + timedelta(days=k)
        got = L.next_target(t)
        assert got.weekday() == 5 and 5 <= (got - t).days <= 11


def test_one_forecast_per_week_and_only_once():
    fig, last = _world()
    today = date(2026, 12, 28)
    kept = L.forecast(fig, [], today, NOW)
    assert len(kept) == 1
    f = kept[0]
    assert f["week_end"] == "2027-01-02" and f["id"] == "claims-2027-01-02" and f["result"] is None
    u, n = f["evidence"]
    assert n == len(f["past"]) and u == sum(1 for _, up in f["past"] if up)
    assert f["p_higher"] == round((u + 0.5) / (n + 1.0), 5)
    assert L.forecast(fig, kept, today, NOW) == []
    assert len(L.forecast(fig, kept, date(2027, 1, 2), NOW)) == 1      # the next week, on the next Saturday


def test_a_stale_file_forecasts_nothing():
    fig, last = _world()
    assert L.forecast(fig, [], last + timedelta(days=P.STALE_AFTER_DAYS + 1), NOW) == []


def test_scoring_when_the_figure_appears_and_never_before():
    fig, last = _world()
    kept = L.forecast(fig, [], date(2026, 12, 28), NOW)
    assert L.score(fig, kept) == 0 and kept[0]["result"] is None
    assert last == date(2026, 12, 26)
    target = date(2027, 1, 2)
    fig2 = dict(fig)
    fig2[target] = fig[last] + 50
    assert L.score(fig2, kept) == 1
    r = kept[0]["result"]
    assert r["outcome"] == "higher" and r["scored"] and r["figure"] == fig[last] + 50
    assert r["brier"] == round((kept[0]["p_higher"] - 1) ** 2, 5) and r["brier_half"] == 0.25
    assert L.score(fig2, kept) == 0                     # a result is kept as scored
    fig3 = dict(fig)
    fig3[target] = fig[last]
    kept3 = L.forecast(fig, [], date(2026, 12, 28), NOW)
    L.score(fig3, kept3)
    assert kept3[0]["result"]["outcome"] == "equal" and kept3[0]["result"]["scored"] is False


def test_scoreboard_needs_thirty_before_a_verdict():
    f = lambda b, bb: {"result": {"scored": True, "brier": b, "brier_half": 0.25, "brier_base_b": bb}}
    assert L.scoreboard([f(0.1, 0.25)] * 5)["verdict"] == "too early"
    board = L.scoreboard([f(0.1, 0.25), f(0.12, 0.25)] * 15)
    assert board["scored"] == 30 and board["verdict"] == "better than the baseline" and board["ci"][1] < 0


def test_pages_and_charts(tmp_path, monkeypatch):
    fig, last = _world()
    kept = L.forecast(fig, [], date(2026, 12, 28), NOW)
    fig2 = dict(fig)
    fig2[date(2027, 1, 2)] = fig[last] - 10
    L.score(fig2, kept)
    store = tmp_path / "k.json"
    L.save(kept, str(store))
    monkeypatch.setattr(P, "STORE", str(store))
    monkeypatch.setattr("analysis.directory.charts.CHARTS", tmp_path / "charts")
    L.draw_missing(kept)
    assert L.chart_path(kept[0]).exists() and L.result_path(kept[0]).exists()
    out = L.write(tmp_path / "site")
    text = (tmp_path / "site" / P.INDEX).read_text()
    assert len(out) >= 2 and "Jobless claims forecasts: skill or luck?" in text and "not seasonally adjusted" in text
    page = out[1].read_text()
    assert 'src="../charts/claims-2027-01-02/chart.png"' in page and 'src="../charts/claims-2027-01-02-result/chart.png"' in page
    assert (tmp_path / "site" / "charts" / "claims-2027-01-02" / "chart.png").exists()
    assert "never edited" in page and "1 of 30 weeks scored" in page and "Data: U.S. Department of Labor" in page


def test_the_hub_links_the_claims_forecasts_when_there_are_some(monkeypatch):
    from analysis.directory import forecasts_hub as H
    from analysis.directory import oil_live
    monkeypatch.setattr(oil_live, "load", lambda path=None: [])
    monkeypatch.setattr(L, "load", lambda path=None: [{"x": 1}])
    assert 'href="claims.html"' in H.page([]) and "oil.html" not in H.page([])
    monkeypatch.setattr(oil_live, "load", lambda path=None: [{"x": 1}])
    assert 'href="oil.html"' in H.page([])
    monkeypatch.setattr(L, "load", lambda path=None: [])
    assert "claims.html" not in H.page([]) and 'href="oil.html"' in H.page([])
