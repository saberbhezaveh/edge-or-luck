"""A real drill on the paper account: does the switch actually stop things?

    python scripts/kill_switch_drill.py

The plan's criterion for the kill switch is a real drill on Paper: engaging it
stops everything within seconds -- and that cannot be proved by unit
tests, because what is being tested is whether the *broker* really goes quiet.

So this places one deliberately unfillable order, engages the switch for real,
and checks the order is gone and the risk engine refuses. The order is a limit
BUY of one share at $1.00: no such print exists, so it cannot fill, and one
share caps the damage at a dollar if the world is stranger than expected.

It does NOT release the switch afterwards. Releasing is a person's job, and a
script that cleaned up after itself would be the very hole these tests exist to
close. The last line tells you the command to type.

This writes to the paper account: it submits and cancels one order.
"""
import argparse
import logging
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from analysis.risk_engine import evaluate_trade          # noqa: E402
from core.config import CONFIG                           # noqa: E402
from data.account import snapshot, trading_client        # noqa: E402
from risk import kill_switch                             # noqa: E402

log = logging.getLogger("scripts.kill_switch_drill")

UNFILLABLE_LIMIT = 1.00          # no share of any listed name trades here
PLAN = {"action": "LONG", "risk_plan": {"entry": 100.0, "risk_per_share": 2.0}}


class DrillRefused(RuntimeError):
    """The drill would have destroyed something it should not touch."""


def place_unfillable_order(client, symbol, limit_price=UNFILLABLE_LIMIT):
    from alpaca.trading.enums import OrderSide, TimeInForce
    from alpaca.trading.requests import LimitOrderRequest

    return client.submit_order(LimitOrderRequest(
        symbol=symbol, qty=1, side=OrderSide.BUY,
        time_in_force=TimeInForce.DAY, limit_price=limit_price))


def drill(client=None, symbol=None, place=place_unfillable_order):
    """Returns a report. Every step says what it proved, or failed to."""
    symbol = symbol or CONFIG["general"]["default_symbol"]
    if kill_switch.is_engaged():
        raise DrillRefused(
            "the kill switch is already engaged -- this drill would end by telling you "
            "to release a switch somebody threw for a real reason. "
            f"{kill_switch.describe(kill_switch.state())}")

    client = client or trading_client(paper=True)
    steps = []
    report = {"symbol": symbol, "steps": steps, "passed": False}

    before = snapshot(client=client)
    if not before["paper"]:
        raise DrillRefused("this drill only ever runs against a paper account")
    steps.append(("account read", True, f"{len(before['open_orders'])} open orders to begin with"))

    order = place(client, symbol)
    time.sleep(1)                       # the broker needs a moment to acknowledge it
    placed = snapshot(client=client)
    resting = [o for o in placed["open_orders"] if o["symbol"] == symbol.upper()]
    steps.append(("order placed", bool(resting),
                  f"{symbol.upper()} limit buy 1 @ ${UNFILLABLE_LIMIT:.2f}, "
                  f"{len(placed['open_orders'])} open orders now"))
    report["order_id"] = str(getattr(order, "id", "unknown"))

    started = time.monotonic()
    engaged = kill_switch.engage(f"drill: proving the switch stops {symbol.upper()}",
                                 source="manual", client=client)
    time.sleep(1)                       # cancellation is not instant at the broker
    after = snapshot(client=client)
    seconds = round(time.monotonic() - started, 2)

    steps.append(("switch engaged", kill_switch.is_engaged(),
                  f"blocked new entries in {engaged['seconds']:.2f} s"))
    steps.append(("orders cancelled", not after["open_orders"],
                  f"{len(after['open_orders'])} open orders remain"))
    decision = evaluate_trade(PLAN, symbol, after, positions=after["positions"],
                              open_orders=after["open_orders"])
    steps.append(("risk engine refuses", not decision["approved"], decision["reasons"][0]))
    steps.append(("whole drill under 10 s", seconds < 10, f"{seconds:.2f} s end to end"))

    report["seconds"] = seconds
    report["errors"] = engaged["errors"]
    report["passed"] = all(ok for _, ok, _ in steps) and not engaged["errors"]
    return report


def main():
    from core.logging_setup import setup_logging

    parser = argparse.ArgumentParser(description="Prove the kill switch on the paper account.")
    parser.add_argument("--symbol", default=None)
    arguments = parser.parse_args()
    setup_logging()

    log.info("=" * 70)
    log.info("KILL SWITCH DRILL | paper account | submits and cancels one order")
    log.info("=" * 70)
    report = drill(symbol=arguments.symbol)
    for name, ok, detail in report["steps"]:
        log.info(f"{'PASS' if ok else 'FAIL'}  {name:22} {detail}")
    for error in report["errors"]:
        log.error(f"FAIL  {'broker':22} {error}")
    log.info("-" * 70)
    log.info(("DRILL PASSED" if report["passed"] else "DRILL FAILED")
             + f" -- {report['seconds']:.2f} s from engage to verified")
    log.warning("The kill switch is still ENGAGED, on purpose. Release it yourself:")
    log.warning("    python risk/kill_switch.py release --confirm")


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "kill_switch_drill")
