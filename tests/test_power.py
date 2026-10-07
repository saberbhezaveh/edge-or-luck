"""The arithmetic that decides what gets coded, and the test that keeps it honest.

The most important test here is `test_a_planted_correlation_is_found`. Every
other number in `analysis/power.py` is a standard error, and a standard error
that is quietly too large makes every candidate look dead -- which is the
comfortable answer, and the one a tired person would accept. So the module has
to prove it can see an effect that is really there before its "below the bar"
is worth anything.
"""
import numpy as np
import pandas as pd
import pytest

from analysis import costs, power
from analysis.robustness import effective_n, required_effect, sidak_threshold
from analysis.sweep_report import cluster_test


def frame_of(symbols, days, seed=0, slope=0.0, noise=1.0):
    rng = np.random.default_rng(seed)
    rows = []
    dates = pd.date_range("2022-01-03", periods=days, freq="B")
    for symbol in symbols:
        signal = rng.normal(size=days)
        outcome = slope * signal + noise * rng.normal(size=days)
        rows.append(pd.DataFrame({"symbol": symbol, "date": dates,
                                  "signal": signal, "outcome": outcome}))
    return pd.concat(rows, ignore_index=True)


# --- the correlation-as-a-mean trick -------------------------------------------------

def test_the_paired_mean_is_the_correlation():
    frame = frame_of(["A", "B", "C"], 200, seed=1, slope=0.4)
    paired = power.correlation_as_a_mean(frame, "signal", "outcome")
    expected = frame["signal"].corr(frame["outcome"])
    assert paired["paired"].mean() == pytest.approx(expected, abs=1e-12)


def test_too_few_rows_or_a_flat_column_gives_nothing():
    assert power.correlation_as_a_mean(frame_of(["A"], 2), "signal", "outcome") is None
    flat = frame_of(["A"], 50)
    flat["signal"] = 1.0
    assert power.correlation_as_a_mean(flat, "signal", "outcome") is None


def test_a_planted_correlation_is_found():
    """A real effect MUST clear the bar, or 'below the bar' means nothing."""
    frame = frame_of([f"S{i}" for i in range(31)], 400, seed=7, slope=0.35)
    paired = power.correlation_as_a_mean(frame, "signal", "outcome")
    test = cluster_test(paired, value="paired", by="symbol", and_by="date")
    planted = 0.35 / np.sqrt(1 + 0.35 ** 2)
    assert test["mean"] == pytest.approx(planted, abs=0.03)
    assert abs(test["cluster_t"]) > sidak_threshold(400), "the test cannot see a real effect"
    assert required_effect(test["se"], 400) < abs(test["mean"])


def test_no_effect_does_not_clear_the_bar():
    frame = frame_of([f"S{i}" for i in range(31)], 400, seed=11, slope=0.0)
    paired = power.correlation_as_a_mean(frame, "signal", "outcome")
    test = cluster_test(paired, value="paired", by="symbol", and_by="date")
    assert abs(test["cluster_t"]) < sidak_threshold(400)


# --- the seal ------------------------------------------------------------------------

def test_a_held_out_symbol_fails_loudly():
    held = sorted(power.HELD_OUT)[0]
    frame = pd.DataFrame({"symbol": [held], "date": [pd.Timestamp("2022-01-03")]})
    with pytest.raises(AssertionError, match="held-out"):
        power._assert_sealed(frame)


def test_a_sealed_date_fails_loudly():
    frame = pd.DataFrame({"symbol": [power.UNIVERSE[0]],
                          "date": [pd.Timestamp(power.SEAL_STARTS)]})
    with pytest.raises(AssertionError, match="sealed dates"):
        power._assert_sealed(frame)


def test_in_sample_rows_pass():
    frame = pd.DataFrame({"symbol": [power.UNIVERSE[0]], "date": [pd.Timestamp("2022-01-03")]})
    assert power._assert_sealed(frame) is frame


# --- the bootstrap -------------------------------------------------------------------

def test_singleton_clusters_reproduce_the_plain_error():
    """With one row per cluster there is no clustering left, so it must match iid."""
    frame = frame_of(["A"], 600, seed=3)
    frame["cluster"] = range(len(frame))
    error, count = power.wild_cluster_error(frame, "outcome", "cluster", draws=3000)
    plain = frame["outcome"].std(ddof=1) / np.sqrt(len(frame))
    assert count == len(frame)
    assert error == pytest.approx(plain, rel=0.08)


def test_the_bootstrap_is_reproducible():
    frame = frame_of(["A", "B"], 200, seed=5)
    first = power.wild_cluster_error(frame, "outcome", "symbol", draws=500)
    second = power.wild_cluster_error(frame, "outcome", "symbol", draws=500)
    assert first == second


