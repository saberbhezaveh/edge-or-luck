from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from analysis.directory import gasoline_live as L, gasoline_plan as P
from tests.test_gasoline import _fig

NOW = datetime(2027, 1, 4, 14, 0, tzinfo=timezone.utc)
TODAY = date(2026, 12, 28)


def _world():
    fig = _fig(1990, 2026)
    return fig, max(fig)


def test_the_target_is_the_first_friday_five_or_more_days_ahead():
    assert L.next_target(date(2026, 12, 28)) == date(2027, 1, 8)
    assert L.next_target(date(2026, 12, 31)) == date(2027, 1, 8)
    assert L.next_target(date(2027, 1, 1)) == date(2027, 1, 8)
    assert L.next_target(date(2027, 1, 4)) == date(2027, 1, 15)
    for k in range(60):
        t = date(2026, 12, 1) + timedelta(days=k)
        got = L.next_target(t)
        assert got.weekday() == 4 and 5 <= (got - t).days <= 11


def test_one_forecast_per_week_and_only_once():
    fig, last = _world()
    assert last == date(2026, 12, 25)
    kept = L.forecast(fig, [], TODAY, NOW)
    assert len(kept) == 1
    f = kept[0]
    assert f["week_end"] == "2027-01-08" and f["id"] == "gasoline-2027-01-08" and f["result"] is None
    u, n = f["evidence"]
    assert n == len(f["past"]) and u == sum(1 for _, up in f["past"] if up)
    assert f["params"] == {"years": 15, "pseudo": 2.0}
    assert f["p_higher"] == round((u + 2.0) / (n + 4.0), 5)
    assert L.forecast(fig, kept, TODAY, NOW) == []
    assert len(L.forecast(fig, kept, date(2027, 1, 8), NOW)) == 1


def test_a_stale_file_forecasts_nothing():
    fig, last = _world()
    assert L.forecast(fig, [], last + timedelta(days=P.STALE_AFTER_DAYS + 1), NOW) == []


def test_scoring_when_the_figure_appears_and_never_before():
    fig, last = _world()
    kept = L.forecast(fig, [], TODAY, NOW)
    assert L.score(fig, kept) == 0 and kept[0]["result"] is None
    fig2 = dict(fig)
    fig2[date(2027, 1, 1)] = 1000
    fig2[date(2027, 1, 8)] = 1050
    assert L.score(fig2, kept) == 1
    r = kept[0]["result"]
    assert r["outcome"] == "higher" and r["scored"] and r["figure"] == 1050 and r["prev_figure"] == 1000
    assert r["brier"] == round((kept[0]["p_higher"] - 1) ** 2, 5) and r["brier_half"] == 0.25
    assert L.score(fig2, kept) == 0
    kept3 = L.forecast(fig, [], TODAY, NOW)
    fig3 = dict(fig)
    fig3[date(2027, 1, 1)] = fig3[date(2027, 1, 8)] = 1000
    L.score(fig3, kept3)
    assert kept3[0]["result"]["outcome"] == "equal" and kept3[0]["result"]["scored"] is False


def test_scoreboard_needs_thirty_before_a_verdict():
    f = lambda b, bb: {"result": {"scored": True, "brier": b, "brier_half": 0.25, "brier_base_b": bb}}
    assert L.scoreboard([f(0.1, 0.25)] * 5)["verdict"] == "too early"
    board = L.scoreboard([f(0.1, 0.25), f(0.12, 0.25)] * 15)
    assert board["scored"] == 30 and board["verdict"] == "better than the baseline" and board["ci"][1] < 0


def test_pages_and_charts(tmp_path, monkeypatch):
    fig, last = _world()
    kept = L.forecast(fig, [], TODAY, NOW)
    fig2 = dict(fig)
    fig2[date(2027, 1, 1)] = 423000
    fig2[date(2027, 1, 8)] = 421500
    L.score(fig2, kept)
    store = tmp_path / "k.json"
    L.save(kept, str(store))
    monkeypatch.setattr(P, "STORE", str(store))
    monkeypatch.setattr("analysis.directory.charts.CHARTS", tmp_path / "charts")
    L.draw_missing(kept)
    assert L.chart_path(kept[0]).exists() and L.result_path(kept[0]).exists()
    out = L.write(tmp_path / "site")
    text = (tmp_path / "site" / P.INDEX).read_text()
    assert len(out) >= 2 and "US gasoline stocks forecasts: skill or luck?" in text and "not a price" in text
    page = out[1].read_text()
    assert 'src="../charts/gasoline-2027-01-08/chart.png"' in page and 'src="../charts/gasoline-2027-01-08-result/chart.png"' in page
    assert "423.0 to 421.5 million barrels: <strong>lower</strong>" in page
    assert "never edited" in page and "1 of 30 weeks scored" in page and "Data: U.S. Energy Information Administration" in page


def _fit(mod, f, monkeypatch, tmp_path):
    """The title must end before the pill even when the wider fallback font is used."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from analysis.directory import charts
    monkeypatch.setitem(plt.rcParams, "font.family", "DejaVu Sans")
    seen = {}

    def grab(fig, target):
        fig.canvas.draw()
        r = fig.canvas.get_renderer()
        seen["title"] = fig.texts[0].get_window_extent(r).x1
        seen["pill"] = fig.patches[0].get_window_extent(r).x0
        seen["texts"] = [t.get_window_extent(r).x1 for t in fig.texts]
        seen["width"] = fig.bbox.x1
        plt.close(fig)

    monkeypatch.setattr(charts, "_save", grab)
    monkeypatch.setattr(charts, "check_image", lambda p: None)
    mod.draw(f, tmp_path / "a.png", 0)
    assert seen["title"] < seen["pill"] - 20
    assert max(seen["texts"]) <= seen["width"]
    g = dict(f, result={"figure": 424100, "prev_figure": 423300, "outcome": "higher", "scored": True,
                        "brier": 0.327, "brier_half": 0.25, "brier_base_b": 0.2})
    mod.draw_result(g, tmp_path / "b.png", 1)
    assert seen["title"] < seen["pill"] - 20 and max(seen["texts"]) <= seen["width"]


def test_the_chart_text_fits_in_the_wider_fallback_font(monkeypatch, tmp_path):
    from analysis.directory import claims as C, claims_live as CL
    from tests.test_claims import _fig as cfig
    fig, _ = _world()
    _fit(L, L.forecast(fig, [], TODAY, NOW)[0], monkeypatch, tmp_path)
    cf = cfig(1987, 2026)
    _fit(CL, CL.forecast(cf, [], TODAY, NOW)[0], monkeypatch, tmp_path)


def test_the_charts_are_drawn_again_once_when_the_layout_changed(tmp_path, monkeypatch):
    monkeypatch.setattr("analysis.directory.charts.CHARTS", tmp_path / "charts")
    fig, _ = _world()
    kept = L.forecast(fig, [], TODAY, NOW)
    marker = str(tmp_path / "v.txt")
    assert L.refresh_charts(kept, marker) == 1 and L.chart_path(kept[0]).exists()
    assert L.refresh_charts(kept, marker) == 0
    Path(marker).write_text("1\n")
    assert L.refresh_charts(kept, marker) == 1
