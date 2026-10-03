"""The standard ratios, and the three places they lie if you let them.

Sharpe is a ratio of two small numbers on this account, so it comes with its
standard error. The risk-free rate is required rather than defaulted to zero,
because zero is worth three percentage points a year here -- more than the
strategy's whole return. And the account is 96% cash, so its Sharpe is mostly
the cost of not owning T-bills; both readings are reported, never one.
"""
import numpy as np
import pandas as pd
import pytest

from analysis import metrics
from analysis.metrics import (MissingRate, drawdown, per_trade, report, returns,
                              risk_free, sharpe, sortino, with_cash_credited)

DAYS = pd.bdate_range("2024-01-02", periods=60)


def curve(equity, exposure=0.0):
    return pd.DataFrame({"date": [d.date() for d in DAYS[:len(equity)]],
                         "equity": equity,
                         "exposure": [exposure] * len(equity)})


def rising(rate=0.001, n=60, jitter=0.002, seed=0):
    """A rising account with REAL day-to-day variation.

    Not a geometric series: a perfectly constant return has no standard
    deviation, so every ratio is undefined and a test built on one is testing
    the floating-point noise left over from exponentiation. That noise is
    exactly what `NOISE` now refuses, and these fixtures used to depend on it.
    """
    wobble = np.random.default_rng(seed).normal(0, jitter, n - 1)
    steps = np.concatenate([[1.0], 1 + rate + wobble])
    return list(100_000 * np.cumprod(steps))


# ---------------------------------------------------------------- the rate

def write_rate(path, value=5.0):
    """A FRED cache written by the project's own writer, so the shape is the real one."""
    from data.fred import write_cache

    index = pd.DatetimeIndex([d.date() for d in DAYS]).tz_localize("America/New_York")
    write_cache(path, pd.Series(value, index=index.tz_convert("UTC")))
    return path


def test_the_rate_is_the_last_one_published_before_the_day_asked_about(tmp_path):
    # The cache stamps values at 16:00, not midnight. An exact reindex matches
    # nothing and hands back a column of NaN, which then turns every ratio into
    # NaN without anything saying so.
    path = write_rate(tmp_path / "RATE.csv")
    daily = risk_free([d.date() for d in DAYS[1:5]], cache=str(path), series_id="RATE")
    assert np.all(np.isfinite(daily))
    assert daily[0] == pytest.approx((1.05) ** (1 / metrics.YEAR) - 1)


def test_a_missing_rate_names_the_command_that_fetches_it(tmp_path):
    with pytest.raises(MissingRate, match="data.fred"):
        risk_free([DAYS[0].date()], cache=str(tmp_path / "NOPE.csv"), series_id="NOPE")


def test_a_day_before_the_series_begins_is_refused_not_filled_backwards(tmp_path):
    path = write_rate(tmp_path / "RATE.csv")
    with pytest.raises(MissingRate, match="no value at or before"):
        risk_free([pd.Timestamp("2020-01-02").date()], cache=str(path), series_id="RATE")


# ---------------------------------------------------------------- the ratios

def test_a_steadily_rising_account_beats_a_rate_below_it():
    daily = returns(curve(rising(0.001)))
    assert sharpe(daily, np.zeros(len(daily)))["sharpe"] > 0


def test_the_same_account_loses_to_a_rate_above_it():
    daily = returns(curve(rising(0.0001)))
    high = np.full(len(daily), 0.001)
    assert sharpe(daily, high)["sharpe"] < 0


def test_a_flat_account_has_no_sharpe_rather_than_a_division_by_zero():
    assert sharpe(returns(curve([100_000.0] * 10)), np.zeros(9)) is None


def test_the_standard_error_falls_as_the_record_lengthens():
    short = sharpe(np.random.default_rng(0).normal(0.001, 0.01, 50), np.zeros(50))
    long = sharpe(np.random.default_rng(0).normal(0.001, 0.01, 2_000), np.zeros(2_000))
    assert long["se"] < short["se"]


