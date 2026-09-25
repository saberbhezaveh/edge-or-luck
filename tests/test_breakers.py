"""Each breaker, its tier, and the promise the tier makes.

The tier is the design, so most of these tests are about *how long* a stop
lasts rather than whether it happens: a condition that clears itself, a lock
that expires with the day, and one that waits for a person are three different
things wearing the same word.
"""
import pandas as pd
import pytest

from analysis.risk_engine import evaluate_trade
from db.database import connect, migrate
from risk import breakers, kill_switch
from risk.breakers import Trip, evaluate, gather, outcomes_today

LONG_PLAN = {"action": "LONG", "risk_plan": {"entry": 100.0, "risk_per_share": 2.0}}
ACCOUNT = {"equity": 100_000, "last_equity": 100_000, "equity_change": 0.0, "realized_pnl": 0.0}
NOON = pd.Timestamp("2026-09-24 16:00", tz="UTC")


class Broker:
    def cancel_orders(self):
        return []


@pytest.fixture
def db():
    connection = connect(":memory:")
    migrate(connection)
    yield connection
    connection.close()


def names(trips):
    return [trip.breaker for trip in trips]


# --- consecutive losses: a session lock -------------------------------------

def test_three_losses_in_a_row_locks_the_day():
    trips = evaluate(gather(outcomes_today=["stop", "stop", "stop"]))
    assert names(trips) == ["consecutive_losses"]
    assert trips[0].tier == "session"


def test_two_losses_do_not():
    assert evaluate(gather(outcomes_today=["stop", "stop", "target"])) == []


def test_losses_must_be_consecutive():
    assert evaluate(gather(outcomes_today=["stop", "target", "stop", "target", "stop"])) == []


def test_a_later_win_does_not_un_happen_the_streak():
    """A breaker that can be talked out of itself by one lucky exit is not one."""
    trips = evaluate(gather(outcomes_today=["stop", "stop", "stop", "target"]))
    assert names(trips) == ["consecutive_losses"]


def test_the_lock_expires_with_the_day():
    """Nothing to reset: the breaker reads today, and tomorrow today is empty."""
    assert evaluate(gather(outcomes_today=[])) == []


def test_only_trades_that_were_actually_taken_count(db):
    """A trade that was not taken cannot have lost money, so it cannot lock the day."""
    run = db.execute("INSERT INTO runs (kind) VALUES ('test')").lastrowid
    for index, (hypothetical, reason) in enumerate(
            [(1, "stop"), (1, "stop"), (1, "stop"), (0, "target")]):
        decision = db.execute(
            "INSERT INTO decisions (run_id, symbol, action, decided_at) "
            "VALUES (?, 'AAPL', 'LONG', '2026-09-24T13:00:00.000Z')", (run,)).lastrowid
        prediction = db.execute(
            "INSERT INTO predictions (decision_id, created_at, direction, hypothetical, "
            "reference, horizon_until, rationale) VALUES (?, '2026-09-24T13:00:00.000Z', "
            "'LONG', ?, 100, '2026-09-24T15:00:00.000Z', 'x')", (decision, hypothetical)).lastrowid
        db.execute("INSERT INTO outcomes (prediction_id, resolved_at, labeled_at, exit_reason) "
                   f"VALUES (?, '2026-09-24T14:0{index}:00.000Z', "
                   f"'2026-09-24T14:30:00.000Z', ?)", (prediction, reason))
    assert outcomes_today(db, session_date="2026-09-24") == ["target"]


# --- drawdown: the only one that needs a person -----------------------------

def _equity(*values, start="2026-09-01"):
    days = pd.date_range(start, periods=len(values), freq="D", tz="UTC")
    return dict(zip(days, values))


def test_a_monthly_drawdown_throws_the_kill_switch():
    trips = evaluate(gather(equity_history=_equity(100_000, 101_000, 99_000, 95_000, 89_000)))
    assert names(trips) == ["drawdown"] and trips[0].tier == "kill"
    assert "30-day peak" in trips[0].reason


def test_a_weekly_drawdown_also_needs_a_person():
    trips = evaluate(gather(equity_history=_equity(100_000, 100_500, 99_000, 98_000, 94_000)))
    assert names(trips) == ["drawdown"] and trips[0].tier == "kill"


def test_a_small_dip_is_not_a_drawdown():
    assert evaluate(gather(equity_history=_equity(100_000, 100_500, 99_800, 99_000, 98_500))) == []


def test_too_little_history_means_no_opinion_not_a_stop():
    """Throwing a permanent switch on an absence of evidence is the wrong caution."""
    assert evaluate(gather(equity_history=_equity(100_000, 50_000))) == []


def test_no_history_at_all_is_silent():
    assert evaluate(gather()) == []


# --- stale data: clears itself ----------------------------------------------

def test_stale_data_stops_entry_while_the_market_is_open():
    trips = evaluate(gather(at=NOON, market_open=True,
                            data_as_of=NOON - pd.Timedelta(minutes=45)))
    assert names(trips) == ["stale_data"] and trips[0].tier == "condition"


def test_old_data_with_the_market_shut_is_not_stale():
    """Every bar is old at 3 a.m. and nothing is wrong."""
    assert evaluate(gather(at=NOON, market_open=False,
                           data_as_of=NOON - pd.Timedelta(hours=18))) == []


