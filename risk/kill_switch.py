"""The one switch that stops everything, and does not un-stop itself.

    python risk/kill_switch.py status
    python risk/kill_switch.py engage --reason "something is wrong"
    python risk/kill_switch.py release --confirm

Three properties matter more than anything else here.

**It lives in a file, not in memory.** A variable is lost on a restart, and a
process that cached it would not notice a switch thrown from another terminal.
The file is read fresh on every check, so `touch data/store/KILL_SWITCH` from
any shell stops a system that is already running.

**The file is written before the broker is touched.** Cancelling orders can
fail -- the network is exactly what tends to be broken when someone reaches for
this switch. Blocking new entries cannot fail, so it happens first. A kill
switch that cancels orders and then dies without blocking entries is worse than
none at all.

**Nothing releases it but a person.** It does not expire, it does not clear at
the next open, and no automatic path calls `release`. A switch that resets
itself is not a kill switch, it is a pause. `test_kill_switch.py` scans the
codebase to keep it that way.

Closing open positions is deliberately NOT the default. Liquidating is itself a
trade -- at market, into whatever print exists at the worst moment -- and the
job of this switch is to stop the system from trading. `[kill_switch]
position_policy = "flatten"` opts in.
"""
import argparse
import json
import logging
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.config import CONFIG, project_path          # noqa: E402
from core.timestamps import now, utc                  # noqa: E402

log = logging.getLogger("risk.kill_switch")

SWITCH = CONFIG["kill_switch"]
SOURCES = ("manual", "automatic")
POLICIES = ("keep", "flatten")


class KillSwitchEngaged(RuntimeError):
    """Raised where engaged means stop, not "return a rejection"."""


def state_path(path=None):
    return Path(path) if path else project_path(SWITCH["file"])


def state(path=None):
    """The switch as it is on disk right now, or None when it is clear.

    Read every time on purpose. An unreadable or hand-made file still counts as
    engaged: when in doubt this device fails towards stopped.
    """
    file = state_path(path)
    if not file.exists():
        return None
    try:
        record = json.loads(file.read_text() or "{}")
        if not isinstance(record, dict):
            raise ValueError("not an object")
    except (OSError, ValueError) as error:
        log.warning(f"the kill switch file is unreadable ({error}); treating it as ENGAGED")
        record = {}
    record.setdefault("reason", "engaged by hand (the file exists but says nothing)")
    record.setdefault("source", "manual")
    record.setdefault("engaged_at", None)
    return record


def is_engaged(path=None):
    return state(path) is not None


def require_clear(path=None):
    engaged = state(path)
    if engaged:
        raise KillSwitchEngaged(describe(engaged))


def describe(engaged):
    when = engaged.get("engaged_at") or "an unrecorded time"
    return (f"The kill switch is engaged ({engaged.get('source', 'manual')}, {when}): "
            f"{engaged.get('reason')}. Release it by hand before trading resumes.")


def engage(reason, source="manual", path=None, client=None, position_policy=None,
           cancel_orders=True):
    """Stop everything. Returns a report of what was and was not achieved.

    Order matters: the file first, the broker second. Re-engaging an already
    engaged switch keeps the ORIGINAL reason -- the first thing that went wrong
    is the one worth reading later.
    """
    if source not in SOURCES:
        raise ValueError(f"source must be one of {SOURCES}, not {source!r}")
    policy = position_policy or SWITCH["position_policy"]
    if policy not in POLICIES:
        raise ValueError(f"position_policy must be one of {POLICIES}, not {policy!r}")

    started = time.monotonic()
    file = state_path(path)
    already = state(path)
    record = already or {"reason": str(reason), "source": source,
                         "engaged_at": utc(now())}
    if not already:
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps(record, indent=2, sort_keys=True))
        log.warning(f"KILL SWITCH ENGAGED ({source}): {reason}")
    else:
        log.warning(f"the kill switch was already engaged: {already.get('reason')}")

    report = {"state": record, "already_engaged": bool(already), "entries_blocked": True,
              "orders_cancelled": None, "positions_closed": None, "policy": policy,
              "errors": []}
    if cancel_orders or policy == "flatten":
        _stop_at_the_broker(report, policy, client, cancel_orders)
    report["seconds"] = round(time.monotonic() - started, 2)
    return report


