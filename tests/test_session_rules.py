"""The clock refuses some trades, and at the open it sizes rather than refuses.

Measured before it was written: over two sessions every entry signal the engine
produced was already on within two minutes of the open, because the score comes
from daily and 4H structure that does not change when the bell rings. So a ban
on the first minutes would postpone decisions, not filter bad ones. What IS
missing at the open is the day type, and a trend day and a range day punish
opposite behaviour -- so the rule is tied to "the day type is unknown", not to
the clock.
"""
import pandas as pd
import pytest

from analysis.risk_engine import SIZE, evaluate_trade
from data.market_calendar import get_calendar
from risk.session_rules import RULES, entry_refusal, flatten_due, session_window

PLAN = {"action": "LONG", "risk_plan": {"entry": 100.0, "risk_per_share": 2.0}}
ACCOUNT = {"equity": 100_000, "last_equity": 100_000, "equity_change": 0.0, "realized_pnl": 0.0}
CALENDAR = get_calendar()


def at(text, day_type="TREND_UP"):
    return session_window(pd.Timestamp(text), calendar=CALENDAR, day_type=day_type)


def decide(state, day_type="TREND_UP"):
    return evaluate_trade(PLAN, "TEST", ACCOUNT, session_state=state, day_type=day_type)


# --- outside the session -----------------------------------------------------

def test_a_weekend_is_not_a_trading_day():
    state = at("2026-09-26T15:00:00+00:00")       # Saturday
    assert state["phase"] == "CLOSED" and not state["is_trading_day"]
    assert "not open today" in entry_refusal(state)


def test_premarket_is_refused_because_the_instruments_describe_rth():
    state = at("2026-09-24T08:00:00+00:00")       # 04:00 ET
    assert not state["is_open"]
    assert "outside regular trading hours" in entry_refusal(state)
    assert decide(state)["shares"] == 0


def test_after_the_close_is_refused():
    assert not at("2026-09-24T21:00:00+00:00")["is_open"]


# --- the bell ----------------------------------------------------------------

def test_no_new_entry_inside_the_closing_window():
    state = at("2026-09-24T19:50:00+00:00")       # 15:50 ET, 10 minutes left
    assert state["phase"] == "CLOSING"
    assert "would be flattened before it could work" in entry_refusal(state)
    assert decide(state)["shares"] == 0


def test_an_entry_is_never_opened_into_its_own_forced_exit():
    """The no-entry window can never be shorter than the flatten window."""
    assert RULES["no_entry_minutes_before_close"] >= RULES["flatten_minutes_before_close"]


def test_flattening_starts_inside_its_own_window_not_the_entry_one():
    assert not flatten_due(at("2026-09-24T19:45:00+00:00"))     # 15 min left: no entry, no flatten
    assert flatten_due(at("2026-09-24T19:55:00+00:00"))         # 5 min left


def test_the_close_comes_from_the_calendar_not_from_the_number_sixteen():
    """About three days a year the bell is at 13:00, and a rule measured from
    the wrong bell would let trades through exactly on the thin days."""
    early = [day for day in CALENDAR.trading_days(pd.Timestamp("2026-01-01"),
                                                  pd.Timestamp("2026-12-31"))
             if CALENDAR.is_early_close(day)]
    assert early, "the calendar should know about early closes"
    session = CALENDAR.session(early[0])
    state = session_window(pd.Timestamp(session.close) - pd.Timedelta(minutes=5),
                           calendar=CALENDAR, day_type="TREND_UP")
    assert state["early_close"] and state["phase"] == "CLOSING"
    assert "early close" in entry_refusal(state)


# --- the open: sized, not banned ---------------------------------------------

def test_the_open_is_not_banned():
    state = at("2026-09-24T13:32:00+00:00", day_type=None)
    assert state["is_open"] and entry_refusal(state) is None


def test_an_unknown_day_type_halves_the_size():
    state = at("2026-09-24T13:32:00+00:00", day_type=None)
    decision = decide(state, day_type=None)
    assert decision["approved"]
    assert decision["market_size_multiplier"] == SIZE["unknown_day"]
    assert any("has not shown itself" in reason for reason in decision["reasons"])


def test_a_known_day_type_trades_full_size():
    decision = decide(at("2026-09-24T15:00:00+00:00"), day_type="TREND_UP")
    assert decision["market_size_multiplier"] == 1.0 and decision["shares"] == 100


