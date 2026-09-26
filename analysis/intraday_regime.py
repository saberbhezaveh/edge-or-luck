"""What kind of day this is -- which is not the same question as which way the market has been going.

    python analysis/intraday_regime.py

A trend day and a range day punish opposite behaviour. On a trend day price
leaves the opening range and keeps going, and fading the break loses; on a range
day price returns to the middle all session, and chasing the break loses. The
weekly regime cannot tell them apart, because both happen inside a BULL market.

The shape of the day is read from three things, in this order of authority:

  the opening range   the first hour's high and low. Everything after is judged
                      against it: has price left, which side, and did it stay.
  the gap             where the session opened against yesterday's close.
  intraday breadth    how many members are up on the day -- optional, because
                      the shape of the day is legible from the proxy alone and
                      a single-symbol scan should not have to fetch a universe.

Before `min_minutes` of the session have passed the answer is UNKNOWN. That is
not a failure: the day genuinely has not shown itself yet, and a label invented
at 09:35 would be noise sold as information.
"""
import logging
import sys
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.config import CONFIG  # noqa: E402
from core.timestamps import now  # noqa: E402
from data.market_calendar import get_calendar  # noqa: E402
from data.multi_timeframe import MultiTimeframeDataEngine, bar_completed_at  # noqa: E402

log = logging.getLogger("analysis.intraday_regime")

INTRADAY = CONFIG["regime"]["intraday"]
PERCENT = 100.0

TREND_UP, TREND_DOWN, RANGE, REVERSAL, UNKNOWN = (
    "TREND_UP", "TREND_DOWN", "RANGE", "REVERSAL", "UNKNOWN")
GAP_UP, GAP_DOWN, NO_GAP = "GAP_UP", "GAP_DOWN", "NO_GAP"
ABOVE, INSIDE, BELOW = "ABOVE", "INSIDE", "BELOW"


def session_bars(frame, at, timeframe=None):
    """The bars of the session `at` falls in, up to and including `at`.

    The day comes from `at`, not from the last completed bar -- which is what
    this used to do, and it is a quiet and dangerous difference. Before the
    first bar of a session closes, the last completed bar belongs to the
    PREVIOUS session; taking its day handed back yesterday's shape with a full
    session's worth of minutes elapsed, so "the day has not shown itself yet"
    never fired in the minutes it was written for, and the Risk Engine sized as
    though the day were known. No bars for today yet is an honest None.
    """
    timeframe = timeframe or INTRADAY["timeframe"]
    if frame is None or len(frame) == 0:
        return None
    at = pd.Timestamp(at)
    if at.tzinfo is None:
        raise ValueError(f"refusing a naive timestamp: {at!r}")
    ends = pd.DatetimeIndex(bar_completed_at(frame.index, timeframe))
    complete = frame[ends.notna() & (ends <= at)]
    if complete.empty:
        return None
    day = at.tz_convert("America/New_York").date()
    today = complete[complete.index.tz_convert("America/New_York").date == day]
    return None if today.empty else today


def previous_close(frame, at, timeframe=None):
    """Yesterday's last traded price, from the same intraday frame."""
    timeframe = timeframe or INTRADAY["timeframe"]
    if frame is None or len(frame) == 0:
        return None
    ends = pd.DatetimeIndex(bar_completed_at(frame.index, timeframe))
    complete = frame[ends.notna() & (ends <= pd.Timestamp(at))]
    if complete.empty:
        return None
    days = complete.index.tz_convert("America/New_York").date
    earlier = complete[days < days[-1]]
    return None if earlier.empty else float(earlier["close"].iloc[-1])


def minutes_elapsed(bars, calendar=None):
    """How much of the session the bars cover, from its open."""
    calendar = calendar or get_calendar()
    day = bars.index[-1].tz_convert("America/New_York").date()
    session = calendar.session(day)
    if session is None:
        return None
    end = pd.DatetimeIndex(bar_completed_at(bars.index, INTRADAY["timeframe"]))[-1]
    return (end - pd.Timestamp(session.open)) / pd.Timedelta(minutes=1)


def opening_range(bars, minutes=None):
    """The high and low of the session's first `minutes`."""
    minutes = minutes or INTRADAY["opening_minutes"]
    opened_at = bars.index[0]
    window = bars[bars.index < opened_at + pd.Timedelta(minutes=minutes)]
    if window.empty:
        return None
    return {"high": float(window["high"].max()), "low": float(window["low"].min()),
            "bars": len(window)}


def gap(open_price, yesterday):
    if open_price is None or not yesterday:
        return {"gap_pct": None, "gap_state": UNKNOWN}
    change = PERCENT * (open_price / yesterday - 1)
    flat = INTRADAY["gap_flat_pct"]
    state = GAP_UP if change > flat else GAP_DOWN if change < -flat else NO_GAP
    return {"gap_pct": round(change, 2), "gap_state": state}


def day_shape(bars, opening, excursion=None):
    """Where price went after the opening hour, and what that makes the day.

    A break only counts once price is `trend_excursion` opening-range widths
    beyond the range, so one bar poking out is not a trend day. Breaking both
    sides is a reversal whatever the close does; breaking one side and coming
    back is a failed break, which is a range day with a story.
    """
    excursion = INTRADAY["trend_excursion"] if excursion is None else excursion
    width = opening["high"] - opening["low"]
    after = bars[bars.index >= bars.index[0] + pd.Timedelta(minutes=INTRADAY["opening_minutes"])]
    if after.empty or width <= 0:
        return {"day_type": UNKNOWN, "position": INSIDE, "broke_up": False, "broke_down": False,
                "excursion_widths": None}

    room = excursion * width
    broke_up = bool((after["high"] > opening["high"] + room).any())
    broke_down = bool((after["low"] < opening["low"] - room).any())
    last = float(after["close"].iloc[-1])
    position = ABOVE if last > opening["high"] else BELOW if last < opening["low"] else INSIDE
    beyond = (last - opening["high"]) if last > opening["high"] else (
        (last - opening["low"]) if last < opening["low"] else 0.0)

    if broke_up and broke_down:
        day_type = REVERSAL
    elif broke_up:
        day_type = TREND_UP if position == ABOVE else RANGE
    elif broke_down:
        day_type = TREND_DOWN if position == BELOW else RANGE
    else:
        day_type = RANGE
    return {"day_type": day_type, "position": position, "broke_up": broke_up,
            "broke_down": broke_down, "excursion_widths": round(beyond / width, 2)}


