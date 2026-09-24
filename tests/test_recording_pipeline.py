"""The signal logger and the backtester write to the record; the CSV is only a report."""
import csv

import pandas as pd
import pytest

import analysis.backtester as backtester
import analysis.signal_logger as signal_logger
from db import journal
from db.database import connect, migrate
from db.journal import audit
from db.provenance import Provenance

AT = pd.Timestamp("2026-07-28 14:00", tz="UTC")
STATE = Provenance(commit=None, dirty=False, patch="", files=(), config_path="config.toml", config_bytes=b"[x]\n")


@pytest.fixture
def db():
    connection = connect(":memory:")
    migrate(connection)
    yield connection
    connection.close()


@pytest.fixture
def run(db):
    return journal.start_run(db, "test", started_at=AT, provenance=STATE)


def alignment(score=55.0, confidence_score=62.0, bias="BULLISH"):
    """A complete MTF alignment, the shape build_mtf_alignment really returns."""
    return {
        "MTF_Alignment_Score": score, "confidence_score": confidence_score, "confidence": "MODERATE",
        "alignment": f"MODERATE {bias} ALIGNMENT", "agreement": 0.78, "conflict_ratio": 0.0,
        "volume_confirmation": 0.5, "weight_used": 1.0, "conflict_level": "LOW",
        "pullback_risk": "LOW", "reversal_risk": "LOW",
        "HTF_Bias": bias, "HTF_Bias_Score": score, "Intermediate_Bias": bias,
        "Intermediate_Bias_Score": score, "Execution_Bias": bias, "Execution_Bias_Score": score,
        "timeframes": {"5Min": {"bias": bias, "bias_score": score, "volume_confirmation": 0.5,
                                "complete_bar_timestamp": AT - pd.Timedelta(minutes=5)}},
    }


def plan(action="LONG", entry=100.0, stop=None, target=None):
    short = action == "SHORT"
    stop = stop if stop is not None else (entry + 2.0 if short else entry - 2.0)
    target = target if target is not None else (entry - 4.0 if short else entry + 4.0)
    return {
        "action": action, "candidate_direction": action if action != "WAIT" else "LONG",
        "reasons": ["All entry, alignment, and risk checks passed."],
        "execution_confirmations": {}, "confirmation_count": 4, "blockers": [],
        "risk_plan": None if action == "WAIT" else {
            "entry": entry, "stop_loss": stop, "target_1": (entry + target) / 2, "target_2": target,
            "risk_per_share": abs(entry - stop), "reward_risk_target_2": 2.0},
        "hypothetical_risk_plan": None, "last_close": entry,
        "mtf": alignment(),
        "signal_bar": AT - pd.Timedelta(minutes=5), "data_as_of": AT,
    }


# ---------------------------------------------------------------- the signal logger