def test_the_rule_follows_the_reason_not_the_clock():
    """A reading still missing at 11:00 must still size down."""
    late = at("2026-09-24T15:00:00+00:00", day_type=None)
    assert late["phase"] == "OPENING"
    assert decide(late, day_type=None)["market_size_multiplier"] == SIZE["unknown_day"]


def test_two_doubts_take_the_smaller_cut_not_their_product():
    """Every multiplier already means "half size because of X"; multiplying
    them would quietly redefine each number as a factor rather than a size."""
    decision = evaluate_trade(PLAN, "TEST", ACCOUNT, day_type=None,
                              session_state=at("2026-09-24T13:32:00+00:00", day_type=None),
                              market_context={"market_regime": "HIGH_VOLATILITY"})
    assert decision["market_size_multiplier"] == min(SIZE["high_volatility"], SIZE["unknown_day"])


# --- never silently off ------------------------------------------------------

def test_without_a_session_state_the_rule_says_so_out_loud():
    decision = evaluate_trade(PLAN, "TEST", ACCOUNT, day_type="TREND_UP")
    assert decision["approved"]
    assert any("NOT applied" in reason for reason in decision["reasons"])


def test_the_warning_does_not_displace_the_real_reason():
    decision = evaluate_trade(PLAN, "TEST", ACCOUNT, day_type="TREND_UP",
                              market_context={"market_regime": "SIDEWAYS"})
    assert any("Sideways market" in reason for reason in decision["reasons"])
    assert any("NOT applied" in reason for reason in decision["reasons"])


@pytest.mark.parametrize("state", [None, {}])
def test_no_state_refuses_nothing(state):
    assert entry_refusal(state) is None and flatten_due(state) is False


def test_a_shut_market_is_reported_before_the_plan_is_blamed():
    """The reason given must be the one that binds. A closed market refuses
    every plan, so "no qualified plan" would name a reason that was never it."""
    closed = at("2026-09-24T08:00:00+00:00")
    decision = evaluate_trade({"action": "WAIT", "risk_plan": None}, "TEST", ACCOUNT,
                              session_state=closed, day_type="TREND_UP")
    assert "The session refuses this" in decision["reasons"][0]
    assert not any("No qualified" in reason for reason in decision["reasons"])


def test_with_the_market_open_the_plan_is_blamed_again():
    decision = evaluate_trade({"action": "WAIT", "risk_plan": None}, "TEST", ACCOUNT,
                              session_state=at("2026-09-24T15:00:00+00:00"), day_type="TREND_UP")
    assert "No qualified" in decision["reasons"][0]


def test_the_report_prints_the_day_type_that_was_actually_used(monkeypatch, caplog):
    """`day` named both the intraday reading and the day's P&L, so the report
    read the wrong dictionary and printed "None" for a day type that was known
    -- while the sizing, correctly, used the real one."""
    import core.logging_setup
    import analysis.risk_engine as engine
    from types import SimpleNamespace

    monkeypatch.setattr(core.logging_setup, "setup_logging", lambda *a, **k: None)
    monkeypatch.setattr(engine, "analyze_symbol", lambda symbol: PLAN)
    monkeypatch.setattr(engine, "analyze_intraday_regime", lambda *a, **k: {"day_type": "RANGE"})
    monkeypatch.setattr(engine, "session_window", lambda *a, **k: at("2026-09-24T15:00:00+00:00"))
    monkeypatch.setattr(engine, "analyze_regime", lambda: (
        SimpleNamespace(abstain=False, confidence=0.4, summary=lambda: "regime"),
        {"market_regime": "BULL", "correlation_matrix": {}}))
    monkeypatch.setattr(engine, "snapshot", lambda: {**ACCOUNT, "positions": [], "open_orders": []})
    monkeypatch.setattr(engine, "equity_history", lambda *a, **k: {})
    monkeypatch.setattr(engine, "estimate_next_earnings", lambda *a, **k: None)
    monkeypatch.setattr(engine, "MultiTimeframeDataEngine",
                        lambda *a, **k: SimpleNamespace(fetch_bars=lambda *b, **c: None))
    monkeypatch.setattr(engine, "liquidity_reading", lambda *a, **k: {})
    monkeypatch.setattr("sys.argv", ["risk_engine.py"])
    with caplog.at_level("INFO"):
        engine.main()
    assert "Day type          : RANGE" in caplog.text
    assert "Day type          : None" not in caplog.text
