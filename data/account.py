"""The paper account as it actually is, not as a demonstration pretends.

    python data/account.py

Until now the risk engine sized every trade against a made-up $100,000 with no
open positions. That made three of its rules decorative: portfolio exposure,
sector exposure and "you already hold this" can only bite when there is a real
book to bite on. This module reads the real one.

What it returns is deliberately more than the risk engine uses today: the
account's blocks and flags, the open orders as well as the positions, and
`last_equity` so that a later task can measure the day's loss including what is
still open. Reading more than is needed is cheap; discovering later that the
answer was never fetched is not.

**There is no fallback to a pretend account.** If Alpaca cannot be reached this
raises. A risk engine that silently sizes against an imaginary balance is worse
than one that stops.
"""
import argparse
import logging
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.timestamps import now, utc  # noqa: E402
from data.sector_map import sector_of  # noqa: E402

log = logging.getLogger("data.account")

OPEN_ORDER_STATES = ("new", "partially_filled", "accepted", "pending_new", "accepted_for_bidding",
                     "calculated", "held", "pending_replace", "replaced", "done_for_day", "stopped",
                     "suspended")


class AccountError(RuntimeError):
    """The account could not be read, so nothing may be sized against it."""


def _number(value, default=0.0):
    try:
        return default if value is None else float(value)
    except (TypeError, ValueError):
        return default


def _text(value):
    """Enum or string, always the plain name."""
    if value is None:
        return None
    return str(getattr(value, "value", value))


def credentials():
    """The Alpaca keys from .env. Returned, never logged, never printed."""
    from dotenv import load_dotenv

    load_dotenv(PROJECT_ROOT / ".env")
    key = os.getenv("ALPACA_API_KEY", "").strip()
    secret = os.getenv("ALPACA_SECRET_KEY", "").strip()
    if not key or not secret:
        raise AccountError("ALPACA_API_KEY and ALPACA_SECRET_KEY must be set in .env")
    return key, secret


def trading_client(paper=True):
    """A trading client from the keys in .env; never logs them."""
    from alpaca.trading.client import TradingClient

    return TradingClient(*credentials(), paper=paper)


def position_row(position):
    quantity = _number(getattr(position, "qty", 0))
    return {
        "symbol": str(position.symbol).upper(),
        "side": _text(getattr(position, "side", None)),
        "quantity": quantity,
        "average_entry_price": _number(getattr(position, "avg_entry_price", None)),
        # Always the absolute exposure: a short position's value is still capital at risk.
        "market_value": abs(_number(getattr(position, "market_value", None))),
        "cost_basis": _number(getattr(position, "cost_basis", None)),
        "unrealized_pl": _number(getattr(position, "unrealized_pl", None)),
        # P&L since the PREVIOUS CLOSE, not since entry. For a position held
        # overnight the two differ, and only this one belongs in a daily loss.
        "unrealized_intraday_pl": _number(getattr(position, "unrealized_intraday_pl", None)),
        # From data/sectors.csv. None, not "UNKNOWN": an absent sector must not
        # look like a sector that several unrelated names share.
        "sector": sector_of(position.symbol),
    }


def order_row(order):
    return {
        "symbol": str(order.symbol).upper(),
        "side": _text(getattr(order, "side", None)),
        "quantity": _number(getattr(order, "qty", None)),
        "filled_quantity": _number(getattr(order, "filled_qty", None)),
        "type": _text(getattr(order, "order_type", None) or getattr(order, "type", None)),
        "status": _text(getattr(order, "status", None)),
        "client_order_id": getattr(order, "client_order_id", None),
        "submitted_at": None if getattr(order, "submitted_at", None) is None
        else utc(order.submitted_at),
    }


def snapshot(client=None, paper=True):
    """Everything about the account that a risk decision could depend on."""
    client = client or trading_client(paper)
    try:
        account = client.get_account()
        positions = client.get_all_positions()
        orders = client.get_orders()
    except Exception as error:                      # noqa: BLE001 - surfaced, never swallowed
        raise AccountError(f"could not read the Alpaca account: {error}") from error

    equity = _number(getattr(account, "equity", None))
    last_equity = _number(getattr(account, "last_equity", None))
    open_orders = [order_row(order) for order in orders
                   if _text(getattr(order, "status", None)) in OPEN_ORDER_STATES]
    rows = [position_row(position) for position in positions]
    # The day splits in two: what the open book has moved since the previous
    # close, and what everything else did -- which is what was closed today.
    open_pnl = round(sum(row["unrealized_intraday_pl"] for row in rows), 2)
    equity_change = round(equity - last_equity, 2)
    return {
        "as_of": utc(now()),
        "paper": bool(paper),
        "status": _text(getattr(account, "status", None)),
        "currency": getattr(account, "currency", None),
        "equity": equity,
        "last_equity": last_equity,
        # Equity now against equity at the previous close: the whole day,
        # realized and open together. Deposits or withdrawals would corrupt
        # this decomposition; a paper account has neither.
        "equity_change": equity_change,
        "open_pnl": open_pnl,
        "realized_pnl": round(equity_change - open_pnl, 2),
        "cash": _number(getattr(account, "cash", None)),
        "buying_power": _number(getattr(account, "buying_power", None)),
        "daytrading_buying_power": _number(getattr(account, "daytrading_buying_power", None)),
        "pattern_day_trader": bool(getattr(account, "pattern_day_trader", False)),
        "daytrade_count": int(_number(getattr(account, "daytrade_count", None))),
        "trading_blocked": bool(getattr(account, "trading_blocked", False)),
        "account_blocked": bool(getattr(account, "account_blocked", False)),
        "shorting_enabled": bool(getattr(account, "shorting_enabled", False)),
        "positions": rows,
        "open_orders": open_orders,
    }


