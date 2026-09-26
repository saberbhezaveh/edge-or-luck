"""Branches an audit found that no test had ever run.

The suite was instrumented to record every refusal the risk engine actually
produced across 1,100 tests. Almost all of them fired. These did not -- and an
unrun branch is exactly where the intraday day-type bug hid: the rule was
tested, its input was wrong, and nothing exercised the path that would have
shown it.
"""
import pytest

from analysis.risk_engine import SIZE, evaluate_trade

PLAN = {"action": "LONG", "risk_plan": {"entry": 100.0, "risk_per_share": 2.0}}
SHORT_PLAN = {"action": "SHORT", "risk_plan": {"entry": 100.0, "risk_per_share": 2.0}}
ACCOUNT = {"equity": 100_000, "last_equity": 100_000, "equity_change": 0.0, "realized_pnl": 0.0}
DAY = "TREND_UP"


def test_an_account_with_no_equity_is_refused():
    decision = evaluate_trade(PLAN, "TEST", {**ACCOUNT, "equity": 0.0}, day_type=DAY)
    assert not decision["approved"] and "equity must be positive" in decision["reasons"][0]


def test_a_negative_equity_is_refused_too():
    decision = evaluate_trade(PLAN, "TEST", {**ACCOUNT, "equity": -5_000.0}, day_type=DAY)
    assert not decision["approved"]


@pytest.mark.parametrize("risk_plan", [
    {"entry": 0.0, "risk_per_share": 2.0},
    {"entry": -100.0, "risk_per_share": 2.0},
    {"entry": 100.0, "risk_per_share": 0.0},
    {"entry": 100.0, "risk_per_share": -1.0},
])
def test_a_plan_with_impossible_geometry_is_refused(risk_plan):
    """A zero stop distance would divide the risk budget by nothing."""
    decision = evaluate_trade({"action": "LONG", "risk_plan": risk_plan}, "TEST", ACCOUNT,
                              day_type=DAY)
    assert not decision["approved"]
    assert "must be positive" in decision["reasons"][0]


# --- every regime multiplier, which only two of five had ever run ------------

@pytest.mark.parametrize("plan,context,expected,phrase", [
    (PLAN, {"market_regime": "BEAR", "technology_sector_bias": "NEUTRAL"},
     SIZE["bear_long"], "Bear market"),
    (PLAN, {"market_regime": "BEAR", "technology_sector_bias": "BEARISH"},
     SIZE["bear_long_bearish_tech"], "bearish technology sector"),
    (SHORT_PLAN, {"market_regime": "BULL"}, SIZE["bull_short"], "Bull market"),
    (PLAN, {"market_regime": "SIDEWAYS"}, SIZE["sideways"], "Sideways market"),
    (PLAN, {"market_regime": "HIGH_VOLATILITY"}, SIZE["high_volatility"], "High market volatility"),
    (PLAN, {"market_regime": "BULL"}, 1.0, "supports normal position sizing"),
])
def test_each_regime_sizes_the_way_config_says(plan, context, expected, phrase):
    decision = evaluate_trade(plan, "TEST", ACCOUNT, day_type=DAY, sector="Technology",
                              market_context=context)
    assert decision["market_size_multiplier"] == expected
    assert any(phrase in reason for reason in decision["reasons"])


def test_a_bear_market_hits_a_long_and_not_a_short():
    """The asymmetry is the point: the cut follows the direction, not the plan."""
    context = {"market_regime": "BEAR", "technology_sector_bias": "NEUTRAL"}
    assert evaluate_trade(PLAN, "TEST", ACCOUNT, day_type=DAY, market_context=context
                          )["market_size_multiplier"] == SIZE["bear_long"]
    assert evaluate_trade(SHORT_PLAN, "TEST", ACCOUNT, day_type=DAY, market_context=context
                          )["market_size_multiplier"] == 1.0
