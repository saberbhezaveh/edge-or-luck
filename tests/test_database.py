"""The trading record: schema, migrations, and the guarantees the database enforces itself."""
import shutil
import sqlite3

import pytest

from db import database
from db.database import (
    MigrationError,
    connect,
    current_version,
    generated_schema,
    latest_version,
    migrate,
    open_database,
    tables,
)

T0 = "2026-09-22T14:30:00.000Z"
T1 = "2026-09-22T14:31:00.000Z"
T2 = "2026-09-22T14:32:00.000Z"
LATER = "2026-09-22T20:00:00.000Z"

REQUIRED_TABLES = {
    "runs", "brain_signals", "decisions", "predictions", "orders", "fills", "positions",
    "daily_pnl", "breaker_events", "risk_vetoes", "llm_calls", "regimes",            # from the plan
    "configs", "outcomes", "order_events",                           # needed by the plan's later tasks
    "code_patches",                                                  # 0002: what a dirty run changed
}
APPEND_ONLY = [
    "configs", "regimes", "decisions", "brain_signals", "predictions", "outcomes",
    "breaker_events", "risk_vetoes", "orders", "order_events", "fills", "positions", "llm_calls", "code_patches",
]


@pytest.fixture
def db():
    connection = connect(":memory:")
    migrate(connection)
    yield connection
    connection.close()


# ---------------------------------------------------------------- building rows

def add_run(db, kind="test"):
    return db.execute("INSERT INTO runs (kind, started_at) VALUES (?, ?)", (kind, T0)).lastrowid


def add_decision(db, run_id, action="LONG", decided_at=T0, **columns):
    values = {"run_id": run_id, "symbol": "AAPL", "decided_at": decided_at, "action": action,
              "data_as_of": decided_at, **columns}
    names = ", ".join(values)
    marks = ", ".join("?" * len(values))
    return db.execute(f"INSERT INTO decisions ({names}) VALUES ({marks})", tuple(values.values())).lastrowid


def add_prediction(db, decision_id, created_at=T0, hypothetical=0, direction="LONG",
                   reference=100.0, target=110.0, stop=95.0):
    return db.execute(
        "INSERT INTO predictions (decision_id, created_at, direction, hypothetical, reference, target, stop,"
        " horizon_until, confidence, rationale) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 0.6, 'test')",
        (decision_id, created_at, direction, hypothetical, reference, target, stop, LATER),
    ).lastrowid


def add_order(db, decision_id, created_at=T1, client_order_id="dec-1-entry", qty=10.0):
    return db.execute(
        "INSERT INTO orders (decision_id, client_order_id, created_at, symbol, side, order_type,"
        " time_in_force, qty, limit_price) VALUES (?, ?, ?, 'AAPL', 'buy', 'limit', 'day', ?, 100.0)",
        (decision_id, client_order_id, created_at, qty),
    ).lastrowid


def add_fill(db, order_id, qty, price=100.0, at=T2):
    return db.execute("INSERT INTO fills (order_id, at, qty, price) VALUES (?, ?, ?, ?)",
                      (order_id, at, qty, price)).lastrowid


