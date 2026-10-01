"""Historical, no-look-ahead backtest for the Entry & Risk Engine.

This module only simulates decisions and fills; it never sends an order.
"""

import logging
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from analysis.costs import measured_spread, round_trip
from analysis.entry_risk import build_entry_risk_plan
from analysis.fills import NO_FILL, resolve
from analysis.mtf_alignment import TIMEFRAMES, build_mtf_alignment
from analysis.mtf_technical import analyze_timeframe
from core.config import CONFIG, project_path

log = logging.getLogger("analysis.backtester")

PRICE_PLACES = 2      # a price is quoted in cents
COST_PLACES = 4       # a cost is not
from data.multi_timeframe import EASTERN, MultiTimeframeDataEngine, bar_completed_at


BACKTEST = CONFIG["backtest"]
DEFAULT_OUTPUT_DIR = project_path(BACKTEST["output_dir"])
MAX_LOOKBACK_DAYS = BACKTEST["max_lookback_days"]  # Limited by the configured 1Min data history.


def _completed_slice_by_scan(dataframe, timeframe, evaluation_time):
    """The original, obvious version: build the whole mask and apply it.

    Kept because it is the definition `_completed_slice` has to match, and
    `test_no_look_ahead.py` checks the fast one against it over real frames.
    """
    if timeframe == "1D":
        evaluation_date = evaluation_time.tz_convert(EASTERN).date()
        return dataframe[dataframe.index.tz_convert(EASTERN).date < evaluation_date]

    return dataframe[bar_completed_at(dataframe.index, timeframe) <= evaluation_time]


def _first_incomplete(index, timeframe, evaluation_time):
    """Position of the first bar not yet complete, found by binary search.

    Bar completion times rise with the index -- an intraday bar ends one length
    later, clipped at its own session's close, and the next session's close is
    later still -- so the complete bars are a prefix and the boundary can be
    found in a handful of probes instead of by timing every bar.
    """
    low, high = 0, len(index)
    while low < high:
        middle = (low + high) // 2
        end = bar_completed_at(index[middle:middle + 1], timeframe)[0]
        if pd.notna(end) and end <= evaluation_time:
            low = middle + 1
        else:
            high = middle
    return low


def _completed_slice(dataframe, timeframe, evaluation_time):
    """Return only bars fully known at ``evaluation_time`` (no look-ahead).

    Same answer as `_completed_slice_by_scan`, reached without touching every
    row. The scan cost nothing worth saving on two years of history; on five it
    was 74% of an evaluation and 1.2 s of that was the 1Min frame alone, which
    turned a sweep into a ten-hour job. The index has to be sorted for the
    prefix argument to hold, so an unsorted one falls back to the scan.
    """
    if timeframe == "1D":
        evaluation_date = evaluation_time.tz_convert(EASTERN).date()
        return dataframe[dataframe.index.tz_convert(EASTERN).date < evaluation_date]
    if not dataframe.index.is_monotonic_increasing:
        return _completed_slice_by_scan(dataframe, timeframe, evaluation_time)
    return dataframe.iloc[:_first_incomplete(dataframe.index, timeframe, evaluation_time)]


def _results_as_of(data, evaluation_time):
    """Run the existing technical engine using only data available then."""
    results = {}
    daily = _completed_slice(data["1D"], "1D", evaluation_time)
    for timeframe in TIMEFRAMES:
        history = _completed_slice(data[timeframe], timeframe, evaluation_time)
        if history.empty:
            return None
        result = analyze_timeframe(history, timeframe, daily=daily)
        if result is None:
            return None
        results[timeframe] = result
    return results


def measured_cost(symbol):
    """The cost of a round trip, per share, from the measured spread table.

    Returned as a function of the trade so `simulate_trade` can stay ignorant
    of how cost is worked out -- and so a test about FILLS can hand it
    `lambda **_: 0.0` and be about fills.
    """
    def cost(entry, exit_price, direction, outcome, fill_at, exit_at, market):
        return round_trip(
            entry, exit_price, direction, outcome, on=fill_at, market=market,
            entry_spread=measured_spread(symbol, entry, fill_at),
            exit_spread=measured_spread(symbol, exit_price, exit_at))["per_share"]

    return cost


