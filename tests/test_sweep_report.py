"""Looking for a pattern in 7,898 trades is how a losing system gets built.

These tests are aimed at the guards rather than at the arithmetic, because the
arithmetic is easy and the guards are what stop the analysis from flattering
itself: the clustered test, the gross-not-net rule, the halves check, the
comparison count, and the duplicate detector.
"""
import numpy as np
import pandas as pd
import pytest

from analysis import sweep_report
from analysis.sweep_report import (NOISE_LEVEL, bands, cluster_test, counted, findings,
                                   halves, load, monotone, overlapping, stability)

START = pd.Timestamp("2025-01-06 14:30", tz="UTC")


def trades(rows):
    """rows of (symbol, gross_r, days_in) -> a frame shaped like a sweep result."""
    frame = pd.DataFrame(rows, columns=["symbol", "gross_r", "day"])
    frame["entry_timestamp"] = START + pd.to_timedelta(frame.pop("day"), unit="D")
    return frame


# ------------------------------------------------- the clustered test

def test_one_loud_symbol_cannot_speak_for_the_others():
    # 400 trades from one name all say +1; the other ten names say nothing.
    # Counting rows, that is overwhelming. Giving each name one vote, it is one
    # opinion out of eleven -- which is why a finding has to clear both bars.
    rows = [("LOUD", 1.0, i) for i in range(400)]
    rows += [(f"S{n}", 0.0, i) for n in range(10) for i in range(10)]
    result = cluster_test(trades(rows))
    assert result["naive_t"] > 10                       # what rows would tell you
    assert abs(result["symbol_t"]) < 2                  # what one vote each tells you
    assert result["clusters"] == 11 and result["clusters_positive"] == 1


def test_correlation_within_a_day_is_admitted_as_well_as_within_a_symbol():
    # Every symbol has the same answer on any given day: ten independent days
    # wearing the coats of a hundred trades. Clustering by symbol alone cannot
    # see that and reports a confidence the data does not support.
    import numpy as np

    rng = np.random.default_rng(0)
    daily = {day: float(rng.normal(0, 0.5)) for day in range(10)}
    frame = pd.DataFrame([{"symbol": f"S{n}", "date": day, "gross_r": daily[day]}
                          for n in range(10) for day in range(10)])
    result = cluster_test(frame)
    assert result["se_and_by"] > result["se_by"] * 2     # the day is what binds
    assert result["se"] >= result["se_by"]               # two-way cannot be the laxer one


def test_a_finding_must_clear_both_bars():
    # Strong in aggregate, carried by one name: not a finding.
    frame = trades([("LOUD", 1.0, i) for i in range(400)]
                   + [(f"S{n}", 0.0, i) for n in range(10) for i in range(10)])
    frame["setup"] = "breakout"
    table = pd.DataFrame([{"level": "breakout", "n": len(frame), "cluster_mean": 0.8,
                           "cluster_t": 4.5, "symbol_t": 1.1, "clusters": 11}]).set_index("level")
    assert findings(frame, [("setup", table)]) == []


def test_an_effect_every_symbol_agrees_on_survives_clustering():
    rows = [(f"S{n}", 0.4, i) for n in range(20) for i in range(10)]
    result = cluster_test(trades(rows))
    assert result["clusters_positive"] == 20
    assert result["cluster_mean"] == pytest.approx(0.4)
    assert result["symbol_mean"] == pytest.approx(0.4)


def test_a_single_symbol_has_no_clustered_verdict():
    result = cluster_test(trades([("ONE", 0.5, i) for i in range(20)]))
    assert result["clusters"] == 1 and np.isnan(result["cluster_t"])


def test_nothing_to_measure_is_not_a_measurement():
    assert cluster_test(pd.DataFrame({"gross_r": [], "symbol": []})) is None


# ------------------------------------------------- gross, never net

