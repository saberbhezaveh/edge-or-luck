import re
from datetime import date, timedelta
from pathlib import Path

from analysis.directory import gasoline as G, gasoline_plan as P

DOC = re.sub(r"\s+", " ", Path(P.DOC).read_text())


def _fig(first=1990, last=2025):
    d = date(first, 1, 5)
    out = {}
    while d.year <= last:
        doy = d.timetuple().tm_yday
        out[d] = 1000 + (doy if doy < 182 else 364 - doy)
        d += timedelta(days=7)
    return out


def test_the_doc_agrees_with_the_constants():
    assert "`Y` in (5, 10, 15)" in DOC and P.YEARS == (5, 10, 15)
    assert "`a` in (0.5, 1, 2)" in DOC and P.PSEUDO == (0.5, 1.0, 2.0)
    assert "Burn-in 1990 to 2004" in DOC and P.BURN_IN == range(1990, 2005)
    assert "training 2005 to 2014" in DOC and P.TRAIN == range(2005, 2015)
    assert "2015 to 2025" in DOC and P.TEST == range(2015, 2026)
    assert "2000 resamples" in DOC and P.BOOTSTRAP == 2000 and "seed 20261231" in DOC and P.SEED == 20261231
    assert "at least 30 scored" in DOC and P.FEWEST_LIVE == 30
    assert P.SOURCE in DOC and P.SERIES in DOC and "227.2 million" in DOC and P.CHECK_FIGURE == 227200
    assert "1,929 weeks" in DOC and "227,221" in DOC and "never covers" in DOC.lower() and "not a price" in DOC
    assert "p = (u + a) / (n + 2a)" in DOC.replace("`", "")
    assert G.P.FIRST_EVIDENCE_YEAR == 1990 and "among the years 1990 and later" in DOC


def test_the_same_week_is_counted():
    fig = _fig(1990, 2012)
    d = min(x for x in fig if x.year == 2012 and x.month == 3)
    assert G.evidence(fig, d, 5) == (5, 5)
    d = min(x for x in fig if x.year == 2012 and x.month == 10)
    assert G.evidence(fig, d, 10) == (0, 10)


def test_backtest_on_a_world_where_the_pattern_holds():
    r = G.backtest([[d.isoformat(), v] for d, v in _fig().items()])
    assert r["passes"] and r["gap_vs_b"] < -0.1 and r["n_test"] > 500
    assert set(r) >= {"best", "grid", "ci", "calibration", "brier_model", "brier_b", "brier_half"}


def test_the_real_backtest_is_the_one_in_the_doc():
    import json
    r = json.loads(Path(P.BACKTEST).read_text())
    assert r["best"] == [15, 2.0] and r["n_train"] == 521 and r["n_test"] == 574 and r["passes"] is True
    assert (round(r["brier_model"], 4), round(r["brier_b"], 4), round(r["brier_half"], 4)) == (0.2025, 0.2502, 0.25)
    assert (round(r["gap_vs_b"], 4), round(r["ci"][0], 4), round(r["ci"][1], 4)) == (-0.0477, -0.0608, -0.0349)
    assert round(r["hit"], 2) == 0.70 and round(r["base_rate_train"], 3) == 0.505
    for text in ("`Y` = 15, `a` = 2", "0.2025", "0.2502", "-0.0477", "-0.0608 to -0.0349", "70%", "gate is passed"):
        assert text in DOC
