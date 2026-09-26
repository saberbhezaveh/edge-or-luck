"""NVDA + AMD + SMH is one trade wearing three tickers.

Neither the per-name cap nor the per-sector cap catches that, so the rule here
caps the COMBINED RISK of a candidate and everything it piles onto. These
tests pin the three judgements that make it either useful or dangerous: what
counts as "moves with", what an unmeasured pair means, and what a hedge earns.
"""
import math

import pandas as pd
import pytest

from types import SimpleNamespace

MARKET_CONTEXT = {"market_regime": "BULL", "correlation_matrix": {"AAPL": {"AMD": 0.42}}}
OPEN_SESSION = {"phase": "CORE", "is_trading_day": True, "is_open": True,
                "minutes_since_open": 120.0, "minutes_to_close": 240.0,
                "early_close": False, "day_type": "TREND_UP"}
BROKER_ASSET = {"symbol": "AAPL", "tradable": True, "shortable": True,
                "easy_to_borrow": True, "marginable": True}

from analysis.risk_engine import (DEFAULT_RISK_LIMITS, correlated_room, evaluate_trade,
                                  pair_correlation)

PLAN = {"action": "LONG", "risk_plan": {"entry": 100.0, "risk_per_share": 2.0}}
SHORT_PLAN = {"action": "SHORT", "risk_plan": {"entry": 100.0, "risk_per_share": 2.0}}
ACCOUNT = {"equity": 100_000, "last_equity": 100_000, "equity_change": 0.0, "realized_pnl": 0.0}
CAP = DEFAULT_RISK_LIMITS["max_correlated_risk_pct"]


def held(symbol="AMD", value=9_000, side="long"):
    return [{"symbol": symbol, "side": side, "market_value": value, "sector": "UNKNOWN"}]


# Not about the day type: an unknown one halves the size by design, so it is
# named here to keep the correlation axis the only thing moving.
KNOWN_DAY = "TREND_UP"
BORROWABLE = {"symbol": "TEST", "tradable": True, "shortable": True,
              "easy_to_borrow": True, "marginable": True}


def decide(correlations, positions=None, plan=PLAN):
    return evaluate_trade(plan, "TEST", ACCOUNT, positions=positions or held(),
                          correlations=correlations, day_type=KNOWN_DAY, asset=BORROWABLE)


# --- what counts as "moves with" --------------------------------------------

def test_a_tightly_correlated_holding_shrinks_the_trade():
    full = decide({("TEST", "AMD"): 0.10})["shares"]
    tied = decide({("TEST", "AMD"): 0.90})["shares"]
    assert 0 < tied < full == 100


def test_a_loosely_correlated_holding_changes_nothing():
    decision = decide({("TEST", "AMD"): 0.30})
    assert decision["shares"] == 100 and decision["concentration"]["group"] == []


def test_a_chain_does_not_make_one_group():
    """CAT and XLK sat in one seven-name cluster with their own correlation at
    -0.07. Linked by a chain is not the same trade, so only DIRECT links count."""
    correlations = {("TEST", "MIDDLE"): 0.95, ("MIDDLE", "FAR"): 0.95, ("TEST", "FAR"): -0.07}
    decision = decide(correlations, positions=held("FAR"))
    assert decision["concentration"]["group"] == [] and decision["shares"] == 100


# --- an unmeasured pair is not an uncorrelated one --------------------------

def test_an_unmeasured_pair_counts_as_the_same_trade():
    """Assuming zero would take the most risk exactly where we see the least."""
    decision = decide({})
    assert decision["concentration"]["group"] == ["AMD"]
    assert decision["shares"] < decide({("TEST", "AMD"): 0.90})["shares"]


def test_a_pair_measured_as_empty_is_also_unmeasured():
    assert pair_correlation({"TEST": {"AMD": None}}, "TEST", "AMD") == 1.0
    assert pair_correlation({("TEST", "AMD"): float("nan")}, "TEST", "AMD") == 1.0


@pytest.mark.parametrize("shape", ["pairs", "nested", "frame"])
def test_every_matrix_shape_reads_the_same(shape):
    value = 0.83
    if shape == "pairs":
        correlations = {("TEST", "AMD"): value}
    elif shape == "nested":
        correlations = {"TEST": {"AMD": value}, "AMD": {"TEST": value}}
    else:
        correlations = pd.DataFrame([[1.0, value], [value, 1.0]],
                                    index=["TEST", "AMD"], columns=["TEST", "AMD"])
    assert pair_correlation(correlations, "TEST", "AMD") == pytest.approx(value)


