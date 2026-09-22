"""Every decision to trade is written with its prediction, before anything is sent."""
import sqlite3

import numpy as np
import pandas as pd
import pytest

import analysis.entry_risk as entry_risk
from analysis.entry_risk import build_entry_risk_plan
from analysis.mtf_technical import analyze_timeframes
from core.config import CONFIG
from data.market_calendar import get_calendar
from data.multi_timeframe import BAR_MINUTES, bar_completed_at
from db import journal
from db.database import connect, migrate
from db.journal import JournalError, audit, record_plan, recording
from tests.conftest import load_bars

AFTER_THE_CLOSE = pd.Timestamp("2026-07-28 20:05", tz="UTC")
INSIDE_A_SESSION = pd.Timestamp("2026-07-28 14:00", tz="UTC")


@pytest.fixture
def db():
    connection = connect(":memory:")
    migrate(connection)
    yield connection
    connection.close()


@pytest.fixture
def run(db):
    return journal.start_run(db, "test", started_at=pd.Timestamp("2026-07-28 13:00", tz="UTC"))


def long_plan(entry=100.0, stop=98.0, target_2=104.0, action="LONG", **extra):
    plan = {
        "action": action,
        "candidate_direction": "LONG" if action in ("LONG", "WAIT") else action,
        "reasons": ["All entry, alignment, and risk checks passed."],
        "execution_confirmations": {"5Min": {"momentum": True}},
        "confirmation_count": 4,
        "risk_plan": {"entry": entry, "stop_loss": stop, "target_1": (entry + target_2) / 2,
                      "target_2": target_2, "risk_per_share": abs(entry - stop), "reward_risk_target_2": 2.0},
        "mtf": {"MTF_Alignment_Score": 55.0, "confidence_score": 62.0, "alignment": "BULLISH",
                "complete_bar_timestamp": pd.Timestamp("2026-07-28 13:55", tz="UTC")},
        "signal_bar": pd.Timestamp("2026-07-28 13:55", tz="UTC"),
        "data_as_of": pd.Timestamp("2026-07-28 14:00", tz="UTC"),
    }
    plan.update(extra)
    return plan


def engine_plan():
    data = {"1D": load_bars("bars_1d_uptrend.csv"), "1H": load_bars("bars_1h_rth.csv"),
            "5Min": load_bars("bars_5min_rth.csv")}
    return build_entry_risk_plan(analyze_timeframes(data, ["1D", "1H", "5Min"]))


def count(db, table):
    return db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]


# ---------------------------------------------------------------- values

def test_timestamps_are_written_the_way_the_schema_demands():
    assert journal.utc(pd.Timestamp("2026-09-22 10:30", tz="America/New_York")) == "2026-09-22T14:30:00.000Z"
    with pytest.raises(JournalError, match="naive"):
        journal.utc(pd.Timestamp("2026-09-22 10:30"))


def test_plans_become_plain_json():
    value = {"t": pd.Timestamp("2026-09-22 14:30", tz="UTC"), "n": np.float64(1.5), "nan": float("nan"),
             "i": np.int64(3), "list": (1, np.bool_(True))}
    assert journal.jsonable(value) == {"t": "2026-09-22T14:30:00.000Z", "n": 1.5, "nan": None,
                                       "i": 3, "list": [1, True]}


def test_the_horizon_is_the_backtester_s_holding_limit_in_trading_minutes():
    bars = CONFIG["backtest"]["max_holding_bars"]
    assert journal.horizon_minutes() == bars * BAR_MINUTES[CONFIG["entry"]["level_timeframe"]]


# ---------------------------------------------------------------- recording a trade

