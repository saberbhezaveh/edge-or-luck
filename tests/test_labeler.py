"""Predictions get the real outcome once their horizon has passed -- and not before."""
import sqlite3

import pandas as pd
import pytest

from db import journal, labeler
from db.database import connect, migrate
from db.labeler import NotReady, judge, label_due, window
from db.provenance import Provenance
from tests.conftest import rth_index

OPEN = pd.Timestamp("2026-06-01 13:30", tz="UTC")          # 09:30 ET, a real session
STATE = Provenance(commit=None, dirty=False, patch="", files=(), config_path="config.toml", config_bytes=b"[x]\n")


def bars(rows, start=0, freq="5min", sessions=3):
    """OHLC bars on real RTH 5-minute stamps: rows of (open, high, low, close)."""
    index = rth_index(sessions, freq)[start:start + len(rows)]
    frame = pd.DataFrame(rows, columns=["open", "high", "low", "close"], index=index, dtype=float)
    frame["volume"] = 1_000.0
    return frame


def prediction(direction="LONG", reference=100.0, target=104.0, stop=98.0, created_at=OPEN, minutes=30,
               hypothetical=0, symbol="AAPL"):
    return {"id": 1, "decision_id": 1, "symbol": symbol, "direction": direction, "hypothetical": hypothetical,
            "reference": reference, "target": target, "stop": stop, "created_at": created_at,
            "horizon_until": created_at + pd.Timedelta(minutes=minutes)}


FLAT = (100.0, 100.2, 99.8, 100.0)


# ---------------------------------------------------------------- the window

def test_only_bars_inside_the_horizon_are_judged():
    frame = window(bars([FLAT] * 12), OPEN, OPEN + pd.Timedelta(minutes=30))
    assert len(frame) == 6                                  # six 5-minute bars complete within 30 minutes
    assert frame.index[0] == OPEN


def test_bars_before_the_prediction_are_not_judged():
    frame = window(bars([FLAT] * 12), OPEN + pd.Timedelta(minutes=20), OPEN + pd.Timedelta(minutes=40))
    assert frame.index[0] == OPEN + pd.Timedelta(minutes=20) and len(frame) == 4


def test_without_bars_covering_the_horizon_nothing_is_judged():
    with pytest.raises(NotReady):
        window(bars([FLAT] * 3), OPEN, OPEN + pd.Timedelta(minutes=30))
    with pytest.raises(NotReady):
        window(None, OPEN, OPEN + pd.Timedelta(minutes=30))


# ---------------------------------------------------------------- judging a trade

def test_a_long_that_reaches_its_target():
    rows = [FLAT, (100.0, 101.0, 99.9, 100.8), (100.8, 104.5, 100.5, 104.2), FLAT, FLAT, FLAT]
    outcome = judge(prediction(), bars(rows))
    assert outcome["exit_reason"] == "target" and outcome["exit_price"] == 104.0
    assert outcome["r_multiple"] == pytest.approx(2.0) and outcome["correct"] == 1
    assert outcome["return_pct"] == pytest.approx(4.0)
    assert outcome["resolved_at"] == OPEN + pd.Timedelta(minutes=15)      # when that bar closed


def test_a_long_that_is_stopped_out():
    rows = [FLAT, (100.0, 100.4, 97.5, 98.0), FLAT, FLAT, FLAT, FLAT]
    outcome = judge(prediction(), bars(rows))
    assert outcome["exit_reason"] == "stop" and outcome["exit_price"] == 98.0
    assert outcome["r_multiple"] == pytest.approx(-1.0) and outcome["correct"] == 0


def test_a_bar_that_could_be_either_is_counted_as_the_stop():
    rows = [FLAT, (100.0, 104.5, 97.5, 101.0), FLAT, FLAT, FLAT, FLAT]
    outcome = judge(prediction(), bars(rows))
    assert outcome["exit_reason"] == "stop"


def test_reaching_neither_ends_at_the_horizon():
    rows = [FLAT, FLAT, FLAT, FLAT, FLAT, (100.0, 100.3, 99.9, 100.1)]
    outcome = judge(prediction(), bars(rows))
    assert outcome["exit_reason"] == "horizon" and outcome["exit_price"] == 100.1
    assert outcome["r_multiple"] == pytest.approx(0.05) and outcome["correct"] == 1


