"""Doing nothing clever, over exactly the same days.

A benchmark chosen after seeing the answer is worse than no benchmark, so the
four are fixed in the module and all four are reported. What is held still here
is that each one is what it claims: bills earn exactly the rate, a blended
benchmark at full exposure IS the index, and every curve is scored by the same
code as the account rather than by its own private arithmetic.
"""
import numpy as np
import pandas as pd
import pytest

from analysis import metrics
from analysis.benchmarks import (at_our_exposure, bills, closes_on, equal_weight, hold,
                                 lines, table)

SESSIONS = pd.bdate_range("2024-01-02", periods=40)
DATES = pd.Series([d.date() for d in SESSIONS])


def bars(closes, stamps=None, hour="21:00"):
    """Daily bars as the cache holds them: stamped at the session's close, in UTC."""
    stamps = SESSIONS if stamps is None else stamps
    index = pd.DatetimeIndex([f"{d.date()} {hour}" for d in stamps]).tz_localize("UTC")
    return pd.DataFrame({"close": closes}, index=index[:len(closes)])


def walk(start=100.0, step=1.0, n=40):
    return [start + step * i for i in range(n)]


# ---------------------------------------------------------------- the closes

def test_a_close_is_the_last_one_at_or_before_the_session():
    found = closes_on(bars(walk()), DATES[:3])
    assert list(found) == [100.0, 101.0, 102.0]


def test_a_session_before_the_series_begins_makes_the_benchmark_unavailable():
    # Better absent than back-filled: a benchmark that invents its own first
    # price is not the thing it is named after.
    late = bars(walk(n=5), stamps=SESSIONS[10:15])
    assert closes_on(late, DATES[:3]) is None


def test_no_bars_at_all_is_not_a_benchmark():
    assert closes_on(None, DATES) is None
    assert closes_on(pd.DataFrame(), DATES) is None


# ---------------------------------------------------------------- buy and hold

def test_holding_puts_everything_in_at_the_first_close():
    curve = hold(closes_on(bars(walk()), DATES), DATES, 100_000.0)
    assert curve["equity"].iloc[0] == pytest.approx(100_000.0)
    # 100 -> 139 over the window, so the account should be up the same share.
    assert curve["equity"].iloc[-1] == pytest.approx(100_000.0 * 139 / 100)
    assert (curve["exposure"] == 1.0).all()


def test_the_round_trip_is_charged_even_though_it_is_tiny():
    free = hold(closes_on(bars(walk()), DATES), DATES, 100_000.0)
    charged = hold(closes_on(bars(walk()), DATES), DATES, 100_000.0, cost_per_share=0.05)
    assert charged["equity"].iloc[-1] < free["equity"].iloc[-1]


def test_a_basket_of_one_name_is_that_name():
    one = equal_weight({"AAA": bars(walk())}, DATES, 100_000.0)
    alone = hold(closes_on(bars(walk()), DATES), DATES, 100_000.0)
    assert np.allclose(one["equity"], alone["equity"])


def test_a_basket_of_two_is_the_middle_of_them():
    fast, slow = bars(walk(step=2.0)), bars(walk(step=0.0))
    basket = equal_weight({"FAST": fast, "SLOW": slow}, DATES, 100_000.0)
    middle = (hold(closes_on(fast, DATES), DATES, 100_000.0)["equity"]
              + hold(closes_on(slow, DATES), DATES, 100_000.0)["equity"]) / 2
    assert np.allclose(basket["equity"], middle)


def test_a_name_with_a_gap_is_left_out_rather_than_filled_in():
    short = bars(walk(n=5), stamps=SESSIONS[10:15])
    basket = equal_weight({"AAA": bars(walk()), "GAPPY": short}, DATES, 100_000.0)
    assert np.allclose(basket["equity"],
                       hold(closes_on(bars(walk()), DATES), DATES, 100_000.0)["equity"])


# ---------------------------------------------------------------- cash, and the blend

def test_bills_earn_exactly_the_rate_they_are_measured_against():
    rate = np.linspace(0.0001, 0.0002, len(DATES) - 1)
    curve = bills(DATES, 100_000.0, rate)
    assert np.abs(metrics.returns(curve) - rate).max() < 1e-12
    # Which is why they have no Sharpe at all, and the table prints a dash.
    assert metrics.sharpe(metrics.returns(curve), rate) is None


def test_the_blend_at_full_exposure_is_the_index_itself():
    closes = closes_on(bars(walk()), DATES)
    rate = np.full(len(DATES) - 1, 0.0001)
    blended = at_our_exposure(closes, DATES, 100_000.0, rate, exposure=1.0)
    straight = hold(closes, DATES, 100_000.0)
    assert np.allclose(blended["equity"], straight["equity"])


def test_the_blend_keeps_the_index_sharpe_which_is_the_point_of_it():
    # Mixing a risky asset with the risk-free moves the return and the
    # volatility together, so the ratio survives. That is what makes this the
    # row that compares like with like.
    closes = closes_on(bars(walk()), DATES)
    rate = np.full(len(DATES) - 1, 0.00005)
    small = at_our_exposure(closes, DATES, 100_000.0, rate, exposure=0.04)
    full = at_our_exposure(closes, DATES, 100_000.0, rate, exposure=1.0)
    assert metrics.sharpe(metrics.returns(small), rate)["sharpe"] == pytest.approx(
        metrics.sharpe(metrics.returns(full), rate)["sharpe"], rel=0.01)


# ---------------------------------------------------------------- the table

def test_every_curve_goes_through_the_same_scorer():
    ours = pd.DataFrame({"date": DATES, "equity": walk(100_000.0, -10.0), "exposure": 0.04})
    rate = np.full(len(DATES) - 1, 0.0001)
    rows = table(ours, {"held": hold(closes_on(bars(walk()), DATES), DATES, 100_000.0),
                        "cash": bills(DATES, 100_000.0, rate),
                        "missing": None}, rate=rate)
    assert set(rows) == {"the account", "held", "cash"}      # None is dropped, not printed
    assert rows["held"]["total_return_pct"] > rows["the account"]["total_return_pct"]
    assert "exposure" in lines(rows)[0]
