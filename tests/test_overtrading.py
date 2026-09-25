"""Limits that exist because the signal is persistent, not because it is noisy.

Over 85 five-minute closes on two symbols the entry engine changed its mind
zero times: AAPL read LONG for 47 bars straight, NVDA WAIT for 38. So the
moment a position closes at a loss, the same signal that just failed is still
there, and without a pause the system re-opens the trade it was stopped out
of. These tests pin the pauses, and pin that a trade which was never taken
cannot consume any of them.
"""
import pandas as pd
import pytest

from analysis.risk_engine import OVERTRADING, evaluate_trade, overtrading_refusal
from db.database import connect, migrate
from db.reports import trading_history

NOW = pd.Timestamp("2026-09-24 17:00", tz="UTC")
PLAN = {"action": "LONG", "risk_plan": {"entry": 100.0, "risk_per_share": 2.0}}
ACCOUNT = {"equity": 100_000, "last_equity": 100_000, "equity_change": 0.0, "realized_pnl": 0.0}


def decide(history):
    return evaluate_trade(PLAN, "TEST", ACCOUNT, trade_history=history, at=NOW)


def ago(minutes):
    return NOW - pd.Timedelta(minutes=minutes)


# --- the day's count ---------------------------------------------------------

def test_the_day_has_a_ceiling():
    assert decide({"entries_today": OVERTRADING["max_trades_per_day"]})["approved"] is False
    assert decide({"entries_today": OVERTRADING["max_trades_per_day"] - 1})["approved"]


def test_the_ceiling_is_where_the_loss_limit_would_already_have_bitten():
    """Four full losses at 0.5% each exhaust the 2% daily loss limit."""
    from analysis.risk_engine import DEFAULT_RISK_LIMITS

    implied = (DEFAULT_RISK_LIMITS["max_daily_loss_pct"]
               / DEFAULT_RISK_LIMITS["risk_per_trade_pct"])
    assert OVERTRADING["max_trades_per_day"] == implied


# --- the pause after a loss --------------------------------------------------

def test_a_fresh_loss_stops_the_next_trade():
    decision = decide({"last_loss_at": ago(10)})
    assert not decision["approved"]
    assert "closed at a loss 10 minutes ago" in decision["reasons"][0]


def test_the_pause_ends():
    assert decide({"last_loss_at": ago(OVERTRADING["cooldown_minutes_after_loss"] + 1)})["approved"]


def test_the_pause_applies_to_every_symbol_not_just_the_one_that_lost():
    """Revenge is not symbol-specific, and neither is a tilt."""
    assert not evaluate_trade(PLAN, "SOMETHINGELSE", ACCOUNT,
                              trade_history={"last_loss_at": ago(5)}, at=NOW)["approved"]


# --- spacing within one name -------------------------------------------------

def test_the_same_name_cannot_be_entered_twice_in_a_row():
    decision = decide({"last_entry_at": {"TEST": ago(20)}})
    assert not decision["approved"] and "one trade, not a queue" in decision["reasons"][0]


def test_a_different_name_is_not_spaced():
    assert decide({"last_entry_at": {"OTHER": ago(20)}})["approved"]


def test_the_spacing_ends():
    minutes = OVERTRADING["min_minutes_between_entries"] + 1
    assert decide({"last_entry_at": {"TEST": ago(minutes)}})["approved"]


def test_the_symbol_is_matched_case_insensitively():
    assert not evaluate_trade(PLAN, "test", ACCOUNT,
                              trade_history={"last_entry_at": {"TEST": ago(5)}}, at=NOW)["approved"]


# --- absence of evidence refuses nothing -------------------------------------

@pytest.mark.parametrize("history", [None, {}, {"entries_today": None},
                                     {"last_loss_at": None}, {"last_entry_at": {}}])
def test_what_is_not_known_does_not_refuse(history):
    assert overtrading_refusal("TEST", history, at=NOW) is None


