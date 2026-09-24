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
    monkeypatch.setattr(entry_risk, "setup_levels", lambda result, direction, setup=None: levels)
    plan = build_entry_risk_plan(results)
    assert plan["action"] == "WAIT" and plan["risk_plan"] is None
    assert any("cannot size a trade" in reason for reason in plan["reasons"])


# ---------------------------------------------------------------- the trades not taken

def wait_plan(candidate="LONG", blockers=("low_confidence",), hypothetical=True, last_close=100.5):
    plan = long_plan(action="WAIT", risk_plan=None)
    plan["candidate_direction"] = candidate or "NONE"
    plan["blockers"] = list(blockers)
    plan["reasons"] = [f"blocked by {code}" for code in blockers]
    plan["last_close"] = last_close
    if hypothetical and candidate == "LONG":
        plan["hypothetical_risk_plan"] = {"entry": 100.0, "stop_loss": 98.0, "target_1": 102.0, "target_2": 104.0,
                                          "risk_per_share": 2.0, "reward_risk_target_2": 2.0}
    elif hypothetical and candidate == "SHORT":
        plan["hypothetical_risk_plan"] = {"entry": 100.0, "stop_loss": 102.0, "target_1": 98.0, "target_2": 96.0,
                                          "risk_per_share": 2.0, "reward_risk_target_2": 2.0}
    else:
        plan["hypothetical_risk_plan"] = None
    return plan


def test_a_wait_with_a_candidate_records_the_trade_it_did_not_take(db, run):
    _, prediction_id = record_plan(db, run, "AAPL", wait_plan(), decided_at=INSIDE_A_SESSION)
    row = db.execute("SELECT * FROM predictions WHERE id = ?", (prediction_id,)).fetchone()
    assert row["hypothetical"] == 1 and row["direction"] == "LONG"
    assert (row["reference"], row["target"], row["stop"]) == (100.0, 104.0, 98.0)
    assert row["rationale"].startswith("NOT TAKEN (low_confidence)")


def test_a_wait_without_a_direction_is_a_neutral_marker_from_the_last_close(db, run):
    plan = wait_plan(candidate=None, blockers=("no_direction",), hypothetical=False, last_close=100.5)
    _, prediction_id = record_plan(db, run, "AAPL", plan, decided_at=INSIDE_A_SESSION)
    row = db.execute("SELECT * FROM predictions WHERE id = ?", (prediction_id,)).fetchone()
    assert row["hypothetical"] == 1 and row["direction"] == "NEUTRAL"
    assert row["reference"] == 100.5 and row["target"] is None and row["stop"] is None


def test_a_wait_with_nothing_to_measure_from_is_recorded_alone(db, run):
    plan = wait_plan(candidate=None, blockers=("no_direction",), hypothetical=False, last_close=None)
    _, prediction_id = record_plan(db, run, "AAPL", plan, decided_at=INSIDE_A_SESSION)
    assert prediction_id is None and count(db, "decisions") == 1


def test_the_blockers_are_stored_with_the_decision(db, run):
    decision_id, _ = record_plan(db, run, "AAPL", wait_plan(blockers=("low_confidence", "high_conflict")),
                                 decided_at=INSIDE_A_SESSION)
    stored = db.execute("SELECT json_extract(details, '$.blockers') FROM decisions WHERE id = ?",
                        (decision_id,)).fetchone()[0]
    assert stored == '["low_confidence","high_conflict"]'


def test_a_trade_not_taken_can_never_back_an_order(db, run):
    decision_id, _ = record_plan(db, run, "AAPL", wait_plan(), decided_at=INSIDE_A_SESSION)
    with pytest.raises(sqlite3.IntegrityError):
        _order(db, decision_id, INSIDE_A_SESSION + pd.Timedelta(seconds=2))


def test_the_engine_gives_every_wait_what_the_journal_needs(monkeypatch):
    """A real WAIT from the engine carries its blockers, its close, and -- with a
    candidate direction -- the levels it would have traded."""
    data = {"1D": load_bars("bars_1d_uptrend.csv"), "1H": load_bars("bars_1h_rth.csv"),
            "5Min": load_bars("bars_5min_rth.csv")}
    results = analyze_timeframes(data, ["1D", "1H", "5Min"])
    monkeypatch.setattr(entry_risk, "ENTRY", {**entry_risk.ENTRY, "min_confirmations": 99})   # force a WAIT
    plan = build_entry_risk_plan(results)
    assert plan["action"] == "WAIT" and plan["risk_plan"] is None
    assert "few_confirmations" in plan["blockers"]
    assert plan["candidate_direction"] in ("LONG", "SHORT")
    hypothetical = plan["hypothetical_risk_plan"]
    assert hypothetical and hypothetical["risk_per_share"] > 0
    assert plan["last_close"] > 0


