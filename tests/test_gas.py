import re
from datetime import date, timedelta
from pathlib import Path

from analysis.directory import gas as G, gas_plan as P

DOC = re.sub(r"\s+", " ", Path(P.DOC).read_text())


def _fig(first=2010, last=2026, persist=True):
    """Weekly stocks whose weekly change is the seasonal pattern plus a deviation that persists (or not)."""
    d = date(first, 1, 1)
    while d.weekday() != 4:
        d += timedelta(days=1)
    out, level, dev = {}, 1000.0, 0.0
    i = 0
    while d.year <= last:
        doy = d.timetuple().tm_yday
        seasonal = 50 if 90 < doy < 300 else -60
        dev = (0.9 * dev + (7 if (i // 8) % 2 == 0 else -7)) if persist else (7 if (i * 7919) % 5 < 2 else -7)
        level += seasonal + dev * 0.3
        out[d] = round(level)
        d += timedelta(days=7)
        i += 1
    return out


def test_the_doc_agrees_with_the_constants():
    assert "`M` in (1, 2, 4)" in DOC and P.MEANS == (1, 2, 4)
    assert "`a` in (0.5, 1, 2)" in DOC and P.PSEUDO == (0.5, 1.0, 2.0)
    assert "Burn-in 2015" in DOC and P.BURN_IN == range(2015, 2016)
    assert "training 2016 to 2020" in DOC and P.TRAIN == range(2016, 2021)
    assert "test 2021 to 2025" in DOC and P.TEST == range(2021, 2026)
    assert "2000 resamples" in DOC and P.BOOTSTRAP == 2000 and "20261230" in DOC and P.SEED == 20261230
    assert "at least 30 scored" in DOC and P.FEWEST_LIVE == 30
    assert "5 calendar years" in DOC and P.USUAL_YEARS == 5 and "T - 14 days" in DOC and P.LAG_DAYS == 14
    assert "886 weeks" in DOC and "3,655" in DOC and "-101" in DOC and "never covers" in DOC.lower()
    assert "not a price" in DOC and "Energy Information Administration" in P.CREDIT


def test_usual_needs_five_years_and_deviation_is_change_minus_usual():
    fig = _fig(2010, 2020)
    assert G.usual(fig, date(2014, 6, 6)) is None
    w = min(x for x in fig if x.year == 2016 and x.month == 6)
    assert G.usual(fig, w) is not None
    assert G.deviation(fig, w) == G.change(fig, w) - G.usual(fig, w)
    assert G.outcome(fig, w) in (0, 1)


def test_predictor_needs_all_its_weeks():
    fig = _fig(2010, 2020)
    w = min(x for x in fig if x.year == 2018 and x.month == 3)
    assert G.predictor(fig, w, 4) is not None
    assert G.predictor(fig, date(2015, 1, 9), 4) is None            # the usual change does not exist yet


def test_the_chance_uses_only_cases_published_before():
    fig = _fig(2010, 2024)
    allc = G.cases(fig, 2)
    t = [c for c in allc if c[0].year == 2019][5][0]
    known = [c for c in allc if c[0] <= t - timedelta(days=14)]
    x = [c for c in allc if c[0] == t][0][1]
    got = [row for row in G.walk(fig, 2, 1.0, {2019}) if row[0] == t][0][1]
    assert got == G.chance_above(known, x, 1.0)


def test_backtest_runs_and_reports_everything():
    rows = [[d.isoformat(), v] for d, v in _fig(2010, 2026).items()]
    r = G.backtest(rows)
    assert set(r) >= {"best", "grid", "ci", "calibration", "brier_model", "brier_b", "brier_half", "passes"}
    assert r["n_train"] > 200 and r["n_test"] > 200 and r["passes"] is True and r["gap_vs_b"] < -0.02


def test_the_real_backtest_is_the_one_in_the_doc():
    import json
    r = json.loads(Path(P.BACKTEST).read_text())
    assert r["best"] == [4, 2.0] and r["n_train"] == 261 and r["n_test"] == 259 and r["passes"] is False
    assert (round(r["brier_model"], 4), round(r["brier_b"], 4), round(r["brier_half"], 4)) == (0.2535, 0.2498, 0.25)
    assert (round(r["gap_vs_b"], 4), round(r["ci"][0], 4), round(r["ci"][1], 4)) == (0.0037, -0.0067, 0.0137)
    assert round(r["hit"], 2) == 0.53 and round(r["base_rate_train"], 3) == 0.490
    for text in ("`M` = 4, `a` = 2", "0.2535", "0.2498", "+0.0037", "-0.0067 to +0.0137", "53%", "did not pass"):
        assert text in DOC
