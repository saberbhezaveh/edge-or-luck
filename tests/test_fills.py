"""One definition of what happened to a trade, used by the labeller and the backtester.

These tests are the contract both callers depend on. Each one pins a rule that
was chosen to be pessimistic, because the expensive error in a backtest is a
trade that was better on paper than it could have been in the market.
"""
import pandas as pd
import pytest

from analysis.fills import HORIZON, NO_FILL, STOP, TARGET, extremes, first_fill, resolve
from tests.conftest import rth_index


def bars(rows, start=0, freq="5min", sessions=3):
    """OHLC bars on real RTH 5-minute stamps: rows of (open, high, low, close)."""
    index = rth_index(sessions, freq)[start:start + len(rows)]
    frame = pd.DataFrame(rows, columns=["open", "high", "low", "close"], index=index, dtype=float)
    frame["volume"] = 1_000.0
    return frame


FLAT = (100.0, 100.2, 99.8, 100.0)             # a bar whose range contains 100.0
AWAY = (102.0, 102.5, 101.5, 102.0)            # a bar whose range does not


# ---------------------------------------------------------------- the fill

def test_a_fill_needs_a_bar_whose_range_contains_the_entry():
    frame = bars([AWAY, AWAY, FLAT, AWAY])
    assert first_fill(frame, 100.0) == frame.index[2]


def test_an_entry_the_market_never_traded_is_not_a_fill():
    assert first_fill(bars([AWAY] * 4), 100.0) is None


def test_no_bars_at_all_is_not_a_fill():
    assert first_fill(pd.DataFrame(), 100.0) is None
    assert first_fill(None, 100.0) is None


def test_a_signal_the_market_never_filled_is_reported_not_scored():
    outcome = resolve(bars([AWAY] * 4), "LONG", 100.0, 98.0, 104.0)
    assert outcome["exit_reason"] == NO_FILL
    assert outcome["r_multiple"] is None and outcome["return_pct"] is None
    assert outcome["correct"] is None and outcome["bars_held"] == 0
    assert outcome["fill_index"] is None


def test_an_unfilled_signal_still_says_where_price_went():
    # It never traded 100.0, but the high tells us the entry was left behind.
    outcome = resolve(bars([AWAY] * 4), "LONG", 100.0, 98.0, 104.0)
    assert outcome["max_favorable_pct"] == pytest.approx(2.5)
    assert outcome["max_adverse_pct"] == pytest.approx(0.0)


# ------------------------------------------------- watching starts on the filling bar

def test_a_trade_can_be_stopped_on_the_bar_that_filled_it():
    # One bar, wide enough to contain both the entry and the stop. Price was
    # inside that range and so was everything else the bar did.
    frame = bars([(100.0, 100.5, 97.5, 98.5)])
    outcome = resolve(frame, "LONG", 100.0, 98.0, 104.0)
    assert outcome["exit_reason"] == STOP
    assert outcome["fill_index"] == outcome["exit_index"] == frame.index[0]
    assert outcome["bars_held"] == 1


def test_bars_before_the_fill_are_not_part_of_the_trade():
    # The first bar trades entirely below the entry and dips to 97, under the
    # stop -- but the entry had not filled yet, so that is not this trade's
    # loss. It fills on the next bar and reaches its target.
    frame = bars([(99.0, 99.5, 97.0, 99.0), FLAT, (100.0, 104.5, 100.0, 104.2)])
    outcome = resolve(frame, "LONG", 100.0, 98.0, 104.0)
    assert outcome["exit_reason"] == TARGET
    assert outcome["fill_index"] == frame.index[1]
    assert outcome["bars_held"] == 2


# ---------------------------------------------------------------- ties

def test_a_bar_that_could_be_either_is_a_stop():
    # This bar's range holds the entry, the stop and the target. Intrabar order
    # is unknown, so the worse reading is the honest one.
    frame = bars([(100.0, 104.5, 97.5, 101.0)])
    assert resolve(frame, "LONG", 100.0, 98.0, 104.0)["exit_reason"] == STOP


def test_a_short_bar_that_could_be_either_is_also_a_stop():
    frame = bars([(100.0, 102.5, 95.5, 99.0)])
    assert resolve(frame, "SHORT", 100.0, 102.0, 96.0)["exit_reason"] == STOP


# ---------------------------------------------------------------- the horizon

def test_a_trade_that_ends_neither_way_exits_at_the_last_close():
    frame = bars([FLAT] * 5)
    outcome = resolve(frame, "LONG", 100.0, 98.0, 104.0)
    assert outcome["exit_reason"] == HORIZON
    assert outcome["exit_price"] == float(frame["close"].iloc[-1])
    assert outcome["exit_index"] == frame.index[-1]


def test_the_window_is_the_callers_question():
    # The same bars, cut two different ways, are two different trades.
    rows = [FLAT, FLAT, (100.0, 104.5, 100.0, 104.2)]
    assert resolve(bars(rows).iloc[:2], "LONG", 100.0, 98.0, 104.0)["exit_reason"] == HORIZON
    assert resolve(bars(rows), "LONG", 100.0, 98.0, 104.0)["exit_reason"] == TARGET


# ---------------------------------------------------------------- the arithmetic

def test_r_multiple_is_measured_against_the_risk_that_was_taken():
    frame = bars([FLAT, (100.0, 104.5, 100.0, 104.2)])
    outcome = resolve(frame, "LONG", 100.0, 98.0, 104.0)
    assert outcome["r_multiple"] == pytest.approx(2.0)     # 4.0 gained against 2.0 risked
    assert outcome["return_pct"] == pytest.approx(4.0)
    assert outcome["correct"] == 1


def test_a_short_is_measured_in_the_direction_it_was_taken():
    frame = bars([FLAT, (100.0, 100.0, 95.5, 96.0)])
    outcome = resolve(frame, "SHORT", 100.0, 102.0, 96.0)
    assert outcome["exit_reason"] == TARGET
    assert outcome["r_multiple"] == pytest.approx(2.0)
    assert outcome["return_pct"] == pytest.approx(4.0) and outcome["correct"] == 1


def test_excursions_are_signed_by_the_direction():
    frame = bars([(100.0, 103.0, 97.0, 100.0)])
    favorable, adverse = extremes(frame, 100.0, "LONG")
    assert favorable == pytest.approx(3.0) and adverse == pytest.approx(-3.0)
    favorable, adverse = extremes(frame, 100.0, "SHORT")
    assert favorable == pytest.approx(3.0) and adverse == pytest.approx(-3.0)


def test_excursions_stop_at_the_exit_and_do_not_read_the_future():
    # The target is hit on the second bar; the third rips higher. That move was
    # never available to this trade.
    frame = bars([FLAT, (100.0, 104.5, 100.0, 104.2), (104.0, 115.0, 104.0, 114.0)])
    outcome = resolve(frame, "LONG", 100.0, 98.0, 104.0)
    assert outcome["max_favorable_pct"] == pytest.approx(4.5)


def test_a_stop_at_the_entry_leaves_the_r_multiple_undefined_rather_than_infinite():
    frame = bars([FLAT] * 3)
    assert resolve(frame, "LONG", 100.0, 100.0, 104.0)["r_multiple"] is None