def test_a_logged_signal_is_in_the_record_and_in_the_csv(db, run, tmp_path):
    csv_path = tmp_path / "signals.csv"
    decision_id, prediction_id, written = signal_logger.record_and_log(db, run, "aapl", plan(), csv_path)

    row = db.execute("SELECT symbol, action FROM decisions WHERE id = ?", (decision_id,)).fetchone()
    assert tuple(row) == ("AAPL", "LONG")
    assert db.execute("SELECT hypothetical FROM predictions WHERE id = ?", (prediction_id,)).fetchone()[0] == 0

    with open(written, newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 1 and rows[0]["symbol"] == "AAPL" and rows[0]["action"] == "LONG"


def test_a_wait_is_recorded_too(db, run, tmp_path):
    decision_id, prediction_id, _ = signal_logger.record_and_log(db, run, "AAPL", plan("WAIT"), tmp_path / "s.csv")
    assert db.execute("SELECT action FROM decisions WHERE id = ?", (decision_id,)).fetchone()[0] == "WAIT"
    assert db.execute("SELECT hypothetical FROM predictions WHERE id = ?", (prediction_id,)).fetchone()[0] == 1


def test_the_signal_logger_records_a_scan_run_in_the_trading_database(db, monkeypatch, tmp_path):
    opened = {}

    def fake_open(backtest=False):
        opened["backtest"] = backtest
        return db

    monkeypatch.setattr(signal_logger, "open_database", fake_open)
    monkeypatch.setattr(signal_logger, "analyze_symbol", lambda symbol: plan())
    monkeypatch.setattr(signal_logger, "analyze_intraday_regime",
                        lambda *args, **kwargs: {"day_type": "RANGE", "day_reason": "test",
                                                 "intraday_up_pct": 50.0})
    monkeypatch.setattr(signal_logger, "DEFAULT_LOG_PATH", tmp_path / "signals.csv")
    signal_logger.main()

    assert opened == {"backtest": False}
    run = db.execute("SELECT kind, status FROM runs ORDER BY id DESC LIMIT 1").fetchone()
    assert tuple(run) == ("scan", "finished")
    assert db.execute("SELECT COUNT(*) FROM decisions").fetchone()[0] == 1
    assert audit(db) == {}


# ---------------------------------------------------------------- the backtester

def simulated(number=0, direction="LONG", entry=100.0):
    return {
        "entry_timestamp": AT + pd.Timedelta(minutes=5 * number), "exit_timestamp": AT + pd.Timedelta(hours=1),
        "direction": direction, "signal_entry": entry, "entry": entry * 1.0001, "stop_loss": 98.0,
        "target_2": 104.0 if direction == "LONG" else 96.0, "exit": 104.0, "outcome": "TARGET_2",
        "r_multiple": 2.0, "plan": plan(direction, entry=entry),
    }


def report(trades):
    return {"symbol": "AAPL", "lookback_days": 10, "trades": trades,
            "metrics": {"trades": len(trades), "win_rate_pct": 100.0, "total_gross_pnl_per_share": 4.0,
                        "estimated_costs_per_share": 0.1, "total_net_pnl_per_share": 3.9,
                        "average_r_multiple": 2.0, "max_drawdown_per_share": 0.0}}


def test_a_simulated_trade_becomes_a_decision_prediction_order_and_fill(db):
    run_id, recorded = backtester.record_backtest(db, report([simulated()]))

    assert len(recorded) == 1
    assert db.execute("SELECT kind FROM runs WHERE id = ?", (run_id,)).fetchone()[0] == "backtest"
    order = db.execute("SELECT * FROM orders WHERE id = ?", (recorded[0]["order_id"],)).fetchone()
    assert order["client_order_id"] == f"bt-{run_id}-0" and order["side"] == "buy"
    status = db.execute("SELECT * FROM order_status WHERE order_id = ?", (order["id"],)).fetchone()
    assert status["status"] == "fill" and status["filled_qty"] == 1.0
    assert audit(db) == {}


def test_a_short_is_recorded_as_a_sell(db):
    _, recorded = backtester.record_backtest(db, report([simulated(direction="SHORT")]))
    assert db.execute("SELECT side FROM orders WHERE id = ?", (recorded[0]["order_id"],)).fetchone()[0] == "sell"


def test_every_simulated_trade_gets_its_own_order_id(db):
    _, recorded = backtester.record_backtest(db, report([simulated(0), simulated(1), simulated(2)]))
    ids = [row[0] for row in db.execute("SELECT client_order_id FROM orders")]
    assert len(recorded) == 3 and len(set(ids)) == 3


def test_two_backtest_runs_do_not_collide(db):
    backtester.record_backtest(db, report([simulated(0)]))
    backtester.record_backtest(db, report([simulated(0)]))
    assert db.execute("SELECT COUNT(DISTINCT client_order_id) FROM orders").fetchone()[0] == 2


def test_a_backtest_never_writes_into_the_trading_record(db, monkeypatch, tmp_path):
    opened = {}

    def fake_open(backtest=False):
        opened["backtest"] = backtest
        return db

    monkeypatch.setattr("db.database.open_database", fake_open)
    monkeypatch.setattr(backtester, "run_backtest", lambda symbol: report([simulated()]))
    monkeypatch.setattr(backtester, "DEFAULT_OUTPUT_DIR", tmp_path)
    backtester.main()

    assert opened == {"backtest": True}
    assert db.execute("SELECT status FROM runs ORDER BY id DESC LIMIT 1").fetchone()[0] == "finished"
    assert len(list(tmp_path.glob("*.csv"))) == 1                 # the CSV is still produced


def test_the_labeler_can_judge_what_the_backtester_recorded(db):
    from db.labeler import label_due

    backtester.record_backtest(db, report([simulated()]))
    rows = [(100.0, 100.2, 99.8, 100.0), (100.0, 104.5, 100.0, 104.2)] + [(100.0, 100.2, 99.8, 100.0)] * 30
    index = pd.date_range(AT, periods=len(rows), freq="5min", tz="UTC")
    frame = pd.DataFrame(rows, columns=["open", "high", "low", "close"], index=index, dtype=float)
    frame["volume"] = 1_000.0
    result = label_due(db, at=AT + pd.Timedelta(days=1), bars_provider=lambda s, a, b: frame)
    assert len(result["labeled"]) == 1 and result["by_reason"] == {"target": 1}
