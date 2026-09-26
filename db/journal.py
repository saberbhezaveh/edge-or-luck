"""Write the system's decisions and predictions into the trading record.

    python db/journal.py --audit              check the trading database
    python db/journal.py --audit --backtest   check the backtest database

The rule this module exists for: every decision to trade is written together
with its prediction -- direction, reference price, target, stop, horizon,
confidence and rationale -- in one transaction, before anything can be sent.
The schema then refuses any order whose prediction came later, so a trade
without an earlier prediction cannot exist. `audit` proves it on any database.
"""
import argparse
import json
import logging
import math
import socket
import sys
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core import timestamps  # noqa: E402
from core.config import CONFIG  # noqa: E402
from core.signal import BrainSignal  # noqa: E402
from core.timestamps import now  # noqa: E402
from data.market_calendar import get_calendar  # noqa: E402
from data.multi_timeframe import BAR_MINUTES  # noqa: E402
from db.database import open_database  # noqa: E402
from db.provenance import capture, store  # noqa: E402

log = logging.getLogger("db.journal")

JOURNAL = CONFIG["journal"]
TRADING_ACTIONS = ("LONG", "SHORT")


class JournalError(ValueError):
    pass


# ---------------------------------------------------------------- values

def utc(value):
    """ISO-8601 UTC with milliseconds and a Z, the only form the schema accepts.

    The format itself lives in core/timestamps.py, so the journal, the brains
    and the reports cannot drift apart on what a timestamp looks like.
    """
    try:
        return timestamps.utc(value)
    except ValueError as error:
        raise JournalError(str(error)) from error


def jsonable(value):
    """Plain JSON types: timestamps as UTC strings, numpy scalars unwrapped, NaN as null."""
    if isinstance(value, dict):
        return {str(key): jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [jsonable(item) for item in value]
    if isinstance(value, (pd.Timestamp, datetime)):
        return utc(value) if pd.Timestamp(value).tzinfo else pd.Timestamp(value).isoformat()
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if value is pd.NaT:
        return None
    return value


def to_json(value):
    return json.dumps(jsonable(value), allow_nan=False, sort_keys=True)


def horizon_minutes():
    """How long a prediction runs: the backtester's holding limit, in trading minutes."""
    bars = int(CONFIG["backtest"]["max_holding_bars"])
    return bars * BAR_MINUTES[CONFIG["entry"]["level_timeframe"]]


def horizon_until(created_at, calendar=None):
    calendar = calendar or get_calendar()
    return calendar.add_trading_minutes(
        created_at, horizon_minutes(), end_at_session_close=bool(JOURNAL["end_at_session_close"])
    )


@contextmanager
def transaction(connection):
    """One atomic write: everything in the block lands, or nothing does."""
    connection.execute("BEGIN IMMEDIATE")
    try:
        yield connection
    except BaseException:
        connection.execute("ROLLBACK")
        raise
    connection.execute("COMMIT")


# ---------------------------------------------------------------- runs

def start_run(connection, kind, notes=None, started_at=None, provenance=None):
    """Open a run, recording exactly which code, config and libraries it uses.

    `provenance` defaults to the current checkout (db.provenance.capture), which
    refuses a paper or live run from uncommitted code.
    """
    from core.logging_setup import RUN_ID

    provenance = provenance if provenance is not None else capture(kind)
    with transaction(connection):
        store(connection, provenance)
        cursor = connection.execute(
            "INSERT INTO runs (kind, started_at, log_run_id, host, notes, git_commit, git_dirty, code_patch_hash,"
            " config_hash, config_path, environment) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                kind, utc(started_at or now()), RUN_ID, socket.gethostname(), notes,
                provenance.commit, int(provenance.dirty), provenance.patch_hash,
                provenance.config_hash, provenance.config_path, to_json(provenance.environment),
            ),
        )
    return cursor.lastrowid


def finish_run(connection, run_id, status="finished", finished_at=None):
    connection.execute(
        "UPDATE runs SET status = ?, finished_at = ? WHERE id = ?",
        (status, utc(finished_at or now()), run_id),
    )


@contextmanager
def recording(connection, kind, notes=None):
    """A run that is closed as finished, or as failed if the block raises."""
    run_id = start_run(connection, kind, notes)
    try:
        yield run_id
    except BaseException:
        finish_run(connection, run_id, "failed")
        raise
    finish_run(connection, run_id, "finished")


# ---------------------------------------------------------------- decisions and predictions

def _confidence(alignment):
    value = alignment.get("confidence_score")
    return None if value is None else float(value) / 100.0


def _rationale(plan, risk, prefix=None):
    parts = ([prefix] if prefix else []) + list(plan["reasons"])
    if risk:
        parts.append(
            f"entry {risk['entry']}, stop {risk['stop_loss']}, target {risk['target_2']} "
            f"(1R {risk['risk_per_share']}, R:R {risk['reward_risk_target_2']})"
        )
    return " | ".join(parts)


