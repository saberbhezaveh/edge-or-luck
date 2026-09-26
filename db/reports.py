"""Reports on the trading record.

    python db/reports.py not-taken                     the trades the system chose not to take
    python db/reports.py not-taken --since 2026-09-01  from a date on
    python db/reports.py not-taken --csv out.csv       and write every row to a CSV
    python db/reports.py not-taken --backtest          the backtest database

"Not taken" is every WAIT / NO_TRADE / ABSTAIN decision together with the
hypothetical prediction the journal wrote for it: the trade the candidate
direction would have been, or, with no direction at all, a NEUTRAL marker from
the last close. Once the outcome labeler has attached a result, the report can
say which rules keep blocking trades and whether they were right to.
"""
import argparse
import json
import logging
import sys
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from db.database import open_database  # noqa: E402
from db.journal import now, utc  # noqa: E402

log = logging.getLogger("db.reports")

NOT_TAKEN_ACTIONS = ("WAIT", "NO_TRADE", "ABSTAIN")

NOT_TAKEN_SQL = """
SELECT
    d.id                                  AS decision_id,
    d.run_id,
    d.decided_at,
    d.symbol,
    d.action,
    d.candidate,
    d.score,
    d.confidence,
    json_extract(d.details, '$.blockers') AS blockers,
    d.reasons,
    p.id                                  AS prediction_id,
    p.direction                           AS hypothetical_direction,
    p.reference,
    p.target,
    p.stop,
    p.horizon_until,
    o.exit_reason,
    o.exit_price,
    o.return_pct,
    o.r_multiple,
    o.max_favorable_pct,
    o.max_adverse_pct,
    o.correct
FROM decisions d
LEFT JOIN predictions p ON p.decision_id = d.id AND p.hypothetical = 1
LEFT JOIN outcomes o ON o.prediction_id = p.id
WHERE d.action IN ('WAIT', 'NO_TRADE', 'ABSTAIN')
  AND (:since IS NULL OR d.decided_at >= :since)
  AND (:until IS NULL OR d.decided_at < :until)
ORDER BY d.decided_at, d.id
"""

COLUMNS = [
    "decision_id", "run_id", "decided_at", "symbol", "action", "candidate", "score", "confidence",
    "blockers", "reasons", "prediction_id", "hypothetical_direction", "reference", "target", "stop",
    "horizon_until", "exit_reason", "exit_price", "return_pct", "r_multiple", "max_favorable_pct",
    "max_adverse_pct", "correct", "status", "verdict",
]


def _status(row, at):
    if pd.isna(row["prediction_id"]):
        return "no_prediction"
    if not pd.isna(row["exit_reason"]):
        return "labeled"
    return "open" if row["horizon_until"] > at else "awaiting_label"


def _verdict(row):
    """For a labeled directional trade not taken: was waiting right?"""
    if row["status"] != "labeled" or row["hypothetical_direction"] not in ("LONG", "SHORT"):
        return None
    if row["exit_reason"] == "target" or (not pd.isna(row["r_multiple"]) and row["r_multiple"] > 0):
        return "missed_winner"
    return "waiting_was_right"


def _bound(value):
    """A date or time as the schema's UTC text; a plain date means midnight UTC."""
    if value is None:
        return None
    stamp = pd.Timestamp(value)
    return utc(stamp if stamp.tzinfo is not None else stamp.tz_localize("UTC"))


def not_taken(connection, since=None, until=None, at=None):
    """Every trade not taken, one row each, with its hypothetical and any outcome."""
    at = utc(at if at is not None else now())
    params = {"since": _bound(since), "until": _bound(until)}
    rows = [dict(row) for row in connection.execute(NOT_TAKEN_SQL, params)]
    frame = pd.DataFrame(rows, columns=COLUMNS[:-2])
    if frame.empty:
        return pd.DataFrame(columns=COLUMNS)
    frame["blockers"] = frame["blockers"].map(lambda text: json.loads(text) if text else [])
    frame["reasons"] = frame["reasons"].map(lambda text: json.loads(text) if text else [])
    frame["status"] = frame.apply(_status, axis=1, at=at)
    frame["verdict"] = frame.apply(_verdict, axis=1)
    return frame[COLUMNS]


def not_taken_summary(frame):
    """Per blocking rule: how often it blocked, and how its blocked trades turned out.

    A decision blocked by several rules counts under each of them; the ALL row
    counts every decision once.
    """
    columns = ["blocker", "not_taken", "with_direction", "labeled", "waiting_was_right",
               "missed_winner", "right_pct", "avg_r_not_taken"]
    if frame.empty:
        return pd.DataFrame(columns=columns)

    exploded = frame.assign(blocker=frame["blockers"].map(lambda b: b or ["unspecified"])).explode("blocker")
    everything = frame.assign(blocker="ALL")

    def summarise(group):
        directional = group[group["hypothetical_direction"].isin(["LONG", "SHORT"])]
        judged = directional[directional["verdict"].notna()]
        right = int((judged["verdict"] == "waiting_was_right").sum())
        return pd.Series({
            "not_taken": len(group),
            "with_direction": len(directional),
            "labeled": len(judged),
            "waiting_was_right": right,
            "missed_winner": int((judged["verdict"] == "missed_winner").sum()),
            "right_pct": round(100.0 * right / len(judged), 1) if len(judged) else None,
            "avg_r_not_taken": round(float(judged["r_multiple"].mean()), 2) if judged["r_multiple"].notna().any() else None,
        })

    parts = [summarise(group).rename(name) for name, group in exploded.groupby("blocker", sort=True)]
    parts.append(summarise(everything).rename("ALL"))
    summary = pd.DataFrame(parts)
    summary.index.name = "blocker"
    counts = ["not_taken", "with_direction", "labeled", "waiting_was_right", "missed_winner"]
    summary[counts] = summary[counts].astype(int)
    return summary.reset_index()[columns]