def test_a_short_is_judged_the_mirror_way():
    rows = [FLAT, (100.0, 100.1, 95.5, 96.0), FLAT, FLAT, FLAT, FLAT]
    outcome = judge(prediction(direction="SHORT", target=96.0, stop=102.0), bars(rows))
    assert outcome["exit_reason"] == "target" and outcome["exit_price"] == 96.0
    assert outcome["r_multiple"] == pytest.approx(2.0) and outcome["correct"] == 1
    assert outcome["max_favorable_pct"] > 0 and outcome["max_adverse_pct"] <= 0


def test_a_trade_the_market_never_offered_is_not_a_trade():
    """The entry was never traded inside the horizon: there is nothing to judge."""
    rows = [(90.0, 91.0, 89.0, 90.5)] * 6
    outcome = judge(prediction(reference=100.0), bars(rows))
    assert outcome["exit_reason"] == "no_fill"
    assert outcome["exit_price"] is None and outcome["r_multiple"] is None and outcome["correct"] is None
    assert outcome["max_adverse_pct"] < 0                    # how far it went the wrong way is still recorded


def test_the_stop_is_only_watched_once_the_trade_exists():
    """A dip below the stop before the entry was ever touched is not a stop-out."""
    rows = [(97.0, 97.5, 96.0, 97.2),                        # under the stop, but never at the entry
            (97.2, 104.5, 99.5, 104.2),                      # trades through the entry and the target
            FLAT, FLAT, FLAT, FLAT]
    outcome = judge(prediction(), bars(rows))
    assert outcome["exit_reason"] == "target"


def test_a_bar_that_fills_and_could_also_stop_out_counts_as_the_stop():
    """Inside one bar the order of moves is unknowable, so the loss is assumed."""
    rows = [FLAT, (97.2, 104.5, 97.0, 104.2), FLAT, FLAT, FLAT, FLAT]
    assert judge(prediction(), bars(rows))["exit_reason"] == "stop"


def test_a_neutral_prediction_records_the_move_it_missed():
    rows = [FLAT, (100.0, 103.0, 99.0, 102.5), FLAT, FLAT, FLAT, (102.0, 102.5, 101.5, 102.0)]
    outcome = judge(prediction(direction="NEUTRAL", target=None, stop=None), bars(rows))
    assert outcome["exit_reason"] == "horizon" and outcome["r_multiple"] is None and outcome["correct"] is None
    assert outcome["max_favorable_pct"] == pytest.approx(3.0)
    assert outcome["max_adverse_pct"] == pytest.approx(-1.0)


def test_what_happens_after_the_horizon_cannot_change_the_answer():
    quiet = [FLAT] * 6
    spike = [(100.0, 140.0, 99.0, 139.0)] * 6                # a huge move, all after the horizon
    assert judge(prediction(), bars(quiet + spike)) == judge(prediction(), bars(quiet))


# ---------------------------------------------------------------- labelling the record

@pytest.fixture
def db():
    connection = connect(":memory:")
    migrate(connection)
    yield connection
    connection.close()


def record(db, direction="LONG", created_at=OPEN, minutes=30, hypothetical=1, symbol="AAPL",
           reference=100.0, target=104.0, stop=98.0):
    run = journal.start_run(db, "test", started_at=OPEN, provenance=STATE)
    decision = db.execute(
        "INSERT INTO decisions (run_id, symbol, decided_at, action) VALUES (?, ?, ?, ?)",
        (run, symbol, journal.utc(created_at), "WAIT" if hypothetical else direction)).lastrowid
    return db.execute(
        "INSERT INTO predictions (decision_id, created_at, direction, hypothetical, reference, target, stop,"
        " horizon_until, rationale) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'test')",
        (decision, journal.utc(created_at), direction, hypothetical, reference, target, stop,
         journal.utc(created_at + pd.Timedelta(minutes=minutes)))).lastrowid


def provider(frame):
    return lambda symbol, start, end: frame


def test_predictions_are_labeled_once_their_horizon_has_passed(db):
    hit = record(db)
    rows = [FLAT, (100.0, 104.5, 100.0, 104.2), FLAT, FLAT, FLAT, FLAT]
    report = label_due(db, at=OPEN + pd.Timedelta(hours=1), bars_provider=provider(bars(rows)))

    assert report["labeled"] == [hit] and report["by_reason"] == {"target": 1}
    outcome = db.execute("SELECT * FROM outcomes WHERE prediction_id = ?", (hit,)).fetchone()
    assert outcome["exit_reason"] == "target" and outcome["correct"] == 1
    assert outcome["labeled_at"] >= outcome["resolved_at"]