def simulate_trade(
    bars,
    entry_index,
    direction,
    risk_plan,
    max_holding_bars=BACKTEST["max_holding_bars"],
    symbol=None,
    cost=None,
):
    """Simulate one signal, which may or may not become a trade.

    The decision is made at the CLOSE of `entry_index`, so the first bar that
    can fill it is the next one. The previous version checked the fill against
    the signal bar's own range -- a bar that had already finished when the
    decision was taken -- and then watched for the stop from one bar later
    still, so a trade could not be stopped on the bar it entered on.

    The arithmetic is `analysis/fills.py`, the same function the outcome
    labeller uses, because a backtest scored by different rules from the live
    record cannot be compared with it.

    Cost is `analysis/costs.py` and depends on the name, the price, the time of
    day and the way out. It used to be a flat basis point on both legs plus a
    commission that does not exist; that charged SPY five times what it costs
    and COST a third of what it does. Pass `cost=` to override -- a test about
    fills should pass one that returns zero and say so.
    """
    if cost is None:
        cost = measured_cost(symbol)
    entry = risk_plan["entry"]
    first = entry_index + 1
    window = bars.iloc[first:first + max_holding_bars]
    if window.empty:
        return None
    outcome = resolve(window, direction, entry, risk_plan["stop_loss"], risk_plan["target_2"])
    # Where the market was when the order went live. The decision is taken at
    # the close of the signal bar, so the first price the order can meet is the
    # open of the next one -- and that is what decides whether the order rests
    # or crosses. See analysis/costs.py::entry_style_for.
    market = float(window["open"].iloc[0])

    common = {
        "market_at_order": round(market, PRICE_PLACES),
        "entry_timestamp": bars.index[entry_index],
        "direction": direction,
        "signal_entry": round(entry, 2),
        "stop_loss": round(risk_plan["stop_loss"], 2),
        "target_2": round(risk_plan["target_2"], 2),
        "max_favorable_pct": outcome["max_favorable_pct"],
        "max_adverse_pct": outcome["max_adverse_pct"],
    }
    if outcome["exit_reason"] == NO_FILL:
        # Not a trade. Counted, because how often the market refuses to give
        # you your own entry price is a property of the strategy.
        return {**common, "outcome": "NO_FILL", "fill_timestamp": None,
                "exit_timestamp": outcome["last_index"], "entry": None, "exit": None,
                "gross_pnl_per_share": None, "estimated_costs_per_share": None,
                "net_pnl_per_share": None, "r_multiple": None}

    exit_price = outcome["exit_price"]
    name = {"stop": "STOP", "target": "TARGET_2", "horizon": "TIME_EXIT"}[outcome["exit_reason"]]
    gross_pnl = (exit_price - entry) if direction == "LONG" else (entry - exit_price)
    charged = cost(entry, exit_price, direction, name,
                   outcome["fill_index"], outcome["exit_index"], market)
    net_pnl = gross_pnl - charged
    return {
        **common,
        "fill_timestamp": outcome["fill_index"],
        "exit_timestamp": outcome["exit_index"],
        # The prices that traded. The old columns held prices shifted by an
        # assumed slippage, which was a fiction in a field that looks like a
        # fact; cost now lives in its own column, where it can be argued with.
        "entry": round(entry, PRICE_PLACES),
        "exit": round(exit_price, PRICE_PLACES),
        "outcome": name,
        "bars_held": outcome["bars_held"],
        # Not rounded to the cent: the measured cost of a liquid name is under
        # two cents a share, and rounding it to the cent was throwing away more
        # than the number it was rounding.
        "gross_pnl_per_share": round(gross_pnl, COST_PLACES),
        "estimated_costs_per_share": round(charged, COST_PLACES),
        "net_pnl_per_share": round(net_pnl, COST_PLACES),
        "r_multiple": round(net_pnl / risk_plan["risk_per_share"], 3),
    }