def _prediction_for(plan):
    """What to predict for this plan: (direction, hypothetical, levels, reference) or None.

    A trade predicts its own levels. A WAIT with a candidate direction predicts
    the trade it did not take, from the same levels it would have used. A WAIT
    with no direction at all predicts nothing about direction: it is NEUTRAL,
    measured from the last close, so the labeler can still ask what move was
    missed.
    """
    action = plan["action"]
    if action in TRADING_ACTIONS:
        risk = plan["risk_plan"]
        return action, 0, risk, float(risk["entry"])
    candidate = plan.get("candidate_direction")
    hypothetical = plan.get("hypothetical_risk_plan")
    if candidate in TRADING_ACTIONS and hypothetical:
        return candidate, 1, hypothetical, float(hypothetical["entry"])
    if plan.get("last_close"):
        return "NEUTRAL", 1, None, float(plan["last_close"])
    return None


def record_regime(connection, run_id, regime, as_of=None):
    """Store one market-context snapshot: the market row, and one row per sector.

    The daily breadth number, the VIX reading and the sector ranking all live
    in the market row's `inputs`, so "what did the world look like when this
    decision was made" is answerable from the record alone. Returns how many
    rows were written.
    """
    as_of = utc(as_of if as_of is not None else now())
    market = {key: value for key, value in regime.items() if key != "assets"}
    with transaction(connection):
        connection.execute(
            "INSERT INTO regimes (run_id, as_of, scope, key, label, score, volatility_regime, inputs)"
            " VALUES (?, ?, 'market', 'US', ?, ?, ?, ?)",
            (run_id, as_of, regime["market_regime"], regime.get("market_score"),
             regime.get("market_volatility_regime"), to_json(market)),
        )
        written = 1
        clustered = {symbol for members in regime.get("correlation_clusters") or [] for symbol in members}
        for symbol, average in (regime.get("correlation_by_symbol") or {}).items():
            connection.execute(
                "INSERT INTO regimes (run_id, as_of, scope, key, label, score, inputs)"
                " VALUES (?, ?, 'symbol', ?, ?, ?, ?)",
                (run_id, as_of, symbol, "GROUPED" if symbol in clustered else "ALONE",
                 max(-100.0, min(100.0, average * 100.0)),
                 to_json({"average_correlation": average,
                          "group": next((members for members in regime.get("correlation_clusters") or []
                                         if symbol in members), [])})),
            )
            written += 1
        for sector in regime.get("sectors") or []:
            connection.execute(
                "INSERT INTO regimes (run_id, as_of, scope, key, label, score, inputs)"
                " VALUES (?, ?, 'sector', ?, ?, ?, ?)",
                (run_id, as_of, sector["symbol"], sector["phase"],
                 max(-100.0, min(100.0, sector["ratio"] - 100.0)), to_json(sector)),
            )
            written += 1
    return written


def record_intraday_regime(connection, run_id, reading, as_of=None):
    """Store what kind of day it is, and return the row's id.

    Kept apart from `record_regime` because the two have different clocks: the
    market regime is a daily snapshot, while the shape of the day changes as the
    day goes on and is recorded with every scan. A decision points at the row
    that was true when it was made (`decisions.regime_id`), so "what kind of day
    was it?" is answerable for every intraday decision without guessing.
    """
    as_of = utc(as_of if as_of is not None else now())
    up = reading.get("intraday_up_pct")
    return connection.execute(
        "INSERT INTO regimes (run_id, as_of, scope, key, label, score, inputs)"
        " VALUES (?, ?, 'intraday', 'US', ?, ?, ?)",
        (run_id, as_of, reading.get("day_type", "UNKNOWN"),
         None if up is None else max(-100.0, min(100.0, (up - 50.0) * 2.0)),
         to_json(reading)),
    ).lastrowid


def record_signal(connection, run_id, signal, decision_id=None):
    """Store one brain's answer, exactly as the contract shaped it.

    `signal` is a core.signal.BrainSignal, which has already refused anything
    incoherent; the table then refuses anything the contract somehow let past.
    Pass `decision_id` when the signal fed a decision that is already written.
    """
    if not isinstance(signal, BrainSignal):
        raise JournalError(f"a brain signal must be a BrainSignal, got {type(signal).__name__}")
    row = signal.to_row(run_id, decision_id)
    columns = ", ".join(row)
    placeholders = ", ".join(f":{column}" for column in row)
    return connection.execute(
        f"INSERT INTO brain_signals ({columns}) VALUES ({placeholders})", row
    ).lastrowid


