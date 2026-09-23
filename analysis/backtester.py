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

from analysis.entry_risk import build_entry_risk_plan
from analysis.mtf_alignment import TIMEFRAMES, build_mtf_alignment
from analysis.mtf_technical import analyze_timeframe
from core.config import CONFIG, project_path

log = logging.getLogger("analysis.backtester")
from data.multi_timeframe import EASTERN, MultiTimeframeDataEngine, bar_completed_at


BACKTEST = CONFIG["backtest"]
DEFAULT_OUTPUT_DIR = project_path(BACKTEST["output_dir"])
MAX_LOOKBACK_DAYS = BACKTEST["max_lookback_days"]  # Limited by the configured 1Min data history.


def _completed_slice(dataframe, timeframe, evaluation_time):
    """Return only bars fully known at ``evaluation_time`` (no look-ahead)."""
    if timeframe == "1D":
        evaluation_date = evaluation_time.tz_convert(EASTERN).date()
        return dataframe[dataframe.index.tz_convert(EASTERN).date < evaluation_date]

    return dataframe[bar_completed_at(dataframe.index, timeframe) <= evaluation_time]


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


def simulate_trade(
    bars,
    entry_index,
    direction,
    risk_plan,
    max_holding_bars=BACKTEST["max_holding_bars"],
    slippage_bps=BACKTEST["slippage_bps"],
    commission_per_share=BACKTEST["commission_per_share"],
):
    """Simulate one filled trade. Stop wins ties to avoid optimistic results."""
    entry = risk_plan["entry"]
    stop = risk_plan["stop_loss"]
    target = risk_plan["target_2"]
    last_index = min(entry_index + max_holding_bars, len(bars) - 1)

    for index in range(entry_index + 1, last_index + 1):
        bar = bars.iloc[index]
        if direction == "LONG":
            if bar["low"] <= stop:
                exit_price, outcome = stop, "STOP"
                break
            if bar["high"] >= target:
                exit_price, outcome = target, "TARGET_2"
                break
        else:
            if bar["high"] >= stop:
                exit_price, outcome = stop, "STOP"
                break
            if bar["low"] <= target:
                exit_price, outcome = target, "TARGET_2"
                break
    else:
        exit_price, outcome = float(bars.iloc[last_index]["close"]), "TIME_EXIT"
        index = last_index

    slippage_rate = slippage_bps / 10_000
    if direction == "LONG":
        filled_entry = entry * (1 + slippage_rate)
        filled_exit = exit_price * (1 - slippage_rate)
        gross_pnl = exit_price - entry
        net_pnl = filled_exit - filled_entry - 2 * commission_per_share
    else:
        filled_entry = entry * (1 - slippage_rate)
        filled_exit = exit_price * (1 + slippage_rate)
        gross_pnl = entry - exit_price
        net_pnl = filled_entry - filled_exit - 2 * commission_per_share
    estimated_costs = gross_pnl - net_pnl
    return {
        "entry_timestamp": bars.index[entry_index],
        "exit_timestamp": bars.index[index],
        "direction": direction,
        "signal_entry": round(entry, 2),
        "entry": round(filled_entry, 2),
        "stop_loss": round(stop, 2),
        "target_2": round(target, 2),
        "exit": round(filled_exit, 2),
        "outcome": outcome,
        "gross_pnl_per_share": round(gross_pnl, 2),
        "estimated_costs_per_share": round(estimated_costs, 2),
        "net_pnl_per_share": round(net_pnl, 2),
        "r_multiple": round(net_pnl / risk_plan["risk_per_share"], 3),
    }


def _trade_metrics(trades):
    if not trades:
        return {"trades": 0, "win_rate_pct": 0.0, "total_pnl_per_share": 0.0, "max_drawdown_per_share": 0.0}
    gross_pnl = pd.Series([trade["gross_pnl_per_share"] for trade in trades], dtype=float)
    costs = pd.Series([trade["estimated_costs_per_share"] for trade in trades], dtype=float)
    pnl = pd.Series([trade["net_pnl_per_share"] for trade in trades], dtype=float)
    equity = pnl.cumsum()
    drawdown = equity - equity.cummax()
    return {
        "trades": len(trades),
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
    slippage_bps=BACKTEST["slippage_bps"],
    commission_per_share=BACKTEST["commission_per_share"],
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

        bar = execution_bars.iloc[index]
        entry = plan["risk_plan"]["entry"]
        can_fill = bar["low"] <= entry <= bar["high"]
        if not can_fill:
            continue
        trade = simulate_trade(
            execution_bars, index, plan["action"], plan["risk_plan"],
            max_holding_bars, slippage_bps, commission_per_share,
        )
        trade["plan"] = plan                      # for the record; not part of the CSV
        trades.append(trade)
        next_available_index = execution_bars.index.get_loc(trade["exit_timestamp"]) + 1

    return {
        "symbol": symbol.upper(),
        "lookback_days": lookback_days,
        "evaluation_stride": evaluation_stride,
        "max_holding_bars": max_holding_bars,
        "slippage_bps": slippage_bps,
        "commission_per_share": commission_per_share,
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