def test_the_frame_is_scored_on_gross_and_carries_net_only_beside_it(tmp_path):
    # Costs are charged per share while R is measured against the stop, so a
    # variable that tracks stop width would "predict" net R while predicting
    # nothing but the cost. The analysis column must be the gross one.
    frame = pd.DataFrame({
        "symbol": ["AAPL"], "outcome": ["STOP"], "signal_entry": [100.0], "stop_loss": [98.0],
        "gross_pnl_per_share": [1.0], "estimated_costs_per_share": [0.2],
        "net_pnl_per_share": [0.8], "r_multiple": [0.4],
        "entry_timestamp": [START], "setup": ["breakout"], "mtf_score": [50.0],
        "confidence": ["HIGH"], "direction": ["LONG"],
    })
    frame.to_parquet(tmp_path / "AAPL.parquet")
    loaded = load(tmp_path)
    assert loaded["gross_r"].iloc[0] == pytest.approx(0.5)       # 1.0 gained against 2.0 risked
    assert loaded["cost_r"].iloc[0] == pytest.approx(0.1)
    assert loaded["r_multiple"].iloc[0] == pytest.approx(0.4)    # net, kept but not tested
    assert loaded["risk_pct"].iloc[0] == pytest.approx(2.0)


def test_an_empty_folder_is_reported_rather_than_analysed(tmp_path):
    assert load(tmp_path) is None


# ------------------------------------------------- the halves check

def test_the_history_is_split_at_the_middle_of_its_range():
    early, late = halves(trades([("A", 0.0, day) for day in range(0, 11)]))
    assert len(early) == 6 and len(late) == 5          # days 0..5 and 6..10


def test_an_effect_that_changes_sign_between_the_halves_is_caught():
    rows = [(f"S{n}", +0.5, day) for n in range(8) for day in range(0, 5)]
    rows += [(f"S{n}", -0.5, day) for n in range(8) for day in range(6, 11)]
    frame = trades(rows)
    frame["setup"] = "breakout"
    result = stability(frame, "setup", "breakout")
    assert result["same_sign"] is False
    assert result["early"] > 0 > result["late"]


def test_an_effect_present_in_both_halves_keeps_its_sign():
    rows = [(f"S{n}", -0.3, day) for n in range(8) for day in range(0, 11)]
    frame = trades(rows)
    frame["setup"] = "pullback"
    assert stability(frame, "setup", "pullback")["same_sign"] is True


# ------------------------------------------------- counting the looking

def test_every_comparison_is_counted_against_the_noise_floor():
    table = pd.DataFrame({"n": [1, 2, 3]}, index=["a", "b", "c"])
    tally = counted([table, table, None])
    assert tally["comparisons"] == 6
    assert tally["expected_by_chance"] == pytest.approx(6 * NOISE_LEVEL)


def test_a_finding_below_the_bar_is_not_a_finding():
    rows = [(f"S{n}", 0.0, day) for n in range(12) for day in range(10)]
    frame = trades(rows)
    frame["setup"] = "breakout"
    table = pd.DataFrame([{"level": "breakout", "n": 120, "cluster_mean": 0.0,
                           "cluster_t": 1.4, "symbol_t": 3.0, "clusters": 12}]).set_index("level")
    assert findings(frame, [("setup", table)]) == []


def test_a_finding_above_the_bar_is_reported_with_its_halves():
    rows = [(f"S{n}", -0.3, day) for n in range(12) for day in range(11)]
    frame = trades(rows)
    frame["setup"] = "pullback"
    table = pd.DataFrame([{"level": "pullback", "n": len(frame), "cluster_mean": -0.3,
                           "cluster_t": -3.1, "symbol_t": -3.4, "clusters": 12}]).set_index("level")
    found = findings(frame, [("setup", table)])
    assert len(found) == 1 and found[0]["same_sign"] is True
    assert found[0]["early_n"] and found[0]["late_n"]


# ------------------------------------------------- one finding, not two

def test_two_bands_holding_the_same_trades_are_named_as_one_finding():
    frame = pd.DataFrame({"a": ["x"] * 10 + ["y"] * 10, "b": ["p"] * 10 + ["q"] * 10})
    pairs = overlapping(frame, "a", "b")
    assert {(pair["a"], pair["b"]) for pair in pairs} == {("a=x", "b=p"), ("a=y", "b=q")}
    assert all(pair["shared_pct"] == 100 for pair in pairs)


