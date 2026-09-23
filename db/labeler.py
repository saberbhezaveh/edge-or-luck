"""Attach the real outcome to every prediction whose horizon has passed.

    python db/labeler.py                 label everything that is due
    python db/labeler.py --dry-run       say what would be labeled, write nothing
    python db/labeler.py --backtest      the backtest database

A prediction is labeled only once its horizon has fully passed and the bars
covering it exist: labeling early would put the future into the labels.

How a directional prediction is judged, on the level timeframe:
  * it is only a trade if the market traded at the entry price inside the
    horizon. If it never did, the outcome is `no_fill` -- there was no trade to
    judge. (The backtester assumes its entry always fills; that is its own
    optimism, to fix in phase 7.)
  * from the filling bar on, a bar that covers the stop is a stop, even if it
    also covers the target or the entry. Inside one bar the order of moves is
    unknowable, so the loss is assumed and no result is flattered. (Finer bars
    could resolve some of these; worth revisiting when the backtester is rebuilt.)
  * reaching neither by the end of the horizon is `horizon`, at the last close.

A NEUTRAL prediction ("no direction") has no target or stop: it records how far
price ran each way, so a missed move can still be seen.
"""
import argparse
import logging
import sys
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.config import CONFIG  # noqa: E402
from data.multi_timeframe import bar_completed_at  # noqa: E402
from db.journal import now, transaction, utc  # noqa: E402

log = logging.getLogger("db.labeler")

LEVEL_TIMEFRAME = CONFIG["entry"]["level_timeframe"]

DUE_SQL = """
SELECT p.id, p.decision_id, p.created_at, p.direction, p.hypothetical, p.reference, p.target, p.stop,
       p.horizon_until, d.symbol
FROM predictions p
JOIN decisions d ON d.id = p.decision_id
LEFT JOIN outcomes o ON o.prediction_id = p.id
WHERE o.id IS NULL AND p.horizon_until <= :at
ORDER BY p.horizon_until, p.id
"""


class NotReady(Exception):
    """The bars covering this prediction's horizon are not all there yet."""


def window(bars, created_at, horizon_until, timeframe=LEVEL_TIMEFRAME):
    """The bars a prediction may be judged on: after it was made, inside its horizon.

    A bar counts only if it is complete by the horizon, so no part of the answer
    comes from after the question.
    """
    if bars is None or bars.empty:
        raise NotReady("no bars")
    created_at, horizon_until = pd.Timestamp(created_at), pd.Timestamp(horizon_until)
    ends = bar_completed_at(bars.index, timeframe)
    if ends.max() < horizon_until:
        raise NotReady(f"bars end at {ends.max()}, before the horizon {horizon_until}")
    return bars[(bars.index >= created_at) & (ends <= horizon_until)]


def _resolved(stamp, timeframe=LEVEL_TIMEFRAME):
    """An outcome is known when its bar is complete, not when the bar opened."""
    return bar_completed_at(pd.DatetimeIndex([stamp]), timeframe)[0]


def _extremes(frame, reference, direction):
    """Best and worst move, in percent, signed by the predicted direction."""
    if frame.empty:
        return None, None
    up = (frame["high"].max() - reference) / reference * 100
    down = (frame["low"].min() - reference) / reference * 100
    if direction == "SHORT":
        up, down = -down, -up
    return float(max(up, 0.0)), float(min(down, 0.0))


