"""Running the rules over the whole cached universe, and the traps in doing so.

The point of the sweep is to replace «four trades in ten days» with enough
outcomes to argue with. That is only worth doing if the sampling is honest and
the fills are the same ones the live record is scored by, so those two are what
these tests hold still.
"""
import pandas as pd
import pytest

from analysis.backtest_sweep import (BARS_PER_SESSION, MAX_CLOCK_GAP_BARS, SIGNAL_COLUMNS,
                                     aliasing, cached_timeframes, clock_times, signal_row)
from analysis.backtester import _trade_metrics, simulate_trade
from core.config import CONFIG
from tests.conftest import rth_index

PLAN = {"entry": 100.0, "stop_loss": 98.0, "target_2": 104.0, "risk_per_share": 2.0}

# These tests are about FILLS, not about cost. A cost of zero says so out loud,
# where zeroing two cost knobs used to say it by implication -- and left the
# tests coupled to whatever those knobs happened to be called.
def FREE(*_, **__):
    return 0.0



def bars(rows, sessions=3):
    index = rth_index(sessions, "5min")[:len(rows)]
    frame = pd.DataFrame(rows, columns=["open", "high", "low", "close"], index=index, dtype=float)
    frame["volume"] = 1_000.0
    return frame


SIGNAL = (100.0, 100.5, 99.5, 100.0)           # the bar the decision is taken on
AWAY = (102.0, 102.5, 101.5, 102.0)            # never trades 100.0


# ---------------------------------------------------------------- sampling

def test_the_clock_times_a_stride_lands_on_are_counted_by_arithmetic():
    # Offsets 0, s, 2s ... modulo 78 are the multiples of gcd(s, 78).
    assert clock_times(BARS_PER_SESSION) == {"times": 1, "gap_bars": 78}
    assert clock_times(6) == {"times": 13, "gap_bars": 6}
    assert clock_times(12) == {"times": 13, "gap_bars": 6}      # gcd(12, 78) = 6, not 12
    assert clock_times(13) == {"times": 6, "gap_bars": 13}
    assert clock_times(1) == {"times": 78, "gap_bars": 1}
    assert clock_times(0) is None and clock_times(-3) is None


def test_a_stride_that_only_ever_sees_the_open_is_refused():
    warning = aliasing(BARS_PER_SESSION)
    assert warning and "1 time(s) of day" in warning
    assert aliasing(2 * BARS_PER_SESSION) is not None          # every other day, still the open


def test_a_stride_that_sees_only_a_few_moments_a_day_is_refused():
    assert aliasing(39) is not None                             # two times of day
    assert aliasing(26) is not None                             # three, 130 minutes apart


def test_a_stride_that_covers_the_session_is_accepted():
    # Thirteen evaluation times, half an hour apart, is even coverage -- the
    # first version of this guard wrongly refused 6 for dividing 78 evenly and
    # wrongly cleared 12, which lands on exactly the same thirteen times.
    assert aliasing(6) is None and aliasing(12) is None
    assert aliasing(1) is None                                  # every bar, so every time of day


def test_the_configured_stride_covers_the_session():
    # This is the one the sweep actually runs with. If it ever stopped covering
    # the session the number it produced would be about a few moments of the
    # day, not about a strategy.
    assert aliasing(CONFIG["backtest"]["sweep_stride"]) is None


def test_the_accepted_gap_is_at_most_an_hour():
    assert MAX_CLOCK_GAP_BARS == 12                             # 12 five-minute bars


# ---------------------------------------------------------- the cache, not the network

def test_a_symbol_with_no_cached_history_is_skipped_rather_than_fetched():
    class EmptyCache:
        """Stands in for a cache miss; a real fetch would need the network."""

        def load(self, key):
            return None, {}

    assert cached_timeframes("NOPE", cache=EmptyCache()) is None


# ------------------------------------------------- fills, shared with the live record

def test_the_signal_bar_cannot_fill_its_own_decision():
    # The decision is taken at the CLOSE of bar 0. Bar 0's range contains the
    # entry, but that bar had already finished -- filling on it reads the past.
    frame = bars([SIGNAL, AWAY, AWAY, AWAY])
    trade = simulate_trade(frame, 0, "LONG", PLAN, cost=FREE)
    assert trade["outcome"] == "NO_FILL"
    assert trade["fill_timestamp"] is None


def test_a_signal_the_market_never_filled_carries_no_profit_or_loss():
    trade = simulate_trade(bars([SIGNAL] + [AWAY] * 3), 0, "LONG", PLAN,
                           cost=FREE)
    assert trade["net_pnl_per_share"] is None and trade["r_multiple"] is None
    assert trade["entry"] is None and trade["exit"] is None