# --- direction: a hedge is not a concentration ------------------------------

def test_a_short_in_a_correlated_name_is_not_piling_on():
    decision = decide({("TEST", "AMD"): 0.90}, positions=held(side="short"))
    assert decision["concentration"]["group"] == [] and decision["shares"] == 100


def test_a_hedge_still_cannot_buy_more_than_one_position():
    """It removes a restriction; it never unlocks extra size."""
    decision = decide({("TEST", "AMD"): 0.95}, positions=held(side="short"))
    assert decision["notional"] <= ACCOUNT["equity"] * DEFAULT_RISK_LIMITS["max_position_pct"]


def test_shorting_something_that_moves_with_a_short_we_hold_does_concentrate():
    decision = decide({("TEST", "AMD"): 0.90}, positions=held(side="short"), plan=SHORT_PLAN)
    assert decision["concentration"]["group"] == ["AMD"] and decision["shares"] < 100


def test_a_position_with_no_side_is_assumed_to_add():
    decision = decide({("TEST", "AMD"): 0.90}, positions=[
        {"symbol": "AMD", "market_value": 9_000}])
    assert decision["concentration"]["group"] == ["AMD"]


# --- the cap actually caps ---------------------------------------------------

def test_the_group_never_ends_up_over_the_cap():
    """The whole point, checked by recomputing the risk the trade would create."""
    weight, rho = 0.09, 0.90
    room, detail = correlated_room("TEST", "LONG", held(value=weight * 100_000),
                                   {("TEST", "AMD"): rho}, 100_000, DEFAULT_RISK_LIMITS)
    added = room / 100_000
    risk = math.sqrt(added ** 2 + weight ** 2 + 2 * rho * added * weight)
    assert risk == pytest.approx(CAP, abs=1e-9)


def test_a_group_already_at_the_cap_allows_nothing():
    decision = decide({("TEST", "AMD"): 0.95}, positions=held(value=12_000))
    assert not decision["approved"] and decision["shares"] == 0
    assert "moves with AMD" in decision["reasons"][0]
    assert "same trade again" in decision["reasons"][0]


def test_several_correlated_holdings_all_count():
    positions = [{"symbol": "AMD", "side": "long", "market_value": 5_000},
                 {"symbol": "NVDA", "side": "long", "market_value": 5_000}]
    correlations = {("TEST", "AMD"): 0.9, ("TEST", "NVDA"): 0.9, ("AMD", "NVDA"): 0.9}
    decision = decide(correlations, positions=positions)
    assert decision["concentration"]["group"] == ["AMD", "NVDA"]
    assert decision["shares"] < decide({("TEST", "AMD"): 0.9, ("TEST", "NVDA"): 0.1,
                                        ("AMD", "NVDA"): 0.1}, positions=positions)["shares"]


def test_nothing_held_leaves_the_other_limits_in_charge():
    decision = evaluate_trade(PLAN, "TEST", ACCOUNT, positions=[], correlations={},
                              day_type=KNOWN_DAY)
    assert decision["shares"] == 100          # the 10% position cap, not the 11% group cap


# --- the rule must never be silently off ------------------------------------

def test_without_measurements_the_rule_says_so_out_loud():
    decision = evaluate_trade(PLAN, "TEST", ACCOUNT, positions=held(), correlations=None,
                              day_type=KNOWN_DAY)
    assert decision["approved"] and decision["shares"] == 100
    assert any("NOT applied" in reason for reason in decision["reasons"])