def judge(prediction, bars):
    """The outcome of one prediction, from the bars of its horizon."""
    reference = float(prediction["reference"])
    direction = prediction["direction"]
    frame = window(bars, prediction["created_at"], prediction["horizon_until"])
    if frame.empty:
        raise NotReady("no bars inside the horizon")

    if direction == "NEUTRAL":
        favorable, adverse = _extremes(frame, reference, "LONG")
        return {
            "exit_reason": "horizon", "exit_price": float(frame["close"].iloc[-1]),
            "return_pct": (float(frame["close"].iloc[-1]) - reference) / reference * 100,
            "r_multiple": None, "max_favorable_pct": favorable, "max_adverse_pct": adverse,
            "correct": None, "resolved_at": _resolved(frame.index[-1]),
        }

    target, stop = float(prediction["target"]), float(prediction["stop"])
    long_side = direction == "LONG"
    risk = reference - stop if long_side else stop - reference

    filled = frame[(frame["low"] <= reference) & (frame["high"] >= reference)]
    if filled.empty:
        favorable, adverse = _extremes(frame, reference, direction)
        return {
            "exit_reason": "no_fill", "exit_price": None, "return_pct": None, "r_multiple": None,
            "max_favorable_pct": favorable, "max_adverse_pct": adverse,
            "correct": None, "resolved_at": _resolved(frame.index[-1]),
        }

    held = frame[frame.index >= filled.index[0]]
    exit_price, exit_reason, exit_index = None, "horizon", held.index[-1]
    for stamp, bar in held.iterrows():
        hit_stop = bar["low"] <= stop if long_side else bar["high"] >= stop
        hit_target = bar["high"] >= target if long_side else bar["low"] <= target
        if hit_stop:                                   # a bar that could be either is a stop
            exit_price, exit_reason, exit_index = stop, "stop", stamp
            break
        if hit_target:
            exit_price, exit_reason, exit_index = target, "target", stamp
            break
    if exit_price is None:
        exit_price = float(held["close"].iloc[-1])

    move = exit_price - reference if long_side else reference - exit_price
    favorable, adverse = _extremes(held[held.index <= exit_index], reference, direction)
    return {
        "exit_reason": exit_reason, "exit_price": float(exit_price),
        "return_pct": move / reference * 100,
        "r_multiple": move / risk if risk > 0 else None,
        "max_favorable_pct": favorable, "max_adverse_pct": adverse,
        "correct": int(move > 0), "resolved_at": _resolved(exit_index),
    }


# ---------------------------------------------------------------- bars

def market_bars(symbol, start, end, timeframe=LEVEL_TIMEFRAME):
    """Historical bars covering a prediction's horizon, from the cache or Alpaca."""
    from data.multi_timeframe import MultiTimeframeDataEngine

    days = max(2, (pd.Timestamp(end) - pd.Timestamp(start)).days + 2)
    return MultiTimeframeDataEngine().fetch_bars(symbol, timeframe, days=days, mode="historical")


def _bars_for(provider, cache, symbol, start, end):
    key = (symbol, LEVEL_TIMEFRAME)
    if key not in cache:
        cache[key] = provider(symbol, start, end)
    return cache[key]


# ---------------------------------------------------------------- labelling

def due(connection, at=None):
    return [dict(row) for row in connection.execute(DUE_SQL, {"at": utc(at if at is not None else now())})]


def label_due(connection, at=None, bars_provider=None, dry_run=False):
    """Label every prediction whose horizon has passed. Returns a small report."""
    provider = bars_provider or market_bars
    pending = due(connection, at)
    cache, labeled, waiting, reasons = {}, [], [], {}

    for prediction in pending:
        earliest = min(p["created_at"] for p in pending if p["symbol"] == prediction["symbol"])
        try:
            bars = _bars_for(provider, cache, prediction["symbol"], earliest, prediction["horizon_until"])
            outcome = judge(prediction, bars)
        except NotReady as reason:
            waiting.append((prediction["id"], str(reason)))
            continue

        reasons[outcome["exit_reason"]] = reasons.get(outcome["exit_reason"], 0) + 1
        labeled.append(prediction["id"])
        if dry_run:
            continue
        with transaction(connection):
            connection.execute(
                "INSERT INTO outcomes (prediction_id, resolved_at, exit_reason, exit_price, return_pct,"
                " r_multiple, max_favorable_pct, max_adverse_pct, correct) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (prediction["id"], utc(outcome["resolved_at"]), outcome["exit_reason"], outcome["exit_price"],
                 outcome["return_pct"], outcome["r_multiple"], outcome["max_favorable_pct"],
                 outcome["max_adverse_pct"], outcome["correct"]),
            )
    return {"due": len(pending), "labeled": labeled, "waiting_for_data": waiting, "by_reason": reasons}


def main():
    from db.database import open_database

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="report what would be labeled, write nothing")
    parser.add_argument("--backtest", action="store_true", help="the backtest database")
    args = parser.parse_args()

    connection = open_database(backtest=args.backtest)
    report = label_due(connection, dry_run=args.dry_run)
    if not report["due"]:
        log.info("Nothing is due for labelling.")
        return
    log.info("%s %d of %d due predictions%s", "Would label" if args.dry_run else "Labeled",
             len(report["labeled"]), report["due"],
             f" | {', '.join(f'{k} {v}' for k, v in sorted(report['by_reason'].items()))}" if report["by_reason"] else "")
    for prediction_id, reason in report["waiting_for_data"][:5]:
        log.info("Prediction %d waits for data: %s", prediction_id, reason)
    if len(report["waiting_for_data"]) > 5:
        log.info("... and %d more waiting for data", len(report["waiting_for_data"]) - 5)


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "labeler")