def intraday_breadth(members_by_symbol, at):
    """The share of members up on the day, when members were supplied."""
    up = counted = 0
    for frame in members_by_symbol.values():
        today = session_bars(frame, at)
        yesterday = previous_close(frame, at)
        if today is None or not yesterday:
            continue
        counted += 1
        up += int(float(today["close"].iloc[-1]) > yesterday)
    if counted == 0:
        return {"intraday_up_pct": None, "intraday_members": 0}
    return {"intraday_up_pct": round(PERCENT * up / counted, 2), "intraday_members": counted}


def empty(reason):
    return {"day_type": UNKNOWN, "day_reason": reason, "gap_pct": None, "gap_state": UNKNOWN,
            "opening_range_high": None, "opening_range_low": None, "opening_range_pct": None,
            "position": None, "excursion_widths": None, "session_minutes": None,
            "intraday_up_pct": None, "intraday_members": 0, "day_as_of": None}


def build_intraday_regime(proxy_bars, at=None, members=None, calendar=None):
    """The kind of day it is, from the proxy, with breadth when members are given."""
    at = now() if at is None else at
    bars = session_bars(proxy_bars, at)
    if bars is None:
        return empty("No completed bars for the current session.")

    elapsed = minutes_elapsed(bars, calendar)
    if elapsed is None:
        return empty("That day is not a trading session.")
    if elapsed < INTRADAY["min_minutes"]:
        reading = empty(f"Only {elapsed:.0f} minutes of the session have passed; "
                        f"the day has not shown itself yet.")
        reading["session_minutes"] = round(elapsed, 1)
        return reading

    opening = opening_range(bars)
    if opening is None:
        return empty("The opening range could not be measured.")

    shape = day_shape(bars, opening)
    open_price = float(bars["open"].iloc[0])
    reading = {
        "day_reason": None,
        **gap(open_price, previous_close(proxy_bars, at)),
        "opening_range_high": round(opening["high"], 2),
        "opening_range_low": round(opening["low"], 2),
        "opening_range_pct": round(PERCENT * (opening["high"] - opening["low"]) / open_price, 2),
        "session_minutes": round(elapsed, 1),
        "day_as_of": bars.index[-1].tz_convert("America/New_York").isoformat(),
        **shape,
        **intraday_breadth(members or {}, at),
    }
    reading["day_reason"] = describe(reading)
    return reading


def describe(reading):
    parts = {
        TREND_UP: "Price left the opening range upward and stayed there: a trend day up.",
        TREND_DOWN: "Price left the opening range downward and stayed there: a trend day down.",
        REVERSAL: "Price broke both sides of the opening range: a reversal day.",
        RANGE: "Price has not held a break of the opening range: a range day.",
        UNKNOWN: "The shape of the day cannot be read yet.",
    }
    text = parts[reading["day_type"]]
    if reading["gap_state"] in (GAP_UP, GAP_DOWN):
        text += f" It opened {reading['gap_pct']:+.2f}% against yesterday's close."
    if reading["intraday_members"]:
        text += f" {reading['intraday_up_pct']:.0f}% of {reading['intraday_members']} members are up on the day."
    return text


def analyze_intraday_regime(at=None, engine=None, members=None):
    """Fetch the proxy (and members, when asked) and read the shape of the day."""
    at = now() if at is None else at
    engine = engine or MultiTimeframeDataEngine()
    symbols = [INTRADAY["proxy"], *(members or [])]
    bars, errors = engine.fetch_bars_many(symbols, INTRADAY["timeframe"],
                                          days=INTRADAY["lookback_days"], mode="historical")
    for symbol, error in errors.items():
        log.warning("No intraday data for %s: %s", symbol, error)
    proxy = bars.get(INTRADAY["proxy"])
    if proxy is None:
        return empty(f"No {INTRADAY['proxy']} bars for the current session.")
    return build_intraday_regime(proxy, at,
                                 {symbol: bars[symbol] for symbol in (members or []) if symbol in bars})


def print_intraday_regime(reading):
    log.info("=" * 70)
    log.info(f"INTRADAY REGIME | {INTRADAY['proxy']}")
    log.info("=" * 70)
    log.info(f"Day type           : {reading['day_type']}")
    log.info(f"Why                : {reading['day_reason']}")
    if reading["opening_range_high"] is not None:
        log.info(f"Opening range      : {reading['opening_range_low']:.2f} - "
                 f"{reading['opening_range_high']:.2f} ({reading['opening_range_pct']:.2f}% of the open)")
        log.info(f"Now                : {reading['position']}, "
                 f"{reading['excursion_widths']:+.2f} range widths beyond")
    if reading["session_minutes"] is not None:
        log.info(f"Session elapsed    : {reading['session_minutes']:.0f} minutes")
    if reading["day_as_of"]:
        log.info(f"As of              : {reading['day_as_of']}")


def main():
    from core.config import CONFIG as _CONFIG

    print_intraday_regime(analyze_intraday_regime(members=_CONFIG["breadth"]["symbols"]))


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "intraday_regime")
