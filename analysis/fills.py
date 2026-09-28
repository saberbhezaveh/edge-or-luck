"""What actually happened to a trade, defined once.

The backtester and the outcome labeller were asking the same question of the
same bars and answering it differently. The labeller required a bar whose range
contained the entry price, called it `no_fill` when none did, and watched for
the stop from the filling bar onwards. The backtester assumed every entry
filled -- at a price the market may never have traded -- and started watching
one bar later, so it could not be stopped on the bar it entered on.

Two answers to one question is worse than either answer. A backtest that counts
trades the market never gave you is measuring a strategy nobody could have run,
and comparing it afterwards with a live record scored by different rules
compares nothing. This module is that one question, and both callers ask it
here.

The rules, and why each is the pessimistic one:

* **A fill needs a bar whose range contains the entry.** An entry price is a
  price, not a wish; if the market never traded there, there was no trade.
* **Watching starts on the filling bar.** Price was inside that bar's range,
  and so was whatever else the bar did. Skipping it hands back a free bar of
  protection that nobody had.
* **A bar that could be either is a stop.** Intrabar order is unknown, so the
  worse reading is the honest one.
"""
import logging

log = logging.getLogger("analysis.fills")

PERCENT = 100.0
NO_FILL, STOP, TARGET, HORIZON = "no_fill", "stop", "target", "horizon"


def extremes(frame, reference, direction):
    """Best and worst move inside `frame`, in percent, signed by the direction."""
    if frame is None or frame.empty:
        return None, None
    up = (frame["high"].max() - reference) / reference * PERCENT
    down = (frame["low"].min() - reference) / reference * PERCENT
    if direction == "SHORT":
        up, down = -down, -up
    return float(max(up, 0.0)), float(min(down, 0.0))


def first_fill(frame, reference):
    """The first bar whose range contains `reference`, or None if none does."""
    if frame is None or frame.empty:
        return None
    touched = frame[(frame["low"] <= reference) & (frame["high"] >= reference)]
    return None if touched.empty else touched.index[0]


def resolve(frame, direction, reference, stop, target):
    """How this trade ends, over exactly the bars it is given.

    The caller decides the window -- a horizon for the labeller, a holding
    limit for the backtester -- because the window is the caller's question and
    the arithmetic is not.
    """
    long_side = direction == "LONG"
    risk = (reference - stop) if long_side else (stop - reference)

    fill = first_fill(frame, reference)
    if fill is None:
        favorable, adverse = extremes(frame, reference, direction)
        return {"exit_reason": NO_FILL, "exit_price": None, "exit_index": None,
                "fill_index": None, "bars_held": 0, "return_pct": None, "r_multiple": None,
                "max_favorable_pct": favorable, "max_adverse_pct": adverse, "correct": None,
                "last_index": frame.index[-1]}

    held = frame[frame.index >= fill]
    exit_price, exit_reason, exit_index = None, HORIZON, held.index[-1]
    for stamp, bar in held.iterrows():
        hit_stop = bar["low"] <= stop if long_side else bar["high"] >= stop
        hit_target = bar["high"] >= target if long_side else bar["low"] <= target
        if hit_stop:                                   # a bar that could be either is a stop
            exit_price, exit_reason, exit_index = stop, STOP, stamp
            break
        if hit_target:
            exit_price, exit_reason, exit_index = target, TARGET, stamp
            break
    if exit_price is None:
        exit_price = float(held["close"].iloc[-1])

    move = (exit_price - reference) if long_side else (reference - exit_price)
    favorable, adverse = extremes(held[held.index <= exit_index], reference, direction)
    return {"exit_reason": exit_reason, "exit_price": float(exit_price), "exit_index": exit_index,
            "fill_index": fill, "bars_held": int(len(held[held.index <= exit_index])),
            "return_pct": move / reference * PERCENT,
            "r_multiple": (move / risk) if risk > 0 else None,
            "max_favorable_pct": favorable, "max_adverse_pct": adverse,
            "correct": int(move > 0), "last_index": frame.index[-1]}