def full_chain(db):
    """One row in every table, linked the way the system will write them."""
    config = "a" * 64
    db.execute("INSERT INTO configs (hash, content, created_at) VALUES (?, '[x]', ?)", (config, T0))
    db.execute("INSERT INTO code_patches (hash, patch, files, created_at) VALUES (?, 'diff', '[\"a.py\"]', ?)",
               ("b" * 64, T0))
    run = db.execute("INSERT INTO runs (kind, started_at, config_hash, git_dirty, code_patch_hash)"
                     " VALUES ('paper', ?, ?, 1, ?)", (T0, config, "b" * 64)).lastrowid
    regime = db.execute("INSERT INTO regimes (run_id, as_of, scope, key, label) VALUES (?, ?, 'market', 'US', 'BULL')",
                        (run, T0)).lastrowid
    decision = add_decision(db, run, regime_id=regime)
    db.execute("INSERT INTO brain_signals (run_id, decision_id, brain, version, symbol, created_at, data_as_of,"
               " direction, score, confidence) VALUES (?, ?, 'technical', '1', 'AAPL', ?, ?, 'LONG', 60, 0.7)",
               (run, decision, T0, T0))
    prediction = add_prediction(db, decision)
    order = add_order(db, decision)
    db.execute("INSERT INTO order_events (order_id, at, event) VALUES (?, ?, 'new')", (order, T1))
    add_fill(db, order, 10.0)
    db.execute("INSERT INTO outcomes (prediction_id, labeled_at, resolved_at, exit_reason, return_pct)"
               " VALUES (?, ?, ?, 'target', 10.0)", (prediction, LATER, LATER))
    db.execute("INSERT INTO risk_vetoes (decision_id, created_at, rule) VALUES (?, ?, 'max_daily_loss')", (decision, T0))
    db.execute("INSERT INTO breaker_events (run_id, at, breaker, tier, reason)"
               " VALUES (?, ?, 'stale_data', 'condition', 'the data stopped arriving')", (run, T0))
    db.execute("INSERT INTO positions (run_id, as_of, source, symbol, qty) VALUES (?, ?, 'broker', 'AAPL', 10)", (run, T2))
    db.execute("INSERT INTO llm_calls (run_id, started_at, provider, model, prompt_name, prompt_version, input)"
               " VALUES (?, ?, 'ollama', 'gemma', 'review', '1', 'x')", (run, T0))
    db.execute("INSERT INTO daily_pnl (session_date, account_mode, run_id, starting_equity, ending_equity)"
               " VALUES ('2026-09-22', 'paper', ?, 100000, 100100)", (run,))
    return {"run": run, "decision": decision, "prediction": prediction, "order": order}


# ---------------------------------------------------------------- schema and migrations

def test_a_fresh_database_gets_every_table(db):
    assert set(tables(db)) == REQUIRED_TABLES
    views = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type = 'view'")}
    assert views == {"order_status", "decision_journal", "decision_provenance",
                     "setup_performance", "risk_veto_performance"}
    assert current_version(db) == latest_version()


def test_migrating_twice_changes_nothing(db):
    before = database.schema_text(db)
    assert migrate(db) == []
    assert database.schema_text(db) == before


def test_schema_sql_is_the_schema_the_migrations_produce():
    assert database.SCHEMA_FILE.read_text() == generated_schema(), (
        "db/schema.sql is stale: run `python db/database.py --dump`"
    )


def test_a_failing_migration_leaves_the_database_untouched(tmp_path, db):
    directory = tmp_path / "migrations"
    shutil.copytree(database.MIGRATIONS_DIR, directory)
    broken = f"{latest_version() + 1:04d}_broken.sql"
    (directory / broken).write_text("CREATE TABLE half_done (id INTEGER PRIMARY KEY);\nTHIS IS NOT SQL;\n")
    with pytest.raises(MigrationError, match=f"{broken} failed and was rolled back"):
        migrate(db, directory)
    assert current_version(db) == latest_version()
    assert "half_done" not in tables(db)


def test_a_database_newer_than_the_code_is_refused(db):
    db.execute("PRAGMA user_version = 99")
    with pytest.raises(MigrationError, match="newer than this code"):
        migrate(db)


@pytest.mark.parametrize("names,message", [
    (["0001_initial.sql", "0003_skip.sql"], "without gaps"),
    (["0001_initial.sql", "2_bad.sql"], "badly named"),
])
def test_migration_files_must_be_numbered_cleanly(tmp_path, names, message):
    for name in names:
        (tmp_path / name).write_text("SELECT 1;")
    with pytest.raises(MigrationError, match=message):
        database.migrations(tmp_path)


def test_a_file_database_uses_wal_and_foreign_keys(tmp_path):
    connection = open_database(tmp_path / "trading.db")
    assert connection.execute("PRAGMA journal_mode").fetchone()[0] == "wal"
    assert connection.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    assert current_version(connection) == latest_version()


def test_backtests_have_their_own_file():
    assert database.database_path(backtest=True) != database.database_path()


# ---------------------------------------------------------------- append-only

@pytest.mark.parametrize("table", APPEND_ONLY)
def test_records_can_never_be_edited(db, table):
    full_chain(db)
    column = db.execute(f"PRAGMA table_info({table})").fetchall()[-1]["name"]
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        db.execute(f"UPDATE {table} SET {column} = {column}")


@pytest.mark.parametrize("table", APPEND_ONLY)
def test_records_can_never_be_deleted(db, table):
    full_chain(db)
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        db.execute(f"DELETE FROM {table}")