# --- reading it out of the record --------------------------------------------

@pytest.fixture
def db():
    connection = connect(":memory:")
    migrate(connection)
    yield connection
    connection.close()


def add(db, run, symbol, created_at, hypothetical=0, resolved=None, r_multiple=None,
        exit_reason="stop"):
    decision = db.execute(
        "INSERT INTO decisions (run_id, symbol, action, decided_at) VALUES (?, ?, 'LONG', ?)",
        (run, symbol, created_at)).lastrowid
    prediction = db.execute(
        "INSERT INTO predictions (decision_id, created_at, direction, hypothetical, reference,"
        " horizon_until, rationale) VALUES (?, ?, 'LONG', ?, 100, '2026-09-30T00:00:00.000Z', 'x')",
        (decision, created_at, hypothetical)).lastrowid
    if resolved:
        db.execute("INSERT INTO outcomes (prediction_id, labeled_at, resolved_at, exit_reason,"
                   " r_multiple) VALUES (?, ?, ?, ?, ?)",
                   (prediction, resolved, resolved, exit_reason, r_multiple))
    return prediction


def test_the_record_answers_all_three_questions(db):
    run = db.execute("INSERT INTO runs (kind) VALUES ('test')").lastrowid
    add(db, run, "AAPL", "2026-09-24T13:30:00.000Z", resolved="2026-09-24T14:30:00.000Z",
        r_multiple=-1.0)
    add(db, run, "MSFT", "2026-09-24T15:00:00.000Z")
    history = trading_history(db, at=pd.Timestamp("2026-09-24 17:00", tz="UTC"))
    assert history["entries_today"] == 2
    assert history["last_loss_at"] == "2026-09-24T14:30:00.000Z"
    assert history["last_entry_at"] == {"AAPL": "2026-09-24T13:30:00.000Z",
                                        "MSFT": "2026-09-24T15:00:00.000Z"}


def test_a_trade_that_was_never_taken_consumes_nothing(db):
    run = db.execute("INSERT INTO runs (kind) VALUES ('test')").lastrowid
    for index in range(5):
        add(db, run, "AAPL", f"2026-09-24T13:3{index}:00.000Z", hypothetical=1,
            resolved=f"2026-09-24T14:3{index}:00.000Z", r_multiple=-1.0)
    history = trading_history(db, at=pd.Timestamp("2026-09-24 17:00", tz="UTC"))
    assert history == {"entries_today": 0, "last_loss_at": None, "last_entry_at": {}}


def test_a_winning_trade_is_not_a_loss(db):
    run = db.execute("INSERT INTO runs (kind) VALUES ('test')").lastrowid
    add(db, run, "AAPL", "2026-09-24T13:30:00.000Z", resolved="2026-09-24T14:30:00.000Z",
        r_multiple=2.0, exit_reason="target")
    assert trading_history(db)["last_loss_at"] is None


def test_a_stop_with_no_r_is_still_a_loss(db):
    """The exit reason is the only evidence left when the R was never measured."""
    run = db.execute("INSERT INTO runs (kind) VALUES ('test')").lastrowid
    add(db, run, "AAPL", "2026-09-24T13:30:00.000Z", resolved="2026-09-24T14:30:00.000Z",
        r_multiple=None, exit_reason="stop")
    assert trading_history(db)["last_loss_at"] == "2026-09-24T14:30:00.000Z"


def test_yesterdays_trades_do_not_count_against_today(db):
    run = db.execute("INSERT INTO runs (kind) VALUES ('test')").lastrowid
    for index in range(4):
        add(db, run, "AAPL", f"2026-09-23T13:3{index}:00.000Z")
    history = trading_history(db, at=pd.Timestamp("2026-09-24 17:00", tz="UTC"))
    assert history["entries_today"] == 0
    assert history["last_entry_at"]["AAPL"].startswith("2026-09-23")