def test_sortino_is_undefined_rather_than_infinite_when_nothing_went_down():
    assert sortino(np.array([0.001] * 20), np.zeros(20)) is None


def test_sortino_beats_sharpe_when_the_violent_moves_are_the_upward_ones():
    # Small steady losses, occasional large gains: total volatility is mostly
    # upside, which Sharpe punishes and Sortino does not.
    jumpy = np.array([-0.001] * 18 + [0.03, 0.03])
    assert sortino(jumpy, np.zeros(20)) > sharpe(jumpy, np.zeros(20))["sharpe"]


def test_drawdown_measures_the_fall_and_how_long_it_lasted():
    fell = curve([100.0, 110.0, 99.0, 99.5, 120.0])
    deep = drawdown(fell)
    assert deep["depth_pct"] == pytest.approx(-10.0)
    assert deep["longest_days"] == 2 and deep["days_under_water"] == 2


# ---------------------------------------------------------------- the cash

def test_crediting_idle_cash_lifts_an_account_that_is_mostly_idle():
    # The simulated account holds cash at zero and is 96% cash, so its Sharpe
    # is mostly the cost of not owning bills. Both readings are reported.
    mostly_idle = curve(rising(0.00001), exposure=0.04)
    daily = returns(mostly_idle)
    rate = np.full(len(daily), 0.0001)
    credited = with_cash_credited(mostly_idle, daily, rate)
    assert sharpe(credited, rate)["sharpe"] > sharpe(daily, rate)["sharpe"]


def test_an_account_fully_invested_gains_nothing_from_the_credit():
    full = curve(rising(0.0005), exposure=1.0)
    daily = returns(full)
    rate = np.full(len(daily), 0.0001)
    assert np.allclose(with_cash_credited(full, daily, rate), daily)


# ---------------------------------------------------------------- the ledger

def ledger(profits):
    return pd.DataFrame({"profit": profits})


def test_the_trade_statistics_are_what_the_ledger_says():
    stats = per_trade(ledger([10.0, -5.0, 20.0, -25.0]))
    assert stats["trades"] == 4 and stats["win_rate_pct"] == pytest.approx(50.0)
    assert stats["expectancy"] == pytest.approx(0.0)
    assert stats["profit_factor"] == pytest.approx(30.0 / 30.0)


def test_a_ledger_that_never_lost_has_no_profit_factor_rather_than_infinity():
    # Infinity is a fact about the sample, not a good score.
    assert per_trade(ledger([1.0, 2.0]))["profit_factor"] is None


def test_an_empty_ledger_says_nothing_rather_than_zero():
    assert per_trade(ledger([])) is None


def test_the_report_carries_the_rate_it_was_measured_against():
    rising_curve = curve(rising(0.0002))
    daily = returns(rising_curve)
    numbers = report(rising_curve, ledger([1.0, -2.0]), np.full(len(daily), 0.0001))
    assert numbers["risk_free_pct"] > 0
    assert numbers["per_trade"]["trades"] == 2
    assert "Sharpe" in "\n".join(metrics.lines(numbers))


# ---------------------------------------------------------------- the oracle

def test_an_account_that_exactly_earns_the_rate_has_no_sharpe():
    # The check that found a real bug. Subtracting a series from itself leaves
    # 1e-16, not 0, so a guard written as `== 0` let a Sharpe of +0.26 through
    # on a line that said "Treasury bills" -- noise divided by noise, printed
    # to two decimals.
    rate = np.linspace(0.00015, 0.00020, 199)
    exactly = 100_000 * np.cumprod(1 + np.concatenate([[0.0], rate]))
    curve = pd.DataFrame({"date": [d.date() for d in pd.bdate_range("2024-01-02", periods=200)],
                          "equity": exactly, "exposure": 0.0})
    daily = returns(curve)
    assert np.abs(daily - rate).max() < 1e-12
    assert sharpe(daily, rate) is None
    assert sortino(daily, rate) is None