def _stop_at_the_broker(report, policy, client, cancel_orders):
    """Whatever fails here, entries are already blocked. Failures are reported."""
    from data.account import trading_client

    try:
        client = client or trading_client()
    except Exception as error:                          # noqa: BLE001
        report["errors"].append(f"could not reach the broker: {error}")
        return
    if cancel_orders:
        try:
            cancelled = client.cancel_orders()
            report["orders_cancelled"] = len(cancelled or [])
        except Exception as error:                      # noqa: BLE001
            report["errors"].append(f"could not cancel open orders: {error}")
    if policy == "flatten":
        try:
            closed = client.close_all_positions(cancel_orders=True)
            report["positions_closed"] = len(closed or [])
        except Exception as error:                      # noqa: BLE001
            report["errors"].append(f"could not close positions: {error}")


def release(confirmed=False, path=None, who="manual"):
    """Clear the switch. Never call this from anywhere but a human's command.

    `confirmed` is not ceremony: it makes an accidental `release()` in some
    future retry loop a crash rather than a silent resumption of trading.
    """
    if confirmed is not True:
        raise KillSwitchEngaged(
            "release() needs an explicit confirmation from a person; "
            "nothing in this system may clear the kill switch on its own.")
    file = state_path(path)
    previous = state(path)
    if previous is None:
        return None
    file.unlink()
    log.warning(f"kill switch RELEASED by {who}; it had been engaged for: {previous.get('reason')}")
    return previous


def _count(value, skipped=False):
    """None means it did not happen -- say which kind of nothing that is."""
    if value is not None:
        return str(value)
    return "not attempted (policy)" if skipped else "NOT CONFIRMED -- see below"


def main():
    from core.logging_setup import setup_logging

    parser = argparse.ArgumentParser(description="The kill switch.")
    parser.add_argument("action", choices=("status", "engage", "release"))
    parser.add_argument("--reason", default="engaged from the command line")
    parser.add_argument("--policy", choices=POLICIES, default=None,
                        help="override [kill_switch].position_policy for this engage")
    parser.add_argument("--confirm", action="store_true",
                        help="required to release; says a person is doing this")
    arguments = parser.parse_args()
    setup_logging()

    log.info("=" * 70)
    log.info(f"KILL SWITCH | {state_path()}")
    log.info("=" * 70)

    if arguments.action == "status":
        engaged = state()
        log.info(describe(engaged) if engaged else "Clear. Trading is allowed.")
        return
    if arguments.action == "release":
        if not arguments.confirm:
            # A person's mistake deserves a sentence, not a stack trace.
            log.error("Releasing the kill switch needs --confirm. Nothing was changed.")
            log.info(describe(state()) if state() else "It is not engaged anyway.")
            return
        previous = release(confirmed=True, who="command line")
        log.info(f"Released. It had been engaged for: {previous['reason']}" if previous
                 else "It was not engaged; nothing to release.")
        return

    report = engage(arguments.reason, source="manual", position_policy=arguments.policy)
    log.info(f"Engaged           : {report['state']['engaged_at']}"
             + ("  (already engaged before this)" if report["already_engaged"] else ""))
    log.info(f"Reason            : {report['state']['reason']}")
    log.info("New entries       : BLOCKED")
    log.info(f"Orders cancelled  : {_count(report['orders_cancelled'])}")
    log.info(f"Position policy   : {report['policy']}"
             + ("" if report["policy"] == "flatten" else " (open positions were left alone)"))
    log.info(f"Positions closed  : {_count(report['positions_closed'], skipped=report['policy'] != 'flatten')}")
    log.info(f"Took              : {report['seconds']:.2f} s")
    for error in report["errors"]:
        log.error(f"NOT DONE          : {error}")
    if report["errors"]:
        log.warning("New entries are blocked regardless; the failures above need a human.")


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "kill_switch")