def veto_summary(connection):
    """Per rule: how often it refused, and how the refused trades turned out.

    The answer to "how often and why did Risk stop the AI". Two columns matter most
    and they pull in opposite directions: a rule that never appears has never
    fired, and a rule whose blocked trades would mostly have reached their
    target is a rule to argue with rather than to trust.
    """
    frame = pd.DataFrame([dict(row) for row in connection.execute(
        "SELECT * FROM risk_veto_performance ORDER BY vetoes DESC, rule")])
    if frame.empty:
        return pd.DataFrame(columns=["rule", "vetoes", "decisions", "first_seen", "last_seen",
                                     "blocked_would_have_hit_target",
                                     "blocked_would_have_stopped", "avg_r_of_blocked"])
    return frame


def never_fired(connection, rules):
    """Which rules have never refused anything. Not proof they are wrong --
    proof that nothing has tested them against the market."""
    fired = {row[0] for row in connection.execute("SELECT DISTINCT rule FROM risk_vetoes")}
    return sorted(set(rules) - fired)


def trading_history(connection, at=None):
    """What the overtrading limits need to know, read from the record itself.

    Hypothetical predictions are excluded throughout: a trade that was not
    taken did not use up the day's count, cannot have lost money, and did not
    enter a symbol. Only what actually happened restrains what happens next.

    A loss is a negative R where one was measured, and a stop-out where it was
    not -- an exit reason is the only evidence left when the R is missing.
    """
    from core.timestamps import now, utc

    day = utc(at or now())[:10]
    taken = ("SELECT d.symbol AS symbol, p.created_at AS created_at, p.id AS id "
             "FROM predictions p JOIN decisions d ON d.id = p.decision_id "
             "WHERE p.hypothetical = 0")
    entries_today = connection.execute(
        f"SELECT COUNT(*) FROM ({taken}) WHERE substr(created_at, 1, 10) = ?", (day,)
    ).fetchone()[0]
    last_loss = connection.execute(
        f"SELECT MAX(o.resolved_at) FROM outcomes o JOIN ({taken}) t ON t.id = o.prediction_id "
        "WHERE (o.r_multiple IS NOT NULL AND o.r_multiple < 0) "
        "   OR (o.r_multiple IS NULL AND o.exit_reason = 'stop')"
    ).fetchone()[0]
    rows = connection.execute(
        f"SELECT symbol, MAX(created_at) AS last FROM ({taken}) GROUP BY symbol").fetchall()
    return {"entries_today": entries_today,
            "last_loss_at": last_loss,
            "last_entry_at": {row["symbol"].upper(): row["last"] for row in rows}}


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("report", choices=["not-taken", "vetoes"])
    parser.add_argument("--since", help="first day, e.g. 2026-09-01 (UTC)")
    parser.add_argument("--until", help="day after the last, e.g. 2026-10-01 (UTC)")
    parser.add_argument("--csv", help="write every row to this CSV")
    parser.add_argument("--backtest", action="store_true", help="the backtest database")
    args = parser.parse_args()

    connection = open_database(backtest=args.backtest)
    if args.report == "vetoes":
        from analysis.risk_engine import RULES

        frame = veto_summary(connection)
        log.info("How often each rule stopped the AI, and how the trades it stopped turned out")
        if frame.empty:
            log.info("No veto has been recorded yet.")
        else:
            with pd.option_context("display.width", 160, "display.max_columns", 20):
                log.info("\n%s", frame.to_string(index=False))
            if args.csv:
                frame.to_csv(args.csv, index=False)
                log.info("Wrote %d rows to %s", len(frame), args.csv)
        silent = never_fired(connection, RULES)
        log.info("Never fired (%d of %d): %s", len(silent), len(RULES), ", ".join(silent) or "none")
        log.info("A rule that has never fired is not wrong -- it is untested against the market.")
        return
    frame = not_taken(connection, since=args.since, until=args.until)
    if frame.empty:
        log.info("No trades not taken in the record%s.", f" since {args.since}" if args.since else "")
        return

    statuses = frame["status"].value_counts().to_dict()
    log.info("Trades not taken: %d | %s", len(frame), ", ".join(f"{k} {v}" for k, v in sorted(statuses.items())))
    with pd.option_context("display.width", 140, "display.max_columns", 20):
        log.info("\n%s", not_taken_summary(frame).to_string(index=False))
    if args.csv:
        out = frame.assign(blockers=frame["blockers"].map(",".join), reasons=frame["reasons"].map(" | ".join))
        out.to_csv(args.csv, index=False)
        log.info("Wrote %d rows to %s", len(out), args.csv)


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "reports")