def test_a_prediction_whose_horizon_is_still_open_is_left_alone(db):
    record(db)
    report = label_due(db, at=OPEN + pd.Timedelta(minutes=10), bars_provider=provider(bars([FLAT] * 6)))
    assert report["due"] == 0 and report["labeled"] == []


def test_a_prediction_whose_bars_are_missing_waits(db):
    pending = record(db)
    report = label_due(db, at=OPEN + pd.Timedelta(hours=1), bars_provider=provider(bars([FLAT] * 2)))
    assert report["labeled"] == [] and report["waiting_for_data"][0][0] == pending
    assert db.execute("SELECT COUNT(*) FROM outcomes").fetchone()[0] == 0


def test_labelling_twice_changes_nothing(db):
    record(db)
    at, rows = OPEN + pd.Timedelta(hours=1), provider(bars([FLAT] * 6))
    first = label_due(db, at=at, bars_provider=rows)
    second = label_due(db, at=at, bars_provider=rows)
    assert len(first["labeled"]) == 1 and second["labeled"] == []
    assert db.execute("SELECT COUNT(*) FROM outcomes").fetchone()[0] == 1


def test_a_dry_run_writes_nothing(db):
    record(db)
    report = label_due(db, at=OPEN + pd.Timedelta(hours=1), bars_provider=provider(bars([FLAT] * 6)), dry_run=True)
    assert len(report["labeled"]) == 1
    assert db.execute("SELECT COUNT(*) FROM outcomes").fetchone()[0] == 0


def test_an_outcome_can_never_be_rewritten(db):
    hit = record(db)
    label_due(db, at=OPEN + pd.Timedelta(hours=1), bars_provider=provider(bars([FLAT] * 6)))
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        db.execute("UPDATE outcomes SET correct = 0 WHERE prediction_id = ?", (hit,))


def test_the_report_of_trades_not_taken_fills_in_once_labeled(db):
    from db.reports import not_taken, not_taken_summary

    record(db, hypothetical=1)                                            # a trade not taken
    rows = [FLAT, (100.0, 100.4, 97.5, 98.0), FLAT, FLAT, FLAT, FLAT]     # it would have been stopped out
    label_due(db, at=OPEN + pd.Timedelta(hours=1), bars_provider=provider(bars(rows)))

    frame = not_taken(db, at=OPEN + pd.Timedelta(hours=2))
    assert list(frame["status"]) == ["labeled"] and list(frame["verdict"]) == ["waiting_was_right"]
    summary = not_taken_summary(frame).set_index("blocker")
    assert summary.loc["ALL", "waiting_was_right"] == 1 and summary.loc["ALL", "right_pct"] == 100.0


def test_a_missed_winner_is_reported_as_one(db):
    from db.reports import not_taken

    record(db, hypothetical=1)
    rows = [FLAT, (100.0, 104.5, 100.0, 104.2), FLAT, FLAT, FLAT, FLAT]
    label_due(db, at=OPEN + pd.Timedelta(hours=1), bars_provider=provider(bars(rows)))
    assert list(not_taken(db, at=OPEN + pd.Timedelta(hours=2))["verdict"]) == ["missed_winner"]


def test_each_symbol_is_fetched_once(db):
    for symbol in ("AAPL", "AAPL", "MSFT"):
        record(db, symbol=symbol)
    asked = []

    def counting(symbol, start, end):
        asked.append(symbol)
        return bars([FLAT] * 6)

    label_due(db, at=OPEN + pd.Timedelta(hours=1), bars_provider=counting)
    assert sorted(asked) == ["AAPL", "MSFT"]


def test_the_command_reports_what_it_did(db, monkeypatch, caplog):
    record(db)
    monkeypatch.setattr("db.database.open_database", lambda backtest=False: db)
    monkeypatch.setattr(labeler, "market_bars", lambda symbol, start, end: bars([FLAT] * 6))
    monkeypatch.setattr("sys.argv", ["labeler.py", "--dry-run"])
    with caplog.at_level("INFO", logger="db.labeler"):
        labeler.main()
    assert "Would label 1 of 1" in caplog.text