def test_a_run_may_record_how_it_ended_but_not_change_what_it_was(db):
    run = add_run(db)
    db.execute("UPDATE runs SET status = 'finished', finished_at = ? WHERE id = ?", (LATER, run))
    with pytest.raises(sqlite3.IntegrityError, match="only status"):
        db.execute("UPDATE runs SET kind = 'live' WHERE id = ?", (run,))
    with pytest.raises(sqlite3.IntegrityError, match="never deleted"):
        db.execute("DELETE FROM runs WHERE id = ?", (run,))


def test_a_finished_run_needs_an_end_time(db):
    run = add_run(db)
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("UPDATE runs SET status = 'finished' WHERE id = ?", (run,))


def test_the_daily_report_can_be_recomputed(db):
    run = add_run(db)
    db.execute("INSERT INTO daily_pnl (session_date, account_mode, run_id, starting_equity, ending_equity)"
               " VALUES ('2026-09-22', 'paper', ?, 100000, 100100)", (run,))
    db.execute("INSERT INTO daily_pnl (session_date, account_mode, run_id, starting_equity, ending_equity)"
               " VALUES ('2026-09-22', 'paper', ?, 100000, 100250)"
               " ON CONFLICT (session_date, account_mode) DO UPDATE SET ending_equity = excluded.ending_equity", (run,))
    assert db.execute("SELECT ending_equity FROM daily_pnl").fetchone()[0] == 100250


# ---------------------------------------------------------------- prediction before the trade

def test_an_order_without_a_prediction_is_refused(db):
    decision = add_decision(db, add_run(db))
    with pytest.raises(sqlite3.IntegrityError, match="no prediction was recorded"):
        add_order(db, decision)


def test_a_prediction_written_after_the_order_does_not_count(db):
    decision = add_decision(db, add_run(db))
    add_prediction(db, decision, created_at=T2)
    with pytest.raises(sqlite3.IntegrityError, match="no prediction was recorded"):
        add_order(db, decision, created_at=T1)


def test_a_hypothetical_prediction_cannot_back_a_real_order(db):
    decision = add_decision(db, add_run(db))
    add_prediction(db, decision, hypothetical=1)
    with pytest.raises(sqlite3.IntegrityError, match="no prediction was recorded"):
        add_order(db, decision)


def test_an_order_after_its_prediction_is_accepted(db):
    decision = add_decision(db, add_run(db))
    add_prediction(db, decision, created_at=T0)
    assert add_order(db, decision, created_at=T1)


@pytest.mark.parametrize("action", ["WAIT", "NO_TRADE", "ABSTAIN", "DATA_ERROR"])
def test_a_decision_not_to_trade_cannot_place_an_order(db, action):
    decision = add_decision(db, add_run(db), action=action)
    add_prediction(db, decision)
    with pytest.raises(sqlite3.IntegrityError, match="not LONG, SHORT or EXIT"):
        add_order(db, decision)


def test_one_prediction_per_decision(db):
    decision = add_decision(db, add_run(db))
    add_prediction(db, decision)
    with pytest.raises(sqlite3.IntegrityError):
        add_prediction(db, decision)


# ---------------------------------------------------------------- orders and fills

def test_the_same_client_order_id_can_never_be_sent_twice(db):
    decision = add_decision(db, add_run(db))
    add_prediction(db, decision)
    add_order(db, decision, client_order_id="dec-1-entry")
    with pytest.raises(sqlite3.IntegrityError, match="UNIQUE"):
        add_order(db, decision, client_order_id="dec-1-entry")


def test_fills_can_add_up_to_the_order_but_never_beyond(db):
    decision = add_decision(db, add_run(db))
    add_prediction(db, decision)
    order = add_order(db, decision, qty=10.0)
    add_fill(db, order, 4.0, price=100.0)
    add_fill(db, order, 6.0, price=101.0)
    with pytest.raises(sqlite3.IntegrityError, match="exceed the order quantity"):
        add_fill(db, order, 0.5)


def test_a_limit_order_needs_a_limit_price(db):
    decision = add_decision(db, add_run(db))
    add_prediction(db, decision)
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO orders (decision_id, client_order_id, created_at, symbol, side, order_type,"
                   " time_in_force, qty) VALUES (?, 'x', ?, 'AAPL', 'buy', 'limit', 'day', 1)", (decision, T1))


