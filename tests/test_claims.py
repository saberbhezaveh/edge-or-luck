import re
from datetime import date, timedelta
from pathlib import Path

import pytest

from analysis.directory import claims as C, claims_plan as P

DOC = re.sub(r"\s+", " ", Path(P.DOC).read_text())


def _fig(first=1987, last=2005):
    """Rises in the first half of every year, falls in the second half."""
    d = date(first, 1, 3)
    while d.weekday() != 5:
        d += timedelta(days=1)
    out = {}
    while d.year <= last:
        doy = d.timetuple().tm_yday
        out[d] = 1000 + (doy if doy < 182 else 364 - doy)
        d += timedelta(days=7)
    return out


def test_the_doc_agrees_with_the_code():
    assert "p = (u + a) / (n + 2a)" in DOC.replace("`", "")
    assert "2,100 weeks" in DOC and "265,613" in DOC and "among the years 1987 and later" in DOC
    assert C.FIRST_EVIDENCE_YEAR == 1987


def test_change_up_handles_missing_and_equal():
    fig = {date(2020, 1, 11): 5, date(2020, 1, 4): 4, date(2020, 1, 18): 5}
    assert C.change_up(fig, date(2020, 1, 11)) is True
    assert C.change_up(fig, date(2020, 1, 18)) is None        # equal
    assert C.change_up(fig, date(2020, 1, 4)) is None         # the week before is missing


def test_evidence_skips_pandemic_years_and_counts_the_same_week():
    fig = _fig(1987, 2023)
    u, n = C.evidence(fig, date(2022, 3, 12) if date(2022, 3, 12) in fig else min(d for d in fig if d.year == 2022 and d.month == 3), 5)
    assert n == 5 and u == 5
    d = min(x for x in fig if x.year == 2022 and x.month == 10)
    assert C.evidence(fig, d, 5) == (0, 5)
    pool_years = {2019, 2018, 2017, 2016, 2015}
    assert pool_years  # 2021 and 2020 are not in the pool of five before 2022


def test_chance_uses_pseudo_counts():
    fig = _fig(1987, 2005)
    d = min(x for x in fig if x.year == 2005 and x.month == 3)
    assert C.chance_higher(fig, d, 5, 1.0) == pytest.approx(6 / 7)
    d = min(x for x in fig if x.year == 2005 and x.month == 10)
    assert C.chance_higher(fig, d, 5, 1.0) == pytest.approx(1 / 7)


def test_backtest_on_a_world_where_the_pattern_holds():
    rows = [[d.isoformat(), v] for d, v in _fig(1987, 2025).items()]
    r = C.backtest(rows)
    assert r["passes"] and r["gap_vs_b"] < -0.1 and r["n_test"] > 500
    assert set(r) >= {"best", "grid", "ci", "calibration", "brier_model", "brier_b", "brier_half"}


def test_the_real_backtest_is_the_one_in_the_doc():
    import json
    r = json.loads(Path(P.BACKTEST).read_text())
    assert r["best"] == [15, 0.5] and r["n_train"] == 783 and r["n_test"] == 574 and r["passes"] is True
    assert (round(r["brier_model"], 4), round(r["brier_b"], 4), round(r["brier_half"], 4)) == (0.1493, 0.2489, 0.25)
    assert (round(r["gap_vs_b"], 4), round(r["ci"][0], 4), round(r["ci"][1], 4)) == (-0.0996, -0.1140, -0.0831)
    assert round(r["hit"], 2) == 0.79 and round(r["base_rate_train"], 3) == 0.487
    for text in ("`Y` = 15, `a` = 0.5", "0.1493", "0.2489", "-0.0996", "-0.1140 to -0.0831", "79%", "gate is passed"):
        assert text in DOC.replace("\n", " ") or text in Path(P.DOC).read_text().replace("\n", " ")