def test_the_live_command_supplies_the_matrix(monkeypatch):
    """A control nobody wires in is a control that does not exist."""
    import core.logging_setup
    import analysis.risk_engine as engine
    from types import SimpleNamespace

    seen = {}

    def spy(*args, **kwargs):
        seen["correlations"] = kwargs.get("correlations")
        return {"approved": False, "shares": 0, "reasons": ["x"], "limits": DEFAULT_RISK_LIMITS,
                "day": {"total": 0, "realized": 0, "open": 0, "start_equity": 100_000},
                "concentration": {"group": [], "cap_pct": CAP}}

    monkeypatch.setattr(core.logging_setup, "setup_logging", lambda *a, **k: None)
    monkeypatch.setattr(engine, "analyze_symbol", lambda symbol: PLAN)
    monkeypatch.setattr(engine, "analyze_regime", lambda: (
        SimpleNamespace(abstain=False, confidence=0.4, summary=lambda: "regime"),
        {"market_regime": "BULL", "correlation_matrix": {"AAPL": {"AMD": 0.42}}}))
    monkeypatch.setattr(engine, "MultiTimeframeDataEngine",
                        lambda *a, **k: SimpleNamespace(fetch_bars=lambda *b, **c: None))
    monkeypatch.setattr(engine, "liquidity_reading",
                        lambda *a, **k: {"price": 100.0, "dollar_volume": 500e6, "spread": 0.02})
    monkeypatch.setattr(engine, "analyze_intraday_regime",
                        lambda *a, **k: {"day_type": "TREND_UP"})
    monkeypatch.setattr(engine, "session_window", lambda *a, **k: {"phase": "CORE", "is_trading_day": True, "is_open": True, "minutes_since_open": 120.0, "minutes_to_close": 240.0, "early_close": False, "day_type": "TREND_UP"})
    monkeypatch.setattr(engine, "snapshot", lambda: {**ACCOUNT, "positions": [], "open_orders": []})
    monkeypatch.setattr(engine, "equity_history", lambda *a, **k: {})
    monkeypatch.setattr(engine, "evaluate_trade", spy)
    monkeypatch.setattr("sys.argv", ["risk_engine.py"])
    engine.main()
    assert seen["correlations"] == {"AAPL": {"AMD": 0.42}}


def test_the_warning_is_added_to_the_reasons_never_instead_of_them():
    """An advisory that displaced the real reason would hide the answer."""
    decision = evaluate_trade(PLAN, "TEST", ACCOUNT, positions=[], correlations=None,
                              day_type=KNOWN_DAY,
                              market_context={"market_regime": "HIGH_VOLATILITY"})
    assert any("High market volatility" in reason for reason in decision["reasons"])
    assert any("NOT applied" in reason for reason in decision["reasons"])


def test_the_report_does_not_confuse_no_data_with_no_trade(monkeypatch, caplog):
    """A WAIT returns before correlation is looked at; the first report read
    that as "no measurements" on a run that had a full matrix."""
    import core.logging_setup
    import analysis.risk_engine as engine
    from types import SimpleNamespace

    monkeypatch.setattr(core.logging_setup, "setup_logging", lambda *a, **k: None)
    monkeypatch.setattr(engine, "analyze_symbol", lambda symbol: {"action": "WAIT", "risk_plan": None})
    monkeypatch.setattr(engine, "analyze_regime", lambda: (
        SimpleNamespace(abstain=False, confidence=0.4, summary=lambda: "regime"),
        {"market_regime": "BULL", "correlation_matrix": {"AAPL": {"AMD": 0.42}, "AMD": {}}}))
    monkeypatch.setattr(engine, "MultiTimeframeDataEngine",
                        lambda *a, **k: SimpleNamespace(fetch_bars=lambda *b, **c: None))
    monkeypatch.setattr(engine, "liquidity_reading",
                        lambda *a, **k: {"price": 100.0, "dollar_volume": 500e6, "spread": 0.02})
    monkeypatch.setattr(engine, "analyze_intraday_regime",
                        lambda *a, **k: {"day_type": "TREND_UP"})
    monkeypatch.setattr(engine, "session_window", lambda *a, **k: {"phase": "CORE", "is_trading_day": True, "is_open": True, "minutes_since_open": 120.0, "minutes_to_close": 240.0, "early_close": False, "day_type": "TREND_UP"})
    monkeypatch.setattr(engine, "snapshot", lambda: {**ACCOUNT, "positions": [], "open_orders": []})
    monkeypatch.setattr(engine, "equity_history", lambda *a, **k: {})
    monkeypatch.setattr("sys.argv", ["risk_engine.py"])
    with caplog.at_level("INFO"):
        engine.main()
    assert "Correlations      : 2 symbols measured" in caplog.text
    assert "not evaluated (there was no trade to size)" in caplog.text
    assert "NONE supplied" not in caplog.text


def test_the_three_states_of_the_report_are_distinct():
    """No trade to size, no measurements, and a real answer are three things."""
    no_trade = evaluate_trade({"action": "WAIT", "risk_plan": None}, "TEST", ACCOUNT)
    no_data = evaluate_trade(PLAN, "TEST", ACCOUNT, positions=held(), correlations=None,
                             day_type=KNOWN_DAY)
    answered = decide({("TEST", "AMD"): 0.90})
    assert no_trade.get("concentration") is None
    assert no_data["concentration"] == {}
    assert answered["concentration"]["group"] == ["AMD"]