def test_bands_that_merely_touch_are_left_alone():
    frame = pd.DataFrame({"a": ["x"] * 10, "b": ["p"] * 5 + ["q"] * 5})
    assert overlapping(frame, "a", "b") == []


# ------------------------------------------------- shape

def test_an_effect_in_order_is_recognised_as_such():
    rising = pd.DataFrame({"cluster_mean": [-0.2, -0.1, 0.0, 0.1]})
    falling = pd.DataFrame({"cluster_mean": [0.2, 0.0, -0.3]})
    assert monotone(rising) is True and monotone(falling) is True
    assert monotone(pd.DataFrame({"cluster_mean": [0.0, 0.3, -0.1]})) is False
    assert monotone(pd.DataFrame({"cluster_mean": [0.0, 0.3]})) is None


def test_a_column_that_cannot_be_cut_says_so_instead_of_raising():
    frame = pd.DataFrame({"flat": [1.0] * 10, "words": list("abcdefghij")})
    assert bands(frame, "words") is None


# ------------------------------------------------- the market-state proxy

def test_the_market_label_comes_from_a_day_that_had_already_closed():
    # SPY crosses its average on day 51. A trade on day 51 must still be
    # labelled by day 50's close, or the analysis is reading its own future.
    import analysis.sweep_report as report

    days = pd.date_range("2025-01-02", periods=60, freq="B", tz="UTC")
    close = pd.Series([100.0] * 50 + [200.0] * 10, index=days)
    daily = pd.DataFrame({"open": close, "high": close, "low": close,
                          "close": close, "volume": 1.0}, index=days)

    class OneSymbolCache:
        def load(self, key):
            return daily, {}

    frame = pd.DataFrame({"date": days.tz_convert("America/New_York").date})
    labels = report.spy_trend(frame, cache=OneSymbolCache())
    jump = 50
    assert labels.iloc[jump] == "SPY_BELOW_50D"          # yesterday's close was still 100
    assert labels.iloc[jump + 1] == "SPY_ABOVE_50D"      # only now does it know


def test_no_measurable_spread_is_undefined_rather_than_certain():
    # Every row identical: the mean is what it is, but nothing says how sure.
    result = cluster_test(trades([(f"S{n}", 0.25, i) for n in range(6) for i in range(5)]))
    assert np.isnan(result["naive_t"]) and np.isnan(result["cluster_t"])


# --- the guard is a fact about the data, not a library's choice of exception ---

def test_a_non_numeric_column_never_reaches_qcut(monkeypatch):
    """The failure of 2026-10-08, pinned at its cause.

    `pd.qcut` on a string column raises TypeError under pandas 2 and pyarrow's
    ArrowNotImplementedError under pandas 3, so `except (ValueError, TypeError)`
    passed every offline run on pandas 2 and crashed the report on the Mac. The
    fix is to check the dtype, and this test fails if anyone goes back to
    catching -- whichever pandas they are on.
    """
    def explode(*arguments, **keywords):
        raise RuntimeError("qcut must not be asked about a column it cannot cut")

    monkeypatch.setattr(sweep_report.pd, "qcut", explode)
    assert sweep_report.bands(pd.DataFrame({"words": list("abcdefghij")}), "words") is None


def test_a_column_of_one_repeated_value_is_not_a_banding():
    """It does not raise. It returns a category with ZERO categories and every
    row NaN, which is a cut that compares nothing with nothing."""
    assert sweep_report.bands(pd.DataFrame({"flat": [1.0] * 10}), "flat") is None


def test_a_missing_column_is_not_a_banding():
    assert sweep_report.bands(pd.DataFrame({"x": [1.0] * 10}), "absent") is None


def test_a_timestamp_column_is_not_a_banding():
    frame = pd.DataFrame({"when": pd.date_range("2024-01-02", periods=10, freq="B")})
    assert sweep_report.bands(frame, "when") is None


def test_a_numeric_column_still_bands_in_order():
    banded = sweep_report.bands(pd.DataFrame({"n": range(20)}), "n")
    assert banded is not None
    assert banded.cat.ordered and banded.cat.categories.size == sweep_report.QUANTILES