def test_perfectly_correlated_clusters_inflate_the_error():
    rows = []
    for day in range(200):
        shared = np.random.default_rng(day).normal()
        rows += [{"symbol": f"S{i}", "date": day, "outcome": shared} for i in range(20)]
    frame = pd.DataFrame(rows)
    clustered, _ = power.wild_cluster_error(frame, "outcome", "date", draws=2000)
    plain = frame["outcome"].std(ddof=1) / np.sqrt(len(frame))
    assert clustered > 3 * plain


# --- the simulated event calendar ----------------------------------------------------

def test_the_calendar_is_deterministic():
    """The first version used hash(), which is salted per process and moved the answer."""
    years = [2022, 2023]
    assert power.event_calendar(["AAPL", "MSFT"], years).equals(
        power.event_calendar(["MSFT", "AAPL"], years))


def test_the_calendar_has_four_reports_a_year():
    calendar = power.event_calendar(["AAPL"], range(2021, 2026))
    assert len(calendar) == 4 * 5
    assert calendar["target"].dt.month.nunique() == 4


def test_events_snap_forward_to_a_real_session():
    sessions = pd.DataFrame({"symbol": "AAPL",
                             "date": pd.to_datetime(["2022-01-20", "2022-02-20"]),
                             "forward": [0.01, 0.02]})
    calendar = pd.DataFrame({"symbol": ["AAPL"], "target": [pd.Timestamp("2022-01-25")]})
    events = power.events_from(sessions, calendar)
    assert list(events["date"]) == [pd.Timestamp("2022-02-20")]


def test_a_calendar_beyond_the_data_yields_nothing():
    sessions = pd.DataFrame({"symbol": "AAPL", "date": pd.to_datetime(["2022-01-20"])})
    calendar = pd.DataFrame({"symbol": ["AAPL"], "target": [pd.Timestamp("2030-01-01")]})
    assert power.events_from(sessions, calendar) is None


# --- the cost side -------------------------------------------------------------------

def test_the_opening_leg_costs_more_but_only_one_leg():
    """The plan said the gap candidate pays 2.8x. Only its ENTRY is at the open."""
    pooled = costs.measured_table()["pooled_bps"]
    gap = power.leg_cost_bps("first", "rest")
    plain = power.leg_cost_bps("rest", "rest")
    assert gap > plain
    assert gap / pooled == pytest.approx(1.89, abs=0.02)
    assert gap / pooled < costs.measured_table()["opening"]["first"]["multiple"]


def test_the_plain_round_trip_is_the_measured_one():
    pooled = costs.measured_table()["pooled_bps"]
    assert power.leg_cost_bps("rest", "rest") == pytest.approx(pooled, rel=1e-9)


def test_an_unknown_bucket_falls_back_to_the_plain_spread():
    """A typo in a bucket name must not quietly price a leg at zero."""
    assert power.leg_cost_bps("nonsense", "rest") == pytest.approx(
        power.leg_cost_bps("rest", "rest"), rel=1e-9)


# --- the bars ------------------------------------------------------------------------

def test_the_required_effect_rises_with_the_looking():
    assert required_effect(0.02, 10) < required_effect(0.02, 1000)
    assert required_effect(0.02, 312) == pytest.approx(sidak_threshold(312) * 0.02)


def test_the_required_effect_refuses_a_bad_error():
    assert np.isnan(required_effect(0))
    assert np.isnan(required_effect(None))
    assert np.isnan(required_effect(-1))


def test_effective_n_recovers_the_row_count_when_rows_are_independent():
    frame = frame_of(["A"], 500, seed=9)
    spread = frame["outcome"].std(ddof=1)
    assert effective_n(spread, spread / np.sqrt(500)) == pytest.approx(500, rel=1e-9)
    assert np.isnan(effective_n(1.0, 0))


# --- the conditional candidate -------------------------------------------------------

def test_the_condition_cuts_the_sample_and_turns_the_signal_around():
    frame = pd.DataFrame({
        "symbol": "A", "date": pd.date_range("2022-01-03", periods=4, freq="B"),
        "dollars": [100.0, 400.0, 100.0, 100.0], "mean_dollars": [100.0] * 4,
        "mean_range": [0.02] * 4, "close_to_close": [0.01, 0.04, 0.01, 0.01],
        "next_session": [0.0] * 4,
    })
    rows = power.conditional_reversal_rows(frame)
    assert len(rows) == 1
    assert rows["close_to_close"].iloc[0] == pytest.approx(-2.0)


def test_a_missing_symbol_is_not_an_error():
    assert power.session_rows("NOTATICKER") is None


def test_an_empty_panel_says_where_it_looked():
    with pytest.raises(RuntimeError, match="no 5Min bars on disk"):
        power.panel(["NOTATICKER"])