def equity_history(client=None, paper=True, days=30):
    """Daily closing equity for the last `days`, as {timestamp: equity}.

    The drawdown breaker needs a peak to compare against, and `daily_pnl` in
    the database will not have one until the daily recorder exists. The broker
    already keeps this. A failure here returns nothing rather than raising: a
    breaker that cannot see must stay silent, and an unreadable history is not
    a reason to stop a system that is otherwise fine.
    """
    from alpaca.trading.requests import GetPortfolioHistoryRequest

    client = client or trading_client(paper)
    try:
        history = client.get_portfolio_history(
            GetPortfolioHistoryRequest(period=f"{max(1, int(days))}D", timeframe="1D"))
        stamps = list(getattr(history, "timestamp", None) or ())
        equities = list(getattr(history, "equity", None) or ())
    except Exception as error:                      # noqa: BLE001
        log.warning(f"could not read the equity history ({error}); "
                    "the drawdown breaker will have no opinion")
        return {}
    import pandas as pd

    return {pd.Timestamp(int(stamp), unit="s", tz="UTC"): float(value)
            for stamp, value in zip(stamps, equities) if value is not None}


def print_snapshot(account):
    log.info("=" * 70)
    log.info(f"ALPACA {'PAPER' if account['paper'] else 'LIVE'} ACCOUNT | {account['status']}")
    log.info("=" * 70)
    log.info(f"Equity             : ${account['equity']:,.2f} "
             f"({account['equity_change']:+,.2f} since the previous close)")
    log.info(f"  of which realized: ${account['realized_pnl']:+,.2f}   "
             f"still open: ${account['open_pnl']:+,.2f}")
    log.info(f"Cash               : ${account['cash']:,.2f}")
    log.info(f"Buying power       : ${account['buying_power']:,.2f}")
    log.info(f"Day trades used    : {account['daytrade_count']}"
             + (" (flagged PDT)" if account["pattern_day_trader"] else ""))
    if account["trading_blocked"] or account["account_blocked"]:
        log.warning("TRADING IS BLOCKED on this account.")
    log.info(f"Open positions     : {len(account['positions'])}")
    for position in account["positions"]:
        log.info(f"  {position['symbol']:6} {position['side']:6} {position['quantity']:>10,.2f} "
                 f"@ ${position['average_entry_price']:,.2f}  "
                 f"value ${position['market_value']:,.2f}  "
                 f"open P&L ${position['unrealized_pl']:+,.2f} "
                 f"(today ${position['unrealized_intraday_pl']:+,.2f})")
    log.info(f"Open orders        : {len(account['open_orders'])}")
    for order in account["open_orders"]:
        log.info(f"  {order['symbol']:6} {order['side']:6} {order['quantity']:>10,.2f} "
                 f"{order['type']}  {order['status']}")


def main():
    from core.logging_setup import setup_logging

    parser = argparse.ArgumentParser(description="Read the Alpaca account.")
    parser.add_argument("--live", action="store_true", help="read the live account instead of paper")
    parser.add_argument("--history", type=int, metavar="DAYS", default=None,
                        help="print the daily equity history the drawdown breaker reads")
    arguments = parser.parse_args()
    setup_logging()
    if arguments.history:
        history = equity_history(paper=not arguments.live, days=arguments.history)
        log.info("=" * 70)
        log.info(f"EQUITY HISTORY | last {arguments.history} days | {len(history)} points")
        log.info("=" * 70)
        if not history:
            log.warning("Empty: the drawdown breaker has no opinion and will not trip.")
            return
        days = sorted(history)
        log.info(f"From              : {days[0].date()}  to  {days[-1].date()}")
        log.info(f"Peak              : ${max(history.values()):,.2f}")
        log.info(f"Now               : ${history[days[-1]]:,.2f}")
        peak = max(history.values())
        log.info(f"Below the peak    : {0.0 if peak <= 0 else (peak - history[days[-1]]) / peak:.2%}")
        return
    print_snapshot(snapshot(paper=not arguments.live))


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "account")
