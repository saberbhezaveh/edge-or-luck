"""When the session allows a trade, and when the clock alone refuses one.

    python risk/session_rules.py

Two rules here are structural and one deliberately is not.

**Outside regular hours, nothing.** Every number this system produces is built
from RTH bars -- VWAP resets at 09:30, the opening range is the first hour, the
volume profile is a time-of-day profile. A decision taken at 04:00 would be
made from instruments that do not describe 04:00.

**Near the bell, no new entry.** A position opened in the last minutes cannot
be managed: it is either flattened at the close or carried overnight, and there
is no overnight policy. The window is the flatten window plus working room, so
that an entry is never opened into its own forced exit.

**At the open, no ban -- half size.** This was measured rather than assumed.
Over two sessions every entry signal the engine produced was already on within
two minutes of the open, because the score comes from the daily and 4H
structure, which does not change when the bell rings. A time ban would not
filter a bad signal; it would postpone a decision that was already made, and
the real opening risk -- the spread -- is filtered directly elsewhere.

What IS true at the open is that `analysis/intraday_regime` cannot say what
kind of day it is for the first `min_minutes`, and a trend day and a range day
punish opposite behaviour. So the rule is not "the first hour" but **"the day
type is unknown"**, which happens to be true for the first hour. Tying the rule
to its reason rather than to the clock keeps it right on a day when the reading
is missing for some other cause.
"""
import argparse
import logging
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import pandas as pd                                     # noqa: E402

from core.config import CONFIG                          # noqa: E402
from core.timestamps import minutes_between, moment, now  # noqa: E402
from data.market_calendar import EASTERN, get_calendar  # noqa: E402

log = logging.getLogger("risk.session_rules")

RULES = CONFIG["session"]["rules"]
CLOSED, OPENING, CORE, CLOSING = "CLOSED", "OPENING", "CORE", "CLOSING"


def session_window(at=None, calendar=None, day_type=None):
    """Where in the session `at` falls, on that day's real hours.

    The close is read from the calendar, never assumed to be 16:00: about three
    days a year the market shuts at 13:00, and a rule measured backwards from
    the wrong bell would let a trade through exactly on the thin days.
    """
    at = moment(at or now())
    calendar = calendar or get_calendar()
    eastern = at.tz_convert(EASTERN)
    session = calendar.session(eastern.date())
    if session is None:
        return {"phase": CLOSED, "is_trading_day": False, "is_open": False,
                "minutes_since_open": None, "minutes_to_close": None,
                "early_close": False, "day_type": day_type}

    opened, closes = pd.Timestamp(session.open), pd.Timestamp(session.close)
    is_open = opened <= eastern < closes
    since = minutes_between(opened, eastern)
    remaining = minutes_between(eastern, closes)
    if not is_open:
        phase = CLOSED
    elif remaining <= float(RULES["no_entry_minutes_before_close"]):
        phase = CLOSING
    elif day_type in (None, "UNKNOWN"):
        phase = OPENING
    else:
        phase = CORE
    return {"phase": phase, "is_trading_day": True, "is_open": is_open,
            "minutes_since_open": since, "minutes_to_close": remaining,
            "early_close": session.is_early_close, "day_type": day_type}


def entry_refusal(state):
    """A sentence when the clock alone forbids a new entry, else None."""
    if not state:
        return None
    if not state["is_trading_day"]:
        return "the market is not open today."
    if not state["is_open"]:
        return "this is outside regular trading hours, and every number here is built from them."
    if state["phase"] == CLOSING:
        return (f"only {state['minutes_to_close']:.0f} minutes to the close"
                + (" (early close)" if state["early_close"] else "")
                + f": a position opened now would be flattened before it could work.")
    return None


def flatten_due(state):
    """True once open positions should be closed for the day."""
    if not state or not state["is_open"]:
        return False
    return state["minutes_to_close"] <= float(RULES["flatten_minutes_before_close"])


def main():
    from core.logging_setup import setup_logging

    parser = argparse.ArgumentParser(description="Where the session stands right now.")
    parser.add_argument("--at", default=None, help="an ISO moment instead of now")
    arguments = parser.parse_args()
    setup_logging()

    state = session_window(pd.Timestamp(arguments.at) if arguments.at else None)
    log.info("=" * 70)
    log.info("SESSION RULES")
    log.info("=" * 70)
    log.info(f"Phase             : {state['phase']}"
             + ("  (early close today)" if state["early_close"] else ""))
    log.info(f"Trading day       : {state['is_trading_day']}   open now: {state['is_open']}")
    if state["is_open"]:
        log.info(f"Since the open    : {state['minutes_since_open']:.0f} min")
        log.info(f"To the close      : {state['minutes_to_close']:.0f} min")
    log.info(f"Flatten now       : {flatten_due(state)}")
    refusal = entry_refusal(state)
    log.info(f"New entries       : {'REFUSED -- ' + refusal if refusal else 'allowed'}")


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "session_rules")