def _trade_metrics(signals):
    """Metrics over the signals that became trades, and the fill rate beside them.

    A signal the market never filled is not a trade and must not be averaged
    with ones that were -- but how often that happens is a property of the
    strategy, so it is reported rather than dropped.
    """
    filled = [trade for trade in signals if trade["outcome"] != "NO_FILL"]
    unfilled = len(signals) - len(filled)
    fill_rate = round(100.0 * len(filled) / len(signals), 2) if signals else 0.0
    if not filled:
        return {"signals": len(signals), "trades": 0, "never_filled": unfilled,
                "fill_rate_pct": fill_rate, "win_rate_pct": 0.0,
                "total_net_pnl_per_share": 0.0, "max_drawdown_per_share": 0.0}
    trades = filled
    gross_pnl = pd.Series([trade["gross_pnl_per_share"] for trade in trades], dtype=float)
    costs = pd.Series([trade["estimated_costs_per_share"] for trade in trades], dtype=float)
    pnl = pd.Series([trade["net_pnl_per_share"] for trade in trades], dtype=float)
    equity = pnl.cumsum()
    drawdown = equity - equity.cummax()
    return {
        "signals": len(signals),
        "trades": len(trades),
        "never_filled": unfilled,
        "fill_rate_pct": fill_rate,
        "wins": int((pnl > 0).sum()),
        "losses": int((pnl <= 0).sum()),
        "win_rate_pct": round(float((pnl > 0).mean() * 100), 2),
        "total_gross_pnl_per_share": round(float(gross_pnl.sum()), 2),
        "estimated_costs_per_share": round(float(costs.sum()), 2),
        "total_net_pnl_per_share": round(float(pnl.sum()), 2),
        "average_r_multiple": round(float(pd.Series([trade["r_multiple"] for trade in trades]).mean()), 3),
        "max_drawdown_per_share": round(float(drawdown.min()), 2),
    }


def run_backtest(
    symbol=CONFIG["general"]["default_symbol"],
    lookback_days=MAX_LOOKBACK_DAYS,
    evaluation_stride=BACKTEST["evaluation_stride"],
    max_holding_bars=BACKTEST["max_holding_bars"],
):
    """Backtest the current rules on recent 5Min bars, sampled every 15 minutes."""
    data = MultiTimeframeDataEngine().get_all_timeframes(symbol=symbol, mode="historical")
    execution_bars = data["5Min"].copy()
    lookback_days = min(lookback_days, MAX_LOOKBACK_DAYS)
    cutoff = execution_bars.index[-1] - pd.Timedelta(days=lookback_days)
    candidates = [
        (index, timestamp) for index, timestamp in enumerate(execution_bars.index)
        if timestamp >= cutoff and index % evaluation_stride == 0
    ]
    trades = []
    next_available_index = 0

    for index, timestamp in candidates:
        if index < next_available_index:
            continue
        results = _results_as_of(data, timestamp)
        if results is None:
            continue
        plan = build_entry_risk_plan(results, build_mtf_alignment(results))
        if plan["action"] == "WAIT" or plan["risk_plan"] is None:
            continue

        # No pre-check against the signal bar: that bar had already closed when
        # the decision was taken, so filling on it is reading the past.
        trade = simulate_trade(
            execution_bars, index, plan["action"], plan["risk_plan"],
            max_holding_bars, symbol=symbol.upper(),
        )
        if trade is None:
            continue
        trade["plan"] = plan                      # for the record; not part of the CSV
        trades.append(trade)
        next_available_index = execution_bars.index.get_loc(trade["exit_timestamp"]) + 1

    return {
        "symbol": symbol.upper(),
        "lookback_days": lookback_days,
        "evaluation_stride": evaluation_stride,
        "max_holding_bars": max_holding_bars,
        "trades": trades,
        "metrics": _trade_metrics(trades),
    }