def test_a_trade_can_be_stopped_on_the_bar_it_entered_on():
    # Bar 1 contains both the entry and the stop. The old backtester started
    # watching at bar 2 and handed this trade a free bar of protection.
    frame = bars([SIGNAL, (100.0, 100.5, 97.5, 98.5), (98.0, 105.0, 98.0, 104.5)])
    trade = simulate_trade(frame, 0, "LONG", PLAN, cost=FREE)
    assert trade["outcome"] == "STOP"
    assert trade["fill_timestamp"] == trade["exit_timestamp"] == frame.index[1]


def test_a_signal_on_the_last_bar_is_not_a_trade():
    frame = bars([SIGNAL, SIGNAL])
    assert simulate_trade(frame, 1, "LONG", PLAN) is None


def test_the_holding_limit_counts_bars_after_the_decision():
    # Two bars of holding: the target arrives on the third and must be missed.
    frame = bars([SIGNAL, SIGNAL, SIGNAL, (100.0, 104.5, 100.0, 104.2)])
    trade = simulate_trade(frame, 0, "LONG", PLAN, max_holding_bars=2,
                           cost=FREE)
    assert trade["outcome"] == "TIME_EXIT" and trade["exit_timestamp"] == frame.index[2]


# ---------------------------------------------------------------- what gets averaged

def test_unfilled_signals_are_counted_but_never_averaged_with_trades():
    frame = bars([SIGNAL, (100.0, 104.5, 100.0, 104.2), AWAY, AWAY])
    filled = simulate_trade(frame, 0, "LONG", PLAN, cost=FREE)
    missed = simulate_trade(bars([SIGNAL] + [AWAY] * 3), 0, "LONG", PLAN,
                            cost=FREE)
    metrics = _trade_metrics([filled, missed])
    assert metrics["signals"] == 2 and metrics["trades"] == 1 and metrics["never_filled"] == 1
    assert metrics["fill_rate_pct"] == pytest.approx(50.0)
    assert metrics["win_rate_pct"] == pytest.approx(100.0)      # one trade, not one in two


def test_a_run_where_nothing_filled_reports_that_rather_than_zero_trades():
    metrics = _trade_metrics([simulate_trade(bars([SIGNAL] + [AWAY] * 3), 0, "LONG", PLAN)])
    assert metrics["signals"] == 1 and metrics["trades"] == 0 and metrics["fill_rate_pct"] == 0.0


# ---------------------------------------------- the shape of the evidence

def test_the_declared_columns_are_the_columns_a_sweep_actually_writes():
    # SIGNAL_COLUMNS exists so a symbol that found nothing can still say so in
    # the same shape. If it drifts from the real row, an empty file stops being
    # concatenable with a full one and nobody notices until the aggregation.
    frame = bars([SIGNAL, (100.0, 104.5, 100.0, 104.2), AWAY, AWAY])
    trade = simulate_trade(frame, 0, "LONG", PLAN, cost=FREE)
    plan = {"setup": "pullback", "mtf": {"MTF_Alignment_Score": 60.0,
                                        "confidence": "HIGH", "confidence_score": 68.4}}
    assert tuple(signal_row("aapl", plan, trade)) == SIGNAL_COLUMNS


def test_a_row_carries_the_symbol_upper_cased_and_the_plan_beside_the_outcome():
    frame = bars([SIGNAL, (100.0, 104.5, 100.0, 104.2), AWAY, AWAY])
    trade = simulate_trade(frame, 0, "LONG", PLAN, cost=FREE)
    plan = {"setup": "pullback", "mtf": {"MTF_Alignment_Score": 60.0,
                                        "confidence": "HIGH", "confidence_score": 68.4}}
    row = signal_row("aapl", plan, trade)
    assert row["symbol"] == "AAPL" and row["setup"] == "pullback"
    assert row["confidence"] == "HIGH" and row["outcome"] == "TARGET_2"


def test_the_number_behind_the_confidence_label_is_recorded_beside_it():
    # The label takes two values in five years of swept history, MODERATE and
    # HIGH, because the entry rules refuse LOW outright. Two values are not a
    # calibration curve, so the question «was a signal said to be 70% sure right
    # 70% of the time?» cannot be asked of the label at all. The number can
    # answer it, costs one column, and is already in the plan.
    frame = bars([SIGNAL, (100.0, 104.5, 100.0, 104.2), AWAY, AWAY])
    trade = simulate_trade(frame, 0, "LONG", PLAN, cost=FREE)
    plan = {"setup": "pullback", "mtf": {"MTF_Alignment_Score": 60.0,
                                        "confidence": "HIGH", "confidence_score": 68.4}}
    row = signal_row("aapl", plan, trade)
    assert row["confidence_score"] == 68.4
    assert row["confidence"] != row["confidence_score"]


def test_a_symbol_with_no_cache_is_not_the_same_answer_as_a_symbol_with_no_signals(monkeypatch):
    # A file means "swept". A symbol we could not sweep must not get one, or the
    # next run skips it and the hole is recorded as done.
    import analysis.backtest_sweep as sweep

    monkeypatch.setattr(sweep, "cached_timeframes", lambda *a, **k: None)
    assert sweep.sweep_symbol("NOPE") is None