def test_a_long_plan_is_written_with_its_prediction(db, run):
    decision_id, prediction_id = record_plan(db, run, "aapl", long_plan(), decided_at=INSIDE_A_SESSION)

    decision = db.execute("SELECT * FROM decisions WHERE id = ?", (decision_id,)).fetchone()
    prediction = db.execute("SELECT * FROM predictions WHERE id = ?", (prediction_id,)).fetchone()

    assert decision["symbol"] == "AAPL" and decision["action"] == "LONG"
    assert decision["score"] == 55.0 and decision["confidence"] == pytest.approx(0.62)
    assert decision["data_as_of"] <= decision["decided_at"]
    assert prediction["created_at"] == decision["decided_at"]             # predicted when decided
    assert prediction["direction"] == "LONG" and prediction["hypothetical"] == 0
    assert (prediction["reference"], prediction["target"], prediction["stop"]) == (100.0, 104.0, 98.0)
    expected_end = get_calendar().add_trading_minutes(INSIDE_A_SESSION, journal.horizon_minutes())
    assert prediction["horizon_until"] == journal.utc(expected_end)
    assert "entry 100.0, stop 98.0, target 104.0" in prediction["rationale"]


def test_a_short_plan_predicts_down(db, run):
    plan = long_plan(entry=100.0, stop=102.0, target_2=96.0, action="SHORT")
    _, prediction_id = record_plan(db, run, "TSLA", plan, decided_at=INSIDE_A_SESSION)
    row = db.execute("SELECT direction, target, stop FROM predictions WHERE id = ?", (prediction_id,)).fetchone()
    assert tuple(row) == ("SHORT", 96.0, 102.0)


def test_a_wait_is_recorded_without_a_trade_prediction(db, run):
    plan = long_plan(action="WAIT", risk_plan=None)
    decision_id, prediction_id = record_plan(db, run, "AAPL", plan, decided_at=INSIDE_A_SESSION)
    assert prediction_id is None
    assert db.execute("SELECT action FROM decisions WHERE id = ?", (decision_id,)).fetchone()[0] == "WAIT"


def test_the_real_engine_s_plan_can_be_recorded(db, run):
    plan = engine_plan()
    assert plan["action"] in ("LONG", "SHORT", "WAIT")
    decision_id, prediction_id = record_plan(db, run, "TEST", plan, decided_at=AFTER_THE_CLOSE)
    assert (prediction_id is not None) == (plan["action"] in ("LONG", "SHORT"))
    assert audit(db) == {}


# ---------------------------------------------------------------- never half a record

def test_a_trade_is_never_left_without_its_prediction(db, run):
    """If the prediction cannot be written, the decision is rolled back with it."""
    broken = long_plan(entry=100.0, stop=98.0, target_2=95.0)             # target below entry on a LONG
    with pytest.raises(sqlite3.IntegrityError):
        record_plan(db, run, "AAPL", broken, decided_at=INSIDE_A_SESSION)
    assert count(db, "decisions") == 0 and count(db, "predictions") == 0


def test_a_trade_without_levels_is_refused_before_anything_is_written(db, run):
    with pytest.raises(JournalError, match="without entry and stop levels"):
        record_plan(db, run, "AAPL", long_plan(risk_plan=None), decided_at=INSIDE_A_SESSION)
    assert count(db, "decisions") == 0


def test_a_decision_cannot_be_dated_before_its_data(db, run):
    early = long_plan(data_as_of=INSIDE_A_SESSION + pd.Timedelta(minutes=5))
    with pytest.raises(sqlite3.IntegrityError):
        record_plan(db, run, "AAPL", early, decided_at=INSIDE_A_SESSION)
    assert count(db, "decisions") == 0


# ---------------------------------------------------------------- then the order

def _order(db, decision_id, created_at, client_order_id="o-1"):
    return db.execute(
        "INSERT INTO orders (decision_id, client_order_id, created_at, symbol, side, order_type, time_in_force,"
        " qty, limit_price) VALUES (?, ?, ?, 'AAPL', 'buy', 'limit', 'day', 10, 100.0)",
        (decision_id, client_order_id, journal.utc(created_at)),
    ).lastrowid


def test_an_order_placed_after_the_recorded_plan_goes_through(db, run):
    decision_id, _ = record_plan(db, run, "AAPL", long_plan(), decided_at=INSIDE_A_SESSION)
    order = _order(db, decision_id, INSIDE_A_SESSION + pd.Timedelta(seconds=2))
    db.execute("INSERT INTO fills (order_id, at, qty, price) VALUES (?, ?, 10, 100.02)",
               (order, journal.utc(INSIDE_A_SESSION + pd.Timedelta(seconds=3))))
    assert audit(db) == {}