def record_plan(connection, run_id, symbol, plan, decided_at=None, calendar=None, regime_id=None):
    """Record one Entry & Risk plan: the decision and its prediction.

    A trade gets a real prediction; a WAIT gets a hypothetical one (see
    _prediction_for), so the trades that were not taken can be judged too.
    Both rows are written in one transaction, so a LONG or SHORT decision can
    never exist without its prediction. The prediction is timestamped with the
    decision, before any order. Returns (decision_id, prediction_id or None).
    """
    action = plan["action"]
    risk = plan.get("risk_plan")
    if action in TRADING_ACTIONS and not risk:
        raise JournalError(f"{symbol}: a {action} plan without entry and stop levels cannot be recorded")

    decided_at = pd.Timestamp(decided_at) if decided_at is not None else now()
    alignment = plan.get("mtf") or {}
    candidate = plan.get("candidate_direction")
    details = {
        "mtf": alignment,
        "execution_confirmations": plan.get("execution_confirmations", {}),
        "confirmation_count": plan.get("confirmation_count"),
        "blockers": list(plan.get("blockers", [])),
        "risk_plan": risk,
        "hypothetical_risk_plan": plan.get("hypothetical_risk_plan"),
    }
    prediction = _prediction_for(plan)

    with transaction(connection):
        decision_id = connection.execute(
            "INSERT INTO decisions (run_id, symbol, decided_at, bar_timestamp, data_as_of, action, candidate,"
            " score, confidence, setup, regime_id, reasons, details)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                run_id,
                symbol.upper(),
                utc(decided_at),
                None if plan.get("signal_bar") is None else utc(plan["signal_bar"]),
                None if plan.get("data_as_of") is None else utc(plan["data_as_of"]),
                action,
                None if candidate in (None, "NONE") else candidate,
                alignment.get("MTF_Alignment_Score"),
                _confidence(alignment),
                plan.get("setup"),
                regime_id,
                to_json(list(plan.get("reasons", []))),
                to_json(details),
            ),
        ).lastrowid

        prediction_id = None
        if prediction is not None:
            direction, hypothetical, levels, reference = prediction
            prefix = None if not hypothetical else (
                f"NOT TAKEN ({', '.join(plan.get('blockers', [])) or 'wait'})"
            )
            prediction_id = connection.execute(
                "INSERT INTO predictions (decision_id, created_at, direction, hypothetical, reference, target,"
                " stop, horizon_until, confidence, rationale) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    decision_id,
                    utc(decided_at),
                    direction,
                    hypothetical,
                    reference,
                    None if levels is None else float(levels["target_2"]),
                    None if levels is None else float(levels["stop_loss"]),
                    utc(horizon_until(decided_at, calendar)),
                    _confidence(alignment),
                    _rationale(plan, levels, prefix),
                ),
            ).lastrowid

    return decision_id, prediction_id


# ---------------------------------------------------------------- audit

AUDITS = {
    "trades_without_prediction": """
        SELECT d.id FROM decisions d
        WHERE d.action IN ('LONG', 'SHORT')
          AND NOT EXISTS (SELECT 1 FROM predictions p WHERE p.decision_id = d.id AND p.hypothetical = 0)
    """,
    "orders_without_an_earlier_prediction": """
        SELECT o.id FROM orders o
        WHERE NOT EXISTS (SELECT 1 FROM predictions p
                          WHERE p.decision_id = o.decision_id AND p.hypothetical = 0
                            AND p.created_at <= o.created_at)
    """,
    "fills_before_their_prediction": """
        SELECT f.id FROM fills f
        JOIN orders o ON o.id = f.order_id
        LEFT JOIN predictions p ON p.decision_id = o.decision_id AND p.hypothetical = 0
        WHERE p.id IS NULL OR f.at < p.created_at
    """,
    "fills_before_their_order": """
        SELECT f.id FROM fills f JOIN orders o ON o.id = f.order_id WHERE f.at < o.created_at
    """,
}


def record_vetoes(connection, decision_id, decision, at=None):
    """Every rule that refused this decision, one row each.

    A veto is ABOUT a decision, so `risk_vetoes.decision_id` is NOT NULL and
    this must be called after the decision exists. That constraint is worth
    keeping rather than relaxing: a refusal with nothing to point at cannot be
    read later, and forcing the order means every recorded veto has a decision
    whose outcome can eventually judge it.
    """
    ids = []
    for veto in decision.get("vetoes") or ():
        row = veto.row(decision_id, at)
        columns = ", ".join(row)
        placeholders = ", ".join(f":{column}" for column in row)
        ids.append(connection.execute(
            f"INSERT INTO risk_vetoes ({columns}) VALUES ({placeholders})", row).lastrowid)
    return ids


def audit(connection):
    """{check: [offending ids]} for every broken rule; empty when the record is sound."""
    problems = {}
    for name, query in AUDITS.items():
        ids = [row[0] for row in connection.execute(query)]
        if ids:
            problems[name] = ids
    return problems


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--audit", action="store_true", help="check that every trade was predicted first")
    parser.add_argument("--backtest", action="store_true", help="the backtest database")
    args = parser.parse_args()
    if not args.audit:
        parser.print_help()
        return

    connection = open_database(backtest=args.backtest)
    counts = {table: connection.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
              for table in ("runs", "decisions", "predictions", "orders", "fills")}
    log.info("Record: %s", ", ".join(f"{count} {table}" for table, count in counts.items()))
    problems = audit(connection)
    if problems:
        for name, ids in problems.items():
            log.error("%s: %d (e.g. %s)", name, len(ids), ids[:5])
        raise SystemExit(1)
    log.info("Audit passed: every trade has a prediction written before its order and its fills.")


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "journal")