def record_backtest(connection, report, run_id=None):
    """Write a backtest's trades into the backtest database.

    Each simulated trade becomes what a real one would: a decision, the
    prediction made with it, the entry order with its own client order id, and
    the fill. The exit is not an order here -- it is the outcome, which
    db/labeler.py works out from the bars, independently of this simulation.
    """
    from db.journal import record_plan, start_run, utc

    run_id = run_id if run_id is not None else start_run(connection, "backtest",
                                                         notes=f"{report['symbol']} {report['lookback_days']}d")
    recorded = []
    for number, trade in enumerate(report["trades"]):
        plan = trade.get("plan")
        if plan is None:
            continue
        decided_at = pd.Timestamp(trade["entry_timestamp"])
        decision_id, prediction_id = record_plan(connection, run_id, report["symbol"], plan, decided_at=decided_at)
        order_id = connection.execute(
            "INSERT INTO orders (decision_id, client_order_id, created_at, symbol, side, order_type,"
            " time_in_force, qty, limit_price, expected_price) VALUES (?, ?, ?, ?, ?, 'limit', 'day', 1, ?, ?)",
            (decision_id, f"bt-{run_id}-{number}", utc(decided_at), report["symbol"],
             "buy" if trade["direction"] == "LONG" else "sell", trade["signal_entry"], trade["signal_entry"]),
        ).lastrowid
        connection.execute("INSERT INTO order_events (order_id, at, event) VALUES (?, ?, 'fill')",
                           (order_id, utc(decided_at)))
        connection.execute("INSERT INTO fills (order_id, at, qty, price) VALUES (?, ?, 1, ?)",
                           (order_id, utc(decided_at), trade["entry"]))
        recorded.append({"decision_id": decision_id, "prediction_id": prediction_id, "order_id": order_id})
    return run_id, recorded


def save_backtest(report, output_dir=None):
    """Save all simulated trades, including an empty CSV when no trade qualified."""
    output_dir = Path(output_dir or DEFAULT_OUTPUT_DIR)       # read when called, not at import
    output_dir.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    path = output_dir / f"{report['symbol'].lower()}_backtest_{timestamp}.csv"
    columns = ("entry_timestamp", "exit_timestamp", "direction", "signal_entry", "entry", "stop_loss", "target_2", "exit", "outcome", "gross_pnl_per_share", "estimated_costs_per_share", "net_pnl_per_share", "r_multiple")
    pd.DataFrame(report["trades"], columns=columns).to_csv(path, index=False)
    return path


def print_report(report, csv_path):
    """Print compact metrics and the durable CSV location."""
    metrics = report["metrics"]
    log.info("=" * 70)
    log.info(f"BACKTEST | {report['symbol']} | {report['lookback_days']} calendar days")
    log.info("=" * 70)
    log.info(f"Trades             : {metrics['trades']}")
    if metrics["trades"]:
        log.info(f"Win Rate           : {metrics['win_rate_pct']:.2f}%")
        log.info(f"Gross P&L / Share  : ${metrics['total_gross_pnl_per_share']:.2f}")
        log.info(f"Est. Costs / Share : ${metrics['estimated_costs_per_share']:.2f}")
        log.info(f"Net P&L / Share    : ${metrics['total_net_pnl_per_share']:.2f}")
        log.info(f"Average R Multiple : {metrics['average_r_multiple']:.3f}")
        log.info(f"Max Drawdown/Share : ${metrics['max_drawdown_per_share']:.2f}")
    else:
        log.info("Result             : No qualified entries under the current rules.")
    log.info(f"Trades CSV         : {csv_path}")


def main():
    from db.database import open_database
    from db.journal import finish_run

    report = run_backtest(CONFIG["general"]["default_symbol"])
    connection = open_database(backtest=True)                 # never the trading record
    run_id, recorded = record_backtest(connection, report)
    finish_run(connection, run_id)
    csv_path = save_backtest(report)
    print_report(report, csv_path)
    log.info(f"Recorded           : run {run_id}, {len(recorded)} trades in the backtest database")


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "backtester")