def test_fresh_data_passes():
    assert evaluate(gather(at=NOON, market_open=True,
                           data_as_of=NOON - pd.Timedelta(minutes=3))) == []


# --- API errors: clears itself ----------------------------------------------

def test_a_burst_of_api_errors_stops_entry():
    times = [NOON - pd.Timedelta(minutes=minutes) for minutes in (1, 2, 3, 4, 5)]
    trips = evaluate(gather(at=NOON, api_error_times=times))
    assert names(trips) == ["api_errors"] and trips[0].tier == "condition"


def test_the_same_errors_spread_out_are_not_a_burst():
    times = [NOON - pd.Timedelta(minutes=minutes) for minutes in (1, 20, 40, 60, 80)]
    assert evaluate(gather(at=NOON, api_error_times=times)) == []


# --- extreme volatility: both conditions ------------------------------------

def test_a_high_percentile_at_a_high_level_stops_entry():
    trips = evaluate(gather(regime={"vix": 31.0, "vix_percentile": 97}))
    assert names(trips) == ["extreme_volatility"] and trips[0].tier == "condition"


def test_a_calm_market_at_its_own_95th_percentile_is_not_extreme():
    """Half of all 95th-percentile days had VIX under 28. Refusing to trade in a
    calm market that merely stopped being very calm is not risk control."""
    assert evaluate(gather(regime={"vix": 16.0, "vix_percentile": 97})) == []


def test_a_high_level_at_an_ordinary_percentile_is_not_extreme_either():
    assert evaluate(gather(regime={"vix": 30.0, "vix_percentile": 60})) == []


def test_no_vix_reading_says_nothing():
    assert evaluate(gather(regime={"vix": None, "vix_percentile": None})) == []


# --- enforcement and recording ----------------------------------------------

def test_every_trip_is_recorded_whatever_its_tier(db):
    trips = [Trip("stale_data", "condition", "old"), Trip("drawdown", "kill", "deep")]
    breakers.record(db, trips)
    rows = db.execute("SELECT breaker, tier, reason FROM breaker_events ORDER BY id").fetchall()
    assert [tuple(row) for row in rows] == [("stale_data", "condition", "old"),
                                            ("drawdown", "kill", "deep")]


def test_a_recorded_event_can_never_be_edited_or_erased(db):
    breakers.record(db, [Trip("stale_data", "condition", "old")])
    import sqlite3

    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        db.execute("UPDATE breaker_events SET reason = 'nicer'")
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        db.execute("DELETE FROM breaker_events")


def test_an_unknown_tier_is_refused():
    with pytest.raises(ValueError, match="tier must be one of"):
        Trip("invented", "maybe", "hmm")


def test_only_the_kill_tier_throws_the_switch(db):
    breakers.enforce([Trip("stale_data", "condition", "old"),
                      Trip("api_errors", "condition", "flaky")], connection=db, client=Broker())
    assert not kill_switch.is_engaged()
    breakers.enforce([Trip("drawdown", "kill", "equity is 12% below its 30-day peak")],
                     connection=db, client=Broker())
    assert kill_switch.is_engaged()
    assert "breaker drawdown" in kill_switch.state()["reason"]
    assert kill_switch.state()["source"] == "automatic"


def test_a_tripped_breaker_refuses_the_trade():
    trips = evaluate(gather(outcomes_today=["stop", "stop", "stop"]))
    decision = evaluate_trade(LONG_PLAN, "TEST", ACCOUNT, breaker_trips=trips)
    assert not decision["approved"] and decision["shares"] == 0
    assert "consecutive_losses" in decision["reasons"][0]


def test_no_trips_changes_nothing():
    assert evaluate_trade(LONG_PLAN, "TEST", ACCOUNT, breaker_trips=[])["approved"]


def test_a_disabled_breaker_says_nothing(monkeypatch):
    monkeypatch.setattr(breakers, "BREAKERS", {
        **breakers.BREAKERS,
        "consecutive_losses": {**breakers.BREAKERS["consecutive_losses"], "enabled": False}})
    assert evaluate(gather(outcomes_today=["stop", "stop", "stop"])) == []


def test_every_breaker_declares_a_tier_the_table_accepts(db):
    """The table's CHECK and the module's TIERS must not drift apart."""
    for tier in breakers.TIERS:
        breakers.record(db, [Trip("x", tier, "y")])
    assert db.execute("SELECT COUNT(*) FROM breaker_events").fetchone()[0] == len(breakers.TIERS)


def test_the_recording_path_writes_a_run_and_its_events(db, monkeypatch):
    """`--record` is the live path; it must not be the one nobody ever ran."""
    import risk.breakers as module

    monkeypatch.setattr(module, "evaluate", lambda evidence: [Trip("stale_data", "condition", "old")])
    monkeypatch.setattr("db.database.open_database", lambda *a, **k: db)
    monkeypatch.setattr("analysis.market_regime.load_vix",
                        lambda *a, **k: {"vix": 14.0, "vix_percentile": 2.0})
    monkeypatch.setattr("core.logging_setup.setup_logging", lambda *a, **k: None)
    monkeypatch.setattr("sys.argv", ["breakers.py", "--record"])
    module.main()
    rows = db.execute("SELECT breaker, tier, run_id FROM breaker_events").fetchall()
    assert len(rows) == 1 and rows[0]["breaker"] == "stale_data" and rows[0]["run_id"] is not None
    assert db.execute("SELECT status FROM runs").fetchone()["status"] == "finished"