def test_order_status_follows_the_latest_event_and_the_fills(db):
    decision = add_decision(db, add_run(db))
    add_prediction(db, decision)
    order = add_order(db, decision, qty=10.0)
    for at, event in [(T1, "new"), ("2026-09-22T14:31:30.000Z", "partial_fill"), (T2, "fill")]:
        db.execute("INSERT INTO order_events (order_id, at, event) VALUES (?, ?, ?)", (order, at, event))
    add_fill(db, order, 4.0, price=100.0)
    add_fill(db, order, 6.0, price=101.0)

    row = db.execute("SELECT * FROM order_status WHERE order_id = ?", (order,)).fetchone()
    assert row["status"] == "fill"
    assert row["filled_qty"] == 10.0 and row["remaining_qty"] == 0.0
    assert row["avg_fill_price"] == pytest.approx(100.6)


def test_the_journal_keeps_the_trades_that_were_not_taken(db):
    run = add_run(db)
    decision = add_decision(db, run, action="WAIT")
    prediction = add_prediction(db, decision, hypothetical=1)
    db.execute("INSERT INTO outcomes (prediction_id, labeled_at, resolved_at, exit_reason, return_pct, correct)"
               " VALUES (?, ?, ?, 'stop', -5.0, 0)", (prediction, LATER, LATER))
    row = db.execute("SELECT * FROM decision_journal WHERE decision_id = ?", (decision,)).fetchone()
    assert row["action"] == "WAIT" and row["hypothetical"] == 1
    assert row["exit_reason"] == "stop" and row["return_pct"] == -5.0


# ---------------------------------------------------------------- what goes in must be well formed

@pytest.mark.parametrize("stamp", ["2026-09-22 14:30:00", "2026-09-22T14:30:00+00:00", "2026-09-22T09:30:00", "yesterday"])
def test_timestamps_must_be_utc_iso8601(db, stamp):
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO runs (kind, started_at) VALUES ('test', ?)", (stamp,))


def test_the_default_timestamp_is_valid_utc(db):
    run = db.execute("INSERT INTO runs (kind) VALUES ('test')").lastrowid
    stamp = db.execute("SELECT started_at FROM runs WHERE id = ?", (run,)).fetchone()[0]
    assert stamp.endswith("Z") and "T" in stamp


def test_json_columns_reject_invalid_json(db):
    run = add_run(db)
    with pytest.raises(sqlite3.IntegrityError):
        add_decision(db, run, reasons="not json")
    with pytest.raises(sqlite3.IntegrityError):
        add_decision(db, run, reasons='{"a": 1}')              # reasons are a list


def test_strict_tables_reject_the_wrong_type(db):
    run = add_run(db)
    with pytest.raises(sqlite3.IntegrityError):
        add_decision(db, run, score="high")


def test_a_decision_cannot_rest_on_data_from_its_future(db):
    with pytest.raises(sqlite3.IntegrityError):
        add_decision(db, add_run(db), decided_at=T0, data_as_of=T1)


def test_an_abstaining_brain_has_no_direction(db):
    run = add_run(db)
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("INSERT INTO brain_signals (run_id, brain, version, symbol, created_at, data_as_of, direction,"
                   " score, confidence, abstain) VALUES (?, 'technical', '1', 'AAPL', ?, ?, 'LONG', 50, 0.2, 1)",
                   (run, T0, T0))


@pytest.mark.parametrize("direction,target,stop", [("LONG", 90.0, 95.0), ("LONG", 110.0, 105.0),
                                                   ("SHORT", 110.0, 105.0), ("SHORT", 90.0, 95.0)])
def test_a_prediction_s_target_and_stop_sit_on_the_right_sides(db, direction, target, stop):
    decision = add_decision(db, add_run(db))
    with pytest.raises(sqlite3.IntegrityError):
        add_prediction(db, decision, direction=direction, reference=100.0, target=target, stop=stop)


@pytest.mark.parametrize("column,value", [("score", 150.0), ("confidence", 1.5), ("action", "BUY"), ("symbol", "aapl")])
def test_values_outside_their_range_are_refused(db, column, value):
    with pytest.raises(sqlite3.IntegrityError):
        add_decision(db, add_run(db), **{column: value})


def test_references_must_point_at_real_rows(db):
    with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
        add_decision(db, run_id=12345)
