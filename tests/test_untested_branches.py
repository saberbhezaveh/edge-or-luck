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
# A short asks the broker whether the name can be borrowed today, and an
# unknown answer refuses. These tests are not about borrow, so they say it.
BORROWABLE = {"symbol": "TEST", "tradable": True, "shortable": True,
              "easy_to_borrow": True, "marginable": True}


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
                              market_context=context, asset=BORROWABLE)
    assert decision["market_size_multiplier"] == expected
    assert any(phrase in reason for reason in decision["reasons"])


def test_a_bear_market_hits_a_long_and_not_a_short():
    """The asymmetry is the point: the cut follows the direction, not the plan."""
    context = {"market_regime": "BEAR", "technology_sector_bias": "NEUTRAL"}
    assert evaluate_trade(PLAN, "TEST", ACCOUNT, day_type=DAY, market_context=context
                          )["market_size_multiplier"] == SIZE["bear_long"]
    assert evaluate_trade(SHORT_PLAN, "TEST", ACCOUNT, day_type=DAY, market_context=context,
                          asset=BORROWABLE)["market_size_multiplier"] == 1.0


def test_the_gate_decides_from_what_it_is_given_and_never_fetches(monkeypatch):
    """evaluate_trade briefly fetched the event calendar and the earnings
    estimate itself, overriding its own arguments and putting a call to SEC
    inside every risk decision. The suite stayed green because the try/except
    around it swallowed the offline guard -- the rule looked fine while doing
    something else.

    The gate takes inputs. It does not go looking for them.
    """
    import analysis.risk_engine as engine

    def forbidden(*args, **kwargs):
        raise AssertionError("the risk gate must not reach for its own inputs")

    monkeypatch.setattr(engine, "calendar_state", forbidden)
    monkeypatch.setattr(engine, "estimate_next_earnings", forbidden)
    monkeypatch.setattr(engine, "snapshot", forbidden)
    monkeypatch.setattr(engine, "equity_history", forbidden)
    monkeypatch.setattr(engine, "liquidity_reading", forbidden)
    monkeypatch.setattr(engine, "session_window", forbidden)
    monkeypatch.setattr(engine, "analyze_intraday_regime", forbidden)
    monkeypatch.setattr(engine, "trading_history", forbidden)
    monkeypatch.setattr(engine, "open_database", forbidden)
    decision = engine.evaluate_trade(PLAN, "TEST", ACCOUNT, day_type=DAY)
    assert decision["approved"]


def test_the_event_calendar_argument_is_the_one_that_is_used(tmp_path, monkeypatch):
    """A gate that re-fetches would ignore a caller handing it a stale or a
    deliberately different calendar, which is how a test can pass on inputs the
    live path never sees."""
    from datetime import date, timedelta

    import analysis.risk_engine as engine

    monkeypatch.setattr(engine, "calendar_state",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("refetched")))
    today = date.today()
    stale = {"state": "STALE", "valid_until": today - timedelta(days=1), "events": [],
             "reason": "the market-event calendar ran out yesterday"}
    decision = engine.evaluate_trade(PLAN, "TEST", ACCOUNT, day_type=DAY, event_calendar=stale)
    assert not decision["approved"] and "Event blackout" in decision["reasons"][0]
