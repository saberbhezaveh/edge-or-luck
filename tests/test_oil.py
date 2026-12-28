import re
from datetime import date, timedelta
from pathlib import Path

from analysis.directory import oil as O, oil_plan as P

DOC = re.sub(r"\s+", " ", Path(P.DOC).read_text())


def _fig(first=1983, last=2005):
    """Rises in the first half of every year, falls in the second half (weeks end on Fridays)."""
    d = date(first, 1, 3)
    while d.weekday() != 4:
        d += timedelta(days=1)
    out = {}
    while d.year <= last:
        doy = d.timetuple().tm_yday
        out[d] = 1000 + (doy if doy < 182 else 364 - doy)
        d += timedelta(days=7)
    return out


def test_the_doc_agrees_with_the_code():
    assert "p = (u + a) / (n + 2a)" in DOC.replace("`", "")
    assert "2,308 weeks" in DOC and "411,675" in DOC and "among the years 1983 and later" in DOC
    assert O.FIRST_EVIDENCE_YEAR == 1983 == P.FIRST_EVIDENCE_YEAR


def test_no_year_is_left_out_and_the_same_week_is_counted():
    fig = _fig(1983, 2012)
    d = min(x for x in fig if x.year == 2012 and x.month == 3)
    assert O.evidence(fig, d, 5) == (5, 5)
    d = min(x for x in fig if x.year == 2012 and x.month == 10)
    assert O.evidence(fig, d, 10) == (0, 10)
    assert O.chance_higher(fig, min(x for x in fig if x.year == 2005 and x.month == 3), 5, 1.0) == 6 / 7


def test_backtest_on_a_world_where_the_pattern_holds():
    rows = [[d.isoformat(), v] for d, v in _fig(1983, 2025).items()]
    r = O.backtest(rows)
    assert r["passes"] and r["gap_vs_b"] < -0.1 and r["n_test"] > 500
    assert set(r) >= {"best", "grid", "ci", "calibration", "brier_model", "brier_b", "brier_half"}


def test_the_real_backtest_is_the_one_in_the_doc():
    import json
    r = json.loads(Path(P.BACKTEST).read_text())
    assert r["best"] == [10, 2.0] and r["n_train"] == 781 and r["n_test"] == 574 and r["passes"] is True
    assert (round(r["brier_model"], 4), round(r["brier_b"], 4), round(r["brier_half"], 4)) == (0.2292, 0.2522, 0.25)
    assert (round(r["gap_vs_b"], 4), round(r["ci"][0], 4), round(r["ci"][1], 4)) == (-0.0229, -0.0369, -0.0088)
    assert round(r["hit"], 2) == 0.59 and round(r["base_rate_train"], 3) == 0.542
    for text in ("`Y` = 10, `a` = 2", "0.2292", "0.2522", "-0.0229", "-0.0369 to -0.0088", "59%", "gate is passed"):
        assert text in DOC or text in re.sub(r"\s+", " ", Path(P.DOC).read_text())
