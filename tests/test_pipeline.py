"""Smoke and rule tests for the technical → alignment → entry → risk → backtest chain."""
import pandas as pd
import pytest

from analysis.backtester import _completed_slice, simulate_trade
from analysis.entry_risk import build_entry_risk_plan
from analysis.mtf_alignment import build_mtf_alignment
from analysis.mtf_technical import analyze_timeframe
from analysis.risk_engine import evaluate_trade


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
    trade = simulate_trade(bars, 0, "LONG", plan, slippage_bps=0, commission_per_share=0)
    assert trade["outcome"] == "STOP"
    assert trade["net_pnl_per_share"] == pytest.approx(-2.0)


def test_backtest_slice_hides_unfinished_bars(five_min_bars):
    evaluation_time = five_min_bars.index[10]
    visible = _completed_slice(five_min_bars, "5Min", evaluation_time)
    assert visible.index.max() + pd.Timedelta("5min") <= evaluation_time
    assert len(visible) == 10