def test_an_order_dated_before_the_plan_is_refused(db, run):
    decision_id, _ = record_plan(db, run, "AAPL", long_plan(), decided_at=INSIDE_A_SESSION)
    with pytest.raises(sqlite3.IntegrityError, match="no prediction was recorded"):
        _order(db, decision_id, INSIDE_A_SESSION - pd.Timedelta(seconds=1))


def test_the_audit_catches_a_writer_that_bypasses_the_journal(db, run):
    db.execute("INSERT INTO decisions (run_id, symbol, decided_at, action) VALUES (?, 'AAPL', ?, 'LONG')",
               (run, journal.utc(INSIDE_A_SESSION)))
    assert list(audit(db)) == ["trades_without_prediction"]


# ---------------------------------------------------------------- runs

def test_a_run_is_closed_as_finished(db):
    with recording(db, "test") as run_id:
        pass
    assert db.execute("SELECT status FROM runs WHERE id = ?", (run_id,)).fetchone()[0] == "finished"


def test_a_run_that_raises_is_closed_as_failed(db):
    with pytest.raises(RuntimeError):
        with recording(db, "test") as run_id:
            raise RuntimeError("boom")
    assert db.execute("SELECT status FROM runs WHERE id = ?", (run_id,)).fetchone()[0] == "failed"


def test_the_audit_command_passes_on_a_sound_record(tmp_path, monkeypatch, db, run):
    record_plan(db, run, "AAPL", long_plan(), decided_at=INSIDE_A_SESSION)
    monkeypatch.setattr(journal, "open_database", lambda backtest=False: db)
    monkeypatch.setattr("sys.argv", ["journal.py", "--audit"])
    journal.main()                                          # raises SystemExit(1) on a broken record


def test_the_audit_command_fails_on_a_broken_record(monkeypatch, db, run):
    db.execute("INSERT INTO decisions (run_id, symbol, decided_at, action) VALUES (?, 'AAPL', ?, 'LONG')",
               (run, journal.utc(INSIDE_A_SESSION)))
    monkeypatch.setattr(journal, "open_database", lambda backtest=False: db)
    monkeypatch.setattr("sys.argv", ["journal.py", "--audit"])
    with pytest.raises(SystemExit) as exit_info:
        journal.main()
    assert exit_info.value.code == 1


# ---------------------------------------------------------------- the plan carries its time

def test_the_plan_knows_when_its_data_was_complete():
    data = {"1D": load_bars("bars_1d_uptrend.csv"), "5Min": load_bars("bars_5min_rth.csv")}
    results = analyze_timeframes(data, ["1D", "5Min"])
    plan = build_entry_risk_plan(results)
    ends = [bar_completed_at(pd.DatetimeIndex([r["complete_bar_timestamp"]]), tf)[0] for tf, r in results.items()]
    assert plan["data_as_of"] == max(ends)
    assert plan["signal_bar"] == results["5Min"]["complete_bar_timestamp"]


@pytest.mark.parametrize("levels", [None, {"entry": 100.0, "stop_loss": 100.0, "target_1": 100.0,
                                          "target_2": 100.0, "risk_per_share": 0.0, "reward_risk_target_2": 2.0}])
def test_a_trade_that_cannot_be_given_a_stop_becomes_a_wait(monkeypatch, levels):
    data = {"1D": load_bars("bars_1d_uptrend.csv"), "1H": load_bars("bars_1h_rth.csv"),
            "5Min": load_bars("bars_5min_rth.csv")}
    results = analyze_timeframes(data, ["1D", "1H", "5Min"])
    if build_entry_risk_plan(results)["action"] == "WAIT":
        pytest.skip("fixture does not produce a trade")
    monkeypatch.setattr(entry_risk, "_levels", lambda result, direction: levels)
    plan = build_entry_risk_plan(results)
    assert plan["action"] == "WAIT" and plan["risk_plan"] is None
    assert any("cannot size a trade" in reason for reason in plan["reasons"])
