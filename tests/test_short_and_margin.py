"""Short borrow, and the rule that replaced the pattern day trader test.

The plan asked for the short and PDT rules and noted that FINRA's recent changes
should be checked. They should have been: the day-trade count and the $25,000
pattern-day-trader minimum were **eliminated on 2026-06-04** (FINRA Rule 4210
as amended, Regulatory Notice 26-10) and replaced by intraday margin standards.
Implementing the old rule as law would have been writing a repealed statute
into a risk engine.

But firms have until 2027-10-20 to phase the new standards in and may keep
applying the old provisions meanwhile -- and what rejects an order is the
broker, not the rule book. So the old test survives here only as respect for
the broker's own flag, never as a count we assert ourselves.
"""
import math

import pytest

from analysis.risk_engine import (MARGIN, evaluate_trade, maintenance_margin, margin_shares,
                                  pdt_refusal, short_refusal)

LONG = {"action": "LONG", "risk_plan": {"entry": 100.0, "risk_per_share": 2.0}}
SHORT = {"action": "SHORT", "risk_plan": {"entry": 100.0, "risk_per_share": 2.0}}
ACCOUNT = {"equity": 100_000, "last_equity": 100_000, "equity_change": 0.0,
           "realized_pnl": 0.0, "shorting_enabled": True}
BORROWABLE = {"symbol": "TEST", "tradable": True, "shortable": True,
              "easy_to_borrow": True, "marginable": True}


def decide(plan, account=None, asset=BORROWABLE, **kwargs):
    return evaluate_trade(plan, "TEST", account or ACCOUNT, day_type="TREND_UP",
                          asset=asset, **kwargs)


# --- the borrow ---------------------------------------------------------------

def test_a_borrowable_short_is_allowed():
    assert decide(SHORT)["approved"]


def test_a_name_that_is_not_shortable_is_refused():
    decision = decide(SHORT, asset={**BORROWABLE, "shortable": False})
    assert not decision["approved"] and "not shortable" in decision["reasons"][0]


def test_shortable_but_not_borrowable_today_is_refused():
    """`shortable` is a property of the listing; `easy_to_borrow` is a property
    of this morning, and it is the one that decides."""
    decision = decide(SHORT, asset={**BORROWABLE, "easy_to_borrow": False})
    assert not decision["approved"] and "not easy to borrow today" in decision["reasons"][0]


def test_an_unknown_borrow_is_not_a_permitted_one():
    decision = decide(SHORT, asset=None)
    assert not decision["approved"] and "unknown borrow is not a permitted one" \
        in decision["reasons"][0]


def test_an_account_with_shorting_switched_off_cannot_short():
    decision = decide(SHORT, account={**ACCOUNT, "shorting_enabled": False})
    assert not decision["approved"] and "not enabled on this account" in decision["reasons"][0]


def test_none_of_this_touches_a_long():
    assert decide(LONG, asset=None)["approved"]
    assert short_refusal("TEST", "LONG", {**ACCOUNT, "shorting_enabled": False}, None) is None


# --- the rule that replaced PDT ----------------------------------------------

def test_maintenance_is_a_quarter_of_long_value_and_more_for_a_short():
    """FINRA 4210 as amended: 25% of long market value, 30% for short equity."""
    assert maintenance_margin([{"symbol": "X", "side": "long", "market_value": 50_000}]) == 12_500
    assert maintenance_margin([{"symbol": "X", "side": "short", "market_value": 50_000}]) == 15_000
    assert MARGIN["long_maintenance"] == 0.25 and MARGIN["short_maintenance"] == 0.30


def test_a_short_costs_more_margin_than_a_long_of_the_same_size():
    assert (margin_shares(100_000, 100.0, [], "SHORT")
            < margin_shares(100_000, 100.0, [], "LONG"))


def test_positions_already_held_consume_the_allowance():
    held = [{"symbol": "X", "side": "long", "market_value": 300_000}]
    assert margin_shares(100_000, 100.0, held, "LONG") < margin_shares(100_000, 100.0, [], "LONG")


def test_an_account_already_over_the_requirement_can_add_nothing():
    held = [{"symbol": "X", "side": "long", "market_value": 500_000}]     # needs $125,000
    assert margin_shares(100_000, 100.0, held, "LONG") == 0


def test_this_account_is_nowhere_near_the_limit():
    """Worth stating with a number rather than asserting the rule looks busy:
    the 50% gross exposure cap keeps required margin around an eighth of equity."""
    from analysis.risk_engine import DEFAULT_RISK_LIMITS

    gross = DEFAULT_RISK_LIMITS["max_portfolio_exposure_pct"] * ACCOUNT["equity"]
    required = maintenance_margin([{"symbol": "X", "side": "long", "market_value": gross}])
    assert required == pytest.approx(12_500) and required < ACCOUNT["equity"] / 4


# --- the repealed rule, honoured only where a broker still is ----------------

def test_nothing_fires_when_the_broker_has_not_flagged_the_account():
    assert pdt_refusal(ACCOUNT) is None


def test_a_flagged_account_above_the_old_threshold_still_trades():
    """The $100,000 paper account is why this rule cannot bind here today."""
    assert pdt_refusal({**ACCOUNT, "pattern_day_trader": True}) is None


def test_a_flagged_account_below_the_old_threshold_is_refused():
    refusal = pdt_refusal({**ACCOUNT, "pattern_day_trader": True, "equity": 10_000})
    assert refusal and "$25,000" in refusal
    assert "repealed on 2026-06-04" in refusal, "the reason must say the rule is gone"
    assert "the broker is what rejects the order" in refusal


def test_it_fires_on_the_brokers_flag_and_never_on_a_count_of_our_own():
    """Asserting a repealed rule from our own day-trade count would be as wrong
    as ignoring a broker that still enforces it."""
    busy = {**ACCOUNT, "equity": 10_000, "daytrade_count": 99, "pattern_day_trader": False}
    assert pdt_refusal(busy) is None


def test_respecting_the_broker_can_be_switched_off(monkeypatch):
    import analysis.risk_engine as engine

    monkeypatch.setattr(engine, "PDT", {**engine.PDT, "respect_broker_flag": False})
    assert engine.pdt_refusal({**ACCOUNT, "pattern_day_trader": True, "equity": 10_000}) is None


def test_the_restriction_reaches_the_decision():
    decision = decide(LONG, account={**ACCOUNT, "pattern_day_trader": True, "equity": 10_000})
    assert not decision["approved"] and "Day-trading restriction" in decision["reasons"][0]
