import json
from pathlib import Path

from analysis.directory import econ as E, econ_plan as P

DOC = Path(P.DOC).read_text()


def test_figures_skip_missing_months():
    rows = [["2025-08", 100.0], ["2025-09", 101.0], ["2025-11", 103.0], ["2025-12", 103.5]]
    assert E.figures("cpi", rows) == {"2025-09": 1.0, "2025-12": 0.5}
    assert E.figures("unemployment", [["2025-01", 4.0], ["2025-02", 4.2]]) == {"2025-02": 0.2}


def test_outcome_and_chances():
    assert E.outcome("cpi", 0.3, 0.4) == 2 and E.outcome("cpi", 0.3, 0.3) == 1 and E.outcome("cpi", 0.3, 0.2) == 0
    assert E.outcome("unemployment", 0.0, 0.1) == 2 and E.outcome("unemployment", 0.0, 0.0) == 1
    assert E.outcome("unemployment", 0.0, -0.1) == 0
    p = E.chances("cpi", [0.2, 0.3, 0.1, 0.4, 0.2, 0.3, 0.2], 6, 0.25)
    assert abs(sum(p) - 1) < 1e-12 and all(0 <= x <= 1 for x in p)
    assert E.chances("cpi", [0.2, 0.3], 6, 0.25) is None


def test_a_rising_series_makes_higher_more_likely_than_lower_after_a_low_value():
    hist = [0.5, 0.5, 0.4, 0.5, 0.5, 0.5, 0.1]
    lower, same, higher = E.chances("cpi", hist, 6, 0.0)
    assert higher > lower


def test_brier():
    assert E.brier((0.0, 0.0, 1.0), 2) == 0 and abs(E.brier((1 / 3,) * 3, 0) - 2 / 3) < 1e-12


def test_the_stored_backtest_followed_the_gate_and_the_doc_says_it_failed():
    res = json.loads(Path(P.BACKTEST).read_text())
    for name in ("cpi", "unemployment"):
        r = res[name]
        assert r["passes"] == (r["ci"][1] < 0) and r["n_test"] > 100
    assert not res["cpi"]["passes"] and not res["unemployment"]["passes"]
    assert "neither series is forecast live" in DOC.lower() and "did not pass" in DOC