def test_a_trade_plan_is_unchanged_by_the_hypothetical_levels():
    data = {"1D": load_bars("bars_1d_uptrend.csv"), "1H": load_bars("bars_1h_rth.csv"),
            "5Min": load_bars("bars_5min_rth.csv")}
    plan = build_entry_risk_plan(analyze_timeframes(data, ["1D", "1H", "5Min"]))
    if plan["action"] == "WAIT":
        pytest.skip("fixture does not produce a trade")
    assert plan["risk_plan"] and plan["hypothetical_risk_plan"] is None and plan["blockers"] == []


# ---------------------------------------------------------------- the report

def _label(db, prediction_id, exit_reason, r_multiple):
    db.execute("INSERT INTO outcomes (prediction_id, labeled_at, resolved_at, exit_reason, r_multiple, return_pct)"
               " VALUES (?, ?, ?, ?, ?, ?)",
               (prediction_id, journal.utc(INSIDE_A_SESSION + pd.Timedelta(hours=3)),
                journal.utc(INSIDE_A_SESSION + pd.Timedelta(hours=2)), exit_reason, r_multiple, r_multiple * 2.0))


def test_the_report_of_trades_not_taken(db, run):
    from db.reports import not_taken, not_taken_summary

    at = INSIDE_A_SESSION
    _, lost = record_plan(db, run, "AAPL", wait_plan(blockers=("low_confidence",)), decided_at=at)
    _, won = record_plan(db, run, "MSFT", wait_plan(candidate="SHORT", blockers=("low_confidence", "high_conflict")),
                         decided_at=at + pd.Timedelta(minutes=5))
    record_plan(db, run, "NVDA", wait_plan(blockers=("few_confirmations",)), decided_at=at + pd.Timedelta(minutes=10))
    record_plan(db, run, "TSLA", wait_plan(candidate=None, blockers=("no_direction",), hypothetical=False),
                decided_at=at + pd.Timedelta(minutes=15))
    record_plan(db, run, "SPY", long_plan(), decided_at=at + pd.Timedelta(minutes=20))       # a trade: excluded
    _label(db, lost, "stop", -1.0)
    _label(db, won, "target", 2.0)

    frame = not_taken(db, at=at + pd.Timedelta(hours=1))
    assert list(frame["symbol"]) == ["AAPL", "MSFT", "NVDA", "TSLA"]
    assert list(frame["status"]) == ["labeled", "labeled", "open", "open"]
    assert list(frame["verdict"].fillna("-")) == ["waiting_was_right", "missed_winner", "-", "-"]

    later = not_taken(db, at=at + pd.Timedelta(days=3))                  # horizons have passed, no labels yet
    assert list(later["status"]) == ["labeled", "labeled", "awaiting_label", "awaiting_label"]

    summary = not_taken_summary(frame).set_index("blocker")
    assert summary.loc["ALL", "not_taken"] == 4 and summary.loc["ALL", "with_direction"] == 3
    assert summary.loc["ALL", "labeled"] == 2 and summary.loc["ALL", "right_pct"] == 50.0
    assert summary.loc["low_confidence", "not_taken"] == 2                # counted under each of its rules
    assert summary.loc["low_confidence", "waiting_was_right"] == 1
    assert summary.loc["low_confidence", "missed_winner"] == 1
    assert summary.loc["high_conflict", "missed_winner"] == 1
    assert summary.loc["no_direction", "with_direction"] == 0
    assert summary.loc["low_confidence", "avg_r_not_taken"] == 0.5


def test_the_report_can_be_limited_to_a_period(db, run):
    from db.reports import not_taken

    for symbol, moment in (("AAPL", "2026-07-27 14:00"), ("MSFT", "2026-07-28 14:00")):
        moment = pd.Timestamp(moment, tz="UTC")
        record_plan(db, run, symbol, {**wait_plan(), "data_as_of": moment}, decided_at=moment)
    assert list(not_taken(db, since="2026-07-28")["symbol"]) == ["MSFT"]
    assert list(not_taken(db, until="2026-07-28")["symbol"]) == ["AAPL"]


def test_the_report_on_an_empty_record(db):
    from db.reports import not_taken, not_taken_summary

    frame = not_taken(db)
    assert frame.empty and not_taken_summary(frame).empty


def test_the_report_command_writes_a_csv(tmp_path, monkeypatch, db, run):
    import db.reports as reports

    record_plan(db, run, "AAPL", wait_plan(blockers=("low_confidence", "high_conflict")), decided_at=INSIDE_A_SESSION)
    out = tmp_path / "not_taken.csv"
    monkeypatch.setattr(reports, "open_database", lambda backtest=False: db)
    monkeypatch.setattr("sys.argv", ["reports.py", "not-taken", "--csv", str(out)])
    reports.main()
    written = pd.read_csv(out)
    assert list(written["symbol"]) == ["AAPL"]
    assert written.loc[0, "blockers"] == "low_confidence,high_conflict"
