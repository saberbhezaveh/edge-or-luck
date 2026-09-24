"""How many names are doing well -- not how far the index moved.

    python analysis/breadth.py

An index can rise while most of its members fall: a handful of very large
companies can carry it alone. Breadth is the instrument for that question, and
it is the only one that answers it, because a cap-weighted index and the
sectors measured against it both hide the same thing. (The sector table makes
this concrete: SPY is cap-weighted and Technology is roughly a third of it, so
when Technology leads hard, almost every other sector is "lagging" by
arithmetic. Ten sectors lagging is one signal seen ten times; breadth is a
different signal.)

Two readings, both counted over the members rather than weighted:

  above the average   the share of members trading above their own 50- and
                      200-session moving averages
  advance / decline   how many rose and how many fell on the last session, and
                      the running total of that difference

**The honest limit**: this project has no S&P 500 member list yet (phase 16
builds one). Breadth is therefore measured over the individual stocks of the
research universe, and every reading carries the universe's name and the number
of members counted, so a sixteen-name figure can never be mistaken for the
five-hundred-name one.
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
from data.multi_timeframe import MultiTimeframeDataEngine, completed_bars  # noqa: E402

log = logging.getLogger("analysis.breadth")

BREADTH = CONFIG["breadth"]
MEMBERS = list(BREADTH["symbols"])
PERIODS = list(BREADTH["ma_periods"])
PERCENT = 100.0

WIDENING, NARROWING, STEADY, UNKNOWN = "WIDENING", "NARROWING", "STEADY", "UNKNOWN"


def closes(frame, at):
    usable = completed_bars(frame, at)
    return None if usable is None else usable["close"]


def above_average(closes_by_symbol, period):
    """The share of members trading above their own `period`-session average.

    A member without `period` closed sessions is not counted either way: it is
    absent from the question, not evidence for one side of it.
    """
    above = counted = 0
    for series in closes_by_symbol.values():
        if series is None or len(series) < period:
            continue
        average = series.tail(period).mean()
        counted += 1
        above += int(series.iloc[-1] > average)
    if counted == 0:
        return None, 0
    return round(PERCENT * above / counted, 2), counted


def advance_decline(closes_by_symbol):
    """How many members rose and how many fell on their last closed session."""
    advancers = decliners = unchanged = 0
    for series in closes_by_symbol.values():
        if series is None or len(series) < 2:
            continue
        change = series.iloc[-1] - series.iloc[-2]
        advancers += int(change > 0)
        decliners += int(change < 0)
        unchanged += int(change == 0)
    counted = advancers + decliners + unchanged
    ratio = None if decliners == 0 else round(advancers / decliners, 2)
    return {"advancers": advancers, "decliners": decliners, "unchanged": unchanged,
            "advance_decline_ratio": ratio, "members_counted": counted}


def advance_decline_line(closes_by_symbol, sessions):
    """The running total of (advancers - decliners) over the last `sessions`."""
    frame = pd.DataFrame({symbol: series for symbol, series in closes_by_symbol.items()
                          if series is not None and len(series) > 1})
    if frame.empty:
        return None
    changes = frame.diff().tail(sessions)
    net = (changes > 0).sum(axis=1) - (changes < 0).sum(axis=1)
    return int(net.sum())


def _share_history(closes_by_symbol, period, sessions):
    """The share-above-average as it stood `sessions` ago, for comparison."""
    older = {symbol: None if series is None or len(series) <= sessions else series.iloc[:-sessions]
             for symbol, series in closes_by_symbol.items()}
    return above_average(older, period)[0]


def breadth_trend(share_now, share_before, benchmark_return):
    """Is the market carrying more names with it, or fewer?

    The reading that matters is the disagreement: the index up while the share
    of members above their average falls means the rise is being carried by
    fewer and fewer names.
    """
    if share_now is None or share_before is None or benchmark_return is None:
        return UNKNOWN
    change = share_now - share_before
    if benchmark_return > 0 and change < 0:
        return NARROWING
    if benchmark_return > 0 and change > 0:
        return WIDENING
    if benchmark_return < 0 and change > 0:
        return WIDENING
    return STEADY


def build_breadth(closes_by_symbol, benchmark=None, universe=None):
    """Every breadth reading, with the universe it was counted over."""
    universe = universe or BREADTH["universe"]
    sessions = BREADTH["trend_sessions"]
    reading = {"breadth_universe": universe, "breadth_members": 0,
               "breadth_as_of": None, "breadth_trend": UNKNOWN}
    for period in PERIODS:
        reading[f"above_ma{period}_pct"] = None

    measurable = {symbol: series for symbol, series in closes_by_symbol.items() if series is not None}
    counted_any = 0
    for period in PERIODS:
        share, counted = above_average(measurable, period)
        reading[f"above_ma{period}_pct"] = share
        counted_any = max(counted_any, counted)
    reading["breadth_members"] = counted_any

    if counted_any < BREADTH["min_members"]:
        log.debug("only %d measurable members; no breadth reading", counted_any)
        return reading

    reading.update(advance_decline(measurable))
    reading["advance_decline_line"] = advance_decline_line(measurable, sessions)
    reading["breadth_as_of"] = max(
        series.index[-1] for series in measurable.values()
    ).tz_convert("America/New_York").date().isoformat()

    shortest = min(PERIODS)
    benchmark_return = None
    if benchmark is not None and len(benchmark) > sessions:
        benchmark_return = round(PERCENT * (benchmark.iloc[-1] / benchmark.iloc[-1 - sessions] - 1), 2)
    reading["benchmark_return_pct"] = benchmark_return
    reading["breadth_change_pct"] = None
    before = _share_history(measurable, shortest, sessions)
    if before is not None and reading[f"above_ma{shortest}_pct"] is not None:
        reading["breadth_change_pct"] = round(reading[f"above_ma{shortest}_pct"] - before, 2)
    reading["breadth_trend"] = breadth_trend(reading[f"above_ma{shortest}_pct"], before, benchmark_return)
    return reading


def analyze_breadth(at=None, engine=None):
    """Fetch daily bars for the members and the benchmark, then count."""
    at = now() if at is None else at
    engine = engine or MultiTimeframeDataEngine()
    symbols = [BREADTH["benchmark"], *MEMBERS]
    bars, errors = engine.fetch_bars_many(symbols, "1D", days=BREADTH["lookback_days"], mode="historical")
    for symbol, error in errors.items():
        log.warning("No breadth data for %s: %s", symbol, error)
    members = {symbol: closes(bars.get(symbol), at) for symbol in MEMBERS}
    return build_breadth(members, closes(bars.get(BREADTH["benchmark"]), at))


def print_breadth(reading):
    log.info("=" * 70)
    log.info(f"MARKET BREADTH | {reading['breadth_universe']}")
    log.info("=" * 70)
    if not reading["breadth_members"]:
        log.info("No member could be counted.")
        return
    log.info(f"Members counted    : {reading['breadth_members']}")
    for period in PERIODS:
        share = reading.get(f"above_ma{period}_pct")
        log.info(f"Above MA{period:<3}        : "
                 + ("n/a" if share is None else f"{share:.1f}%"))
    if reading.get("advance_decline_ratio") is not None:
        log.info(f"Advance / Decline  : {reading['advancers']} up, {reading['decliners']} down "
                 f"(ratio {reading['advance_decline_ratio']:.2f})")
    if reading.get("advance_decline_line") is not None:
        log.info(f"A/D line ({BREADTH['trend_sessions']} sessions): {reading['advance_decline_line']:+d}")
    if reading.get("benchmark_return_pct") is not None:
        log.info(f"{BREADTH['benchmark']} over {BREADTH['trend_sessions']} sessions : "
                 f"{reading['benchmark_return_pct']:+.2f}%, "
                 f"breadth {reading['breadth_change_pct']:+.2f} points -> {reading['breadth_trend']}")
    log.info(f"As of              : {reading['breadth_as_of']}")


def main():
    print_breadth(analyze_breadth())


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "breadth")
