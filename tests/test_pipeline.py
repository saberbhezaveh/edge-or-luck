"""Smoke and rule tests for the technical → alignment → entry → risk → backtest chain."""
import pandas as pd
import pytest

from analysis.backtester import simulate_trade
from data.multi_timeframe import completed_bars, completed_bars_by_scan
from tests.conftest import rth_index
from analysis.entry_risk import build_entry_risk_plan
from analysis.mtf_alignment import build_mtf_alignment
from analysis.mtf_technical import analyze_timeframe
from analysis.risk_engine import evaluate_trade


# These tests are about FILLS, not about cost. A cost of zero says so out loud,
# where zeroing two cost knobs used to say it by implication -- and left the
# tests coupled to whatever those knobs happened to be called.
def FREE(*_, **__):
    return 0.0


def test_analyze_timeframe_returns_every_engine(daily_bars):
    result = analyze_timeframe(daily_bars)
    for key in ("trend", "momentum", "volatility", "volume", "price_action", "vwap_support", "market_structure"):
        assert key in result
    assert result["complete_bar_timestamp"] == daily_bars.index[-1]


def test_uptrend_reads_bullish(daily_bars):
    result = analyze_timeframe(daily_bars)
    assert result["trend"]["trend"] == "BULLISH"


def _same_result_everywhere(bars):
    result = analyze_timeframe(bars)
    return {name: result for name in ("1D", "4H", "1H", "15Min", "5Min", "1Min")}


def test_alignment_of_identical_bullish_timeframes(daily_bars):
    alignment = build_mtf_alignment(_same_result_everywhere(daily_bars))
    assert alignment["HTF_Bias"] == "BULLISH"
    assert alignment["MTF_Alignment_Score"] > 0
    assert alignment["conflict_level"] == "LOW"


def test_entry_plan_is_long_or_wait_never_short_in_uptrend(daily_bars):
    plan = build_entry_risk_plan(_same_result_everywhere(daily_bars))
    assert plan["action"] in {"LONG", "WAIT"}
    if plan["action"] == "LONG":
        risk = plan["risk_plan"]
        assert risk["stop_loss"] < risk["entry"] < risk["target_1"] < risk["target_2"]


LONG_PLAN = {"action": "LONG", "risk_plan": {"entry": 100.0, "risk_per_share": 2.0}}
# These tests are about risk limits, not about what kind of day it is. An
# unknown day type halves the size on purpose, so it is named here to hold
# that axis still; tests/test_session_rules.py is where it varies.
KNOWN_DAY = "TREND_UP"


def evaluate_trade_day(*args, **kwargs):
    kwargs.setdefault("day_type", KNOWN_DAY)
    return evaluate_trade(*args, **kwargs)
ACCOUNT = {"equity": 100_000, "daily_realized_pnl": 0}


def test_risk_sizes_by_risk_per_trade():
    decision = evaluate_trade_day(LONG_PLAN, "TEST", ACCOUNT)
    assert decision["approved"]
    assert decision["shares"] == 100          # min(0.5% risk → 250 sh, 10% position → 100 sh)
    assert decision["risk_dollars"] <= 100_000 * 0.005


def test_risk_vetoes_after_daily_loss_limit():
    decision = evaluate_trade_day(LONG_PLAN, "TEST", {"equity": 100_000, "daily_realized_pnl": -2_000})
    assert not decision["approved"] and decision["shares"] == 0


def test_risk_vetoes_duplicate_position():
    decision = evaluate_trade_day(LONG_PLAN, "TEST", ACCOUNT, positions=[{"symbol": "test", "market_value": 5_000}])
    assert not decision["approved"]


def test_risk_vetoes_wait_plan():
    assert not evaluate_trade_day({"action": "WAIT", "risk_plan": None}, "TEST", ACCOUNT)["approved"]


def test_risk_shrinks_size_in_high_volatility():
    context = {"market_regime": "HIGH_VOLATILITY"}
    decision = evaluate_trade_day(LONG_PLAN, "TEST", ACCOUNT, market_context=context)
    assert decision["shares"] == 25


def test_backtest_stop_wins_when_bar_hits_stop_and_target():
    index = pd.date_range("2026-06-01 13:30", periods=3, freq="5min", tz="UTC")
    bars = pd.DataFrame({"open": [100, 100, 100], "high": [100, 105, 100], "low": [100, 95, 100],
                         "close": [100, 100, 100], "volume": [1, 1, 1]}, index=index)
    plan = {"entry": 100.0, "stop_loss": 98.0, "target_2": 104.0, "risk_per_share": 2.0}
    trade = simulate_trade(bars, 0, "LONG", plan, cost=FREE)
    assert trade["outcome"] == "STOP"
    assert trade["net_pnl_per_share"] == pytest.approx(-2.0)


def test_backtest_slice_hides_unfinished_bars(five_min_bars):
    evaluation_time = five_min_bars.index[10]
    visible = completed_bars(five_min_bars, evaluation_time, "5Min")
    assert visible.index.max() + pd.Timedelta("5min") <= evaluation_time
    assert len(visible) == 10


# ------------------------------------------------- the fast slice is the same slice

def _rth_frame(sessions, freq):
    """OHLCV on real RTH stamps, the shape every intraday frame has."""
    index = rth_index(sessions, freq)
    frame = pd.DataFrame({"open": 1.0, "high": 1.0, "low": 1.0, "close": 1.0, "volume": 1.0},
                         index=index)
    return frame


@pytest.mark.parametrize("timeframe,freq", [("1Min", "1min"), ("5Min", "5min"), ("15Min", "15min")])
def test_the_fast_slice_answers_exactly_what_the_scan_answers(timeframe, freq):
    """Binary search instead of timing every bar -- but the same bars.

    The scan cost nothing worth saving on two years of history; on five it was
    74% of an evaluation, and 1.2 s of that was the 1Min frame alone. A faster
    filter is only worth having if it is the same filter, so this compares them
    at every bar boundary and either side of the ends.
    """
    frame = _rth_frame(3, freq)
    probes = list(frame.index[::7])
    probes += [frame.index[0] - pd.Timedelta(days=2), frame.index[-1] + pd.Timedelta(days=2)]
    probes += [stamp + pd.Timedelta(seconds=1) for stamp in frame.index[::13]]
    for at in probes:
        fast = completed_bars(frame, at, timeframe)
        scan = completed_bars_by_scan(frame, at, timeframe)
        # frame.index[:0] rather than DatetimeIndex([]): the empty placeholder has
        # to carry the same tz and name, or the comparison fails on the wrapper.
        fast_index = frame.index[:0] if fast is None else fast.index
        assert fast_index.equals(scan.index), f"{timeframe} at {at}: {len(fast_index)} vs {len(scan)}"


def test_an_unsorted_index_falls_back_to_the_scan():
    # The prefix argument needs a sorted index; without one, binary search would
    # silently answer something else.
    frame = _rth_frame(1, "5min")
    shuffled = frame.iloc[[5, 0, 3, 1, 4, 2]]
    at = frame.index[3]
    assert not shuffled.index.is_monotonic_increasing
    assert completed_bars(shuffled, at, "5Min").index.equals(
        completed_bars_by_scan(shuffled, at, "5Min").index)


def test_nothing_is_complete_before_the_first_bar_ends():
    frame = _rth_frame(1, "5min")
    # None rather than an empty frame: "no history" and "history with nothing in
    # it" are the same fact, and one of them is easy to use by accident.
    assert completed_bars(frame, frame.index[0], "5Min") is None
    assert len(completed_bars(frame, frame.index[0] + pd.Timedelta(minutes=5), "5Min")) == 1
