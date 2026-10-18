"""The same rules, over every symbol we have history for.

    python analysis/backtest_sweep.py --estimate
    python analysis/backtest_sweep.py --stride 36 --workers 8

Four trades in ten days is not evidence of anything (known issue 7 in the
README). This runs the entry rules across the whole cached universe -- 31
symbols, two years of 5Min bars -- so there are enough outcomes to argue with.

Three things decide whether that is even possible, and all three were measured
rather than assumed:

* **One evaluation costs about 1.2 seconds, and shortening the history does
  not help.** The cost is roughly 219 column assignments into a DataFrame per
  timeframe, so it scales with the number of indicators, not the number of
  bars: a 500-bar window and a 2,000-bar window cost the same. Rewriting seven
  indicator engines that gate G1 already validated is not a price worth paying
  for a task about gathering data, so the lever here is parallelism.
* **A bounded warmup is numerically safe.** Over a 2,000-bar tail every
  indicator matched the full-history value to eleven significant figures --
  EMA200 differed by 7e-9 -- because an EMA's memory of the distant past is
  not measurable at that distance.
* **The bars come from the local cache, not from Alpaca.** Two years across 31
  symbols is already on disk; asking for it again would be slow, rate-limited,
  and no more true.

Evaluating every bar is not affordable, so the sweep samples every Nth one --
see `clock_times` and `aliasing` for the arithmetic that decides whether a given
stride still covers the trading day or only ever looks at a few moments of it.

Each symbol writes its own file and is skipped if that file exists, so a run
can be interrupted and resumed. An estimate is printed before any long run,
because a batch whose length nobody knows is a batch nobody starts.
"""
import argparse
import logging
import os
import sys
import time
from math import gcd
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import pandas as pd                                          # noqa: E402

from analysis import costs                                    # noqa: E402
from analysis.backtester import measured_cost, simulate_trade  # noqa: E402
from core.decide import DAILY, decide, results_at              # noqa: E402
from core.config import CONFIG, project_path                  # noqa: E402
from data.bar_cache import BarCache, CacheKey                 # noqa: E402
from data.multi_timeframe import (BAR_MINUTES, MultiTimeframeDataEngine,  # noqa: E402
                                  bar_completed_at)

log = logging.getLogger("analysis.backtest_sweep")

# Both live in analysis.paths, which imports config and nothing else, so that
# reading SWEEP_DIR does not require importing this module and everything it
# pulls in behind it. Re-exported here because this is where callers look.
from analysis.paths import BACKTEST, SWEEP_DIR  # noqa: E402,F401
CACHED = ("1D", "15Min", "5Min", "1Min")

# The session's shape, read from the one place that already states it -- the
# volatility table, which core/signal.py reads for the same reason: two copies
# of "how long is a session" is how they come to disagree.
BARS_PER_SESSION = int(CONFIG["volatility"]["bars_per_session"]["5Min"])   # 78: 09:30-16:00
MINUTES_PER_BAR = BAR_MINUTES["5Min"]
MAX_CLOCK_GAP_BARS = BACKTEST["max_clock_gap_bars"]

# What one row of a sweep is. Written down so a symbol that produced no signals
# still says so in the same shape as one that did -- a column-less file is a
# file nothing can be concatenated with, and it cannot be told apart from a
# symbol we never managed to sweep.
SIGNAL_COLUMNS = ("symbol", "resolution", "setup", "mtf_score", "confidence",
                  "confidence_score", "market_at_order", "entry_timestamp",
                  "direction", "signal_entry", "stop_loss", "target_2",
                  "max_favorable_pct", "max_adverse_pct", "fill_timestamp",
                  "exit_timestamp", "entry", "exit", "outcome", "bars_held",
                  "gross_pnl_per_share", "estimated_costs_per_share",
                  "net_pnl_per_share", "r_multiple")

INTRADAY = "5Min"
# What changes with the holding horizon, and NOTHING else changes. The decision
# is `core.decide.decide` either way, on the same six timeframes; what a
# resolution picks is (a) which frame the trade is resolved on, (b) how long a
# holding limit is counted in, (c) when the decision is taken relative to the
# signal bar, and (d) where each leg of the cost lands in the session.
#
# (d) is the part that cannot be left to the data: a 5Min stamp says where in
# the session it is, a daily stamp is midnight and says nothing. A decision at
# one session's close fills at the NEXT session's open -- the widest book of the
# day at 2.79x -- and its exit lands wherever a stop, a target or the holding
# limit puts it, which a daily bar cannot resolve, so the plain spread is the
# honest reading for that leg.
#
# (c) differs between the two and is NOT being unified here: see
# `decision_moment`.
#
# (e) the timeframe the entry, stop and targets are read off, because the stop
# geometry has to travel with the horizon. Holding a 5Min-level plan for twenty
# sessions resolved in ONE session at the median -- a 0.2% stop is inside the
# first daily bar's range, so the horizon was nominal.
RESOLUTIONS = {
    INTRADAY: {"holding": "max_holding_bars", "folder": "sweep",
               "entry_bucket": None, "exit_bucket": None, "levels": None},
    DAILY: {"holding": "max_holding_sessions", "folder": "sweep_daily",
            "entry_bucket": costs.FIRST, "exit_bucket": costs.REST, "levels": DAILY},
}


def resolution_dir(resolution):
    """Each horizon's signals in their own folder, because mixing them averages
    two different strategies into one number and nothing in the file says so."""
    return project_path(BACKTEST["output_dir"]) / RESOLUTIONS[resolution]["folder"]


def decision_moment(index, position, resolution):
    """When the decision behind the signal bar at `position` is taken.

    The two resolutions differ by design, and the difference is written here
    rather than left implicit in two loops:

    * **Intraday** decides at the signal bar's own OPEN stamp, so
      `completed_bars` hands back history ending one bar EARLIER than the signal
      bar. `simulate_trade` then fills from the bar after it. That is one bar of
      slack more than `simulate_trade`'s docstring claims, and it is how every
      number in phases 7 and 8 was produced. It is conservative -- it withholds
      information we did have, never adds information we did not -- so it is
      reported here and left alone. Changing it re-dates five years of results,
      which is its own task, not a side effect of this one.
    * **Daily** decides when the signal bar COMPLETES, which for a daily bar is
      its session close, and fills at the next session's open. One session of
      slack; two would be absurd.
    """
    if resolution == DAILY:
        return bar_completed_at(index, DAILY)[position]
    return index[position]


def cached_timeframes(symbol, feed=None, adjustment=None, cache=None):
    """The six timeframes for one symbol, from disk. Returns None if incomplete."""
    feed = feed or BACKTEST.get("sweep_feed", "sip")
    adjustment = adjustment or BACKTEST.get("sweep_adjustment", "all")
    cache = cache or BarCache()
    data = {}
    for timeframe in CACHED:
        frame, _ = cache.load(CacheKey(symbol.upper(), timeframe, feed, adjustment))
        if frame is None or frame.empty:
            return None
        data[timeframe] = (frame if timeframe == "1D"
                           else MultiTimeframeDataEngine.filter_regular_session(frame))
    # Built the way the live engine builds them, not a second way that happens
    # to agree: 1H from 15Min anchored at the open, 4H from 1H at the session
    # split. (Checked once against aggregating 15Min straight to 240 minutes --
    # 1,007 blocks of AAPL matched to the cent -- but agreeing today is not the
    # same as being the same code.)
    data["1H"] = MultiTimeframeDataEngine.aggregate_session_bars(data["15Min"], BAR_MINUTES["1H"])
    data["4H"] = MultiTimeframeDataEngine.build_4h_from_1h(data["1H"])
    return data


def signal_row(symbol, plan, trade, resolution=INTRADAY):
    """One row of a sweep: who, what the plan said, and what the market did.

    Separate from the loop so `SIGNAL_COLUMNS` can be checked against it rather
    than kept in step by hand.
    """
    return {
        "symbol": symbol.upper(), "resolution": resolution, "setup": plan.get("setup"),
        "mtf_score": plan["mtf"]["MTF_Alignment_Score"],
        "confidence": plan["mtf"]["confidence"],
        # The NUMBER behind the label, not just the label. Recorded because
        # phase 4's confidence-calibration task asks whether a signal said to be
        # 70% sure is right 70% of the time, and a label cannot answer that:
        # the five years already on disk hold two values, MODERATE and HIGH,
        # which is not a curve. One column here is cheap; finding out it was
        # missing when the question is finally asked costs a five-hour sweep.
        "confidence_score": plan["mtf"]["confidence_score"],
        **{key: value for key, value in trade.items() if key != "plan"},
    }


def sweep_symbol(symbol, start=None, end=None, stride=None, warmup=None,
                 max_holding_bars=None, limit=None, resolution=INTRADAY):
    """Every signal this symbol's history produces, filled or not.

    `resolution` is the holding horizon, and it is a parameter rather than a
    second function because the decision must not fork: `decide` is called the
    same way on the same six timeframes whichever horizon is being measured. A
    daily-horizon backtest that went through its own copy of this loop would be
    measuring a strategy nobody runs, which is the mistake `core/decide.py`
    exists to have stopped.
    """
    if resolution not in RESOLUTIONS:
        raise ValueError(f"unknown resolution {resolution!r}; known: {sorted(RESOLUTIONS)}")
    rules = RESOLUTIONS[resolution]
    stride = stride or BACKTEST["sweep_stride" if resolution == INTRADAY else "sweep_stride_daily"]
    warmup = warmup or BACKTEST["warmup_bars"]
    holding = max_holding_bars or BACKTEST[rules["holding"]]
    data = cached_timeframes(symbol)
    if data is None:
        log.warning(f"{symbol}: no complete cache, skipped")
        return None                     # not the same answer as "swept, found nothing"

    bars = data[resolution]
    positions = range(len(bars.index))
    if start is not None:
        positions = [p for p in positions if bars.index[p] >= pd.Timestamp(start, tz="UTC")]
    if end is not None:
        positions = [p for p in positions if bars.index[p] <= pd.Timestamp(end, tz="UTC")]
    positions = [p for order, p in enumerate(positions) if order % stride == 0]
    if limit:
        positions = positions[:limit]

    # Built once per symbol, not once per trade: the buckets are a property of
    # the horizon, and a closure rebuilt in the loop was how the old flat rate
    # went unnoticed for months.
    cost = measured_cost(symbol, rules["entry_bucket"], rules["exit_bucket"])

    signals, busy_until = [], None
    for position in positions:
        at = decision_moment(bars.index, position, resolution)
        if at is pd.NaT:
            continue                       # a bar outside any session has no close
        if busy_until is not None and at <= busy_until:
            continue                       # one position at a time, as live
        plan = decide(data, at, warmup, level_timeframe=rules["levels"])
        if plan is None:
            continue
        if plan["action"] == "WAIT" or plan["risk_plan"] is None:
            continue
        trade = simulate_trade(bars, position, plan["action"], plan["risk_plan"],
                               holding, symbol=symbol, cost=cost)
        if trade is None:
            continue
        signals.append(signal_row(symbol, plan, trade, resolution))
        busy_until = trade["exit_timestamp"]
    return signals


def _worker(job):
    """One symbol, into its own file. Named so a resumed run can skip it.

    A trial run (`--limit`) must be able to write somewhere else, because a
    truncated AAPL.parquet sitting in the real folder is indistinguishable from
    a finished one and the full run would skip it -- a silent hole in the
    evidence, which is worse than no evidence.
    """
    symbol, options, destination = job
    path = Path(destination) / f"{symbol.upper()}.parquet"
    if path.exists():
        return symbol, "skipped", 0
    started = time.monotonic()
    signals = sweep_symbol(symbol, **options)
    if signals is None:
        # No file. A symbol we could not sweep must not look swept: the next run
        # skips whatever has a file, so writing one here would put a silent hole
        # in the evidence and call it done.
        return symbol, "no cache", 0
    path.parent.mkdir(parents=True, exist_ok=True)
    frame = pd.DataFrame(signals) if signals else pd.DataFrame(columns=list(SIGNAL_COLUMNS))
    frame.to_parquet(path)
    return symbol, f"{time.monotonic() - started:.0f}s", len(signals)


def clock_times(stride, bars_per_session=BARS_PER_SESSION):
    """How many distinct times of day a stride lands on, and how far apart.

    Sampling every `stride`-th bar lands on the offsets 0, stride, 2*stride ...
    which modulo the session length are exactly the multiples of
    gcd(stride, bars_per_session). So the sampled clock times are always evenly
    spaced, that gcd is the gap between them in bars, and their count is the
    session divided by it. This is arithmetic, not a heuristic.
    """
    if stride <= 0:
        return None
    gap = gcd(stride, bars_per_session)
    return {"times": bars_per_session // gap, "gap_bars": gap}


def aliasing(stride, bars_per_session=BARS_PER_SESSION, max_gap=MAX_CLOCK_GAP_BARS):
    """A warning when a stride samples too few times of day, otherwise None.

    A stride of 78 evaluates once a day and always at the open, so whatever it
    measures is a fact about 09:30 rather than about the strategy. The trap is
    real but it is not the one the first version of this function described: it
    refused any stride dividing 78 evenly, which condemned a stride of 6 (which
    lands on thirteen times of day, half an hour apart -- perfectly even
    coverage) and cleared a stride of 12 as "drifting" when in fact 12 shares a
    factor of 6 with 78 and also lands on exactly thirteen times of day. Only
    the greatest common divisor answers the question.
    """
    shape = clock_times(stride, bars_per_session)
    if shape is None or shape["gap_bars"] <= max_gap:
        return None
    return (f"a stride of {stride} only ever lands on {shape['times']} time(s) of day, "
            f"{shape['gap_bars'] * MINUTES_PER_BAR} minutes apart, so the result would "
            f"describe those moments rather than the strategy. Pick a stride whose greatest "
            f"common divisor with {bars_per_session} is at most {max_gap}: a stride of 12 "
            f"lands on thirteen times of day, half an hour apart.")


def estimate(symbol, stride, warmup, samples=BACKTEST["estimate_samples"],
             resolution=INTRADAY):
    """Seconds per evaluation, measured here rather than guessed."""
    data = cached_timeframes(symbol)
    if data is None:
        return None
    index = data[resolution].index
    positions = list(range(len(index)))[-samples * stride::stride][:samples]
    moments = [decision_moment(index, position, resolution) for position in positions]
    started = time.monotonic()
    for at in [moment for moment in moments if moment is not pd.NaT]:
        results_at(data, at, warmup)
    return (time.monotonic() - started) / max(1, len(moments))


def main():
    from core.logging_setup import setup_logging

    parser = argparse.ArgumentParser(description="Backtest every cached symbol.")
    parser.add_argument("--symbols", default=None, help="comma-separated; default every cached one")
    parser.add_argument("--start", default=None)
    parser.add_argument("--end", default=None)
    parser.add_argument("--resolution", default=INTRADAY, choices=sorted(RESOLUTIONS),
                        help="the holding horizon: 5Min bars, or 1D sessions")
    parser.add_argument("--stride", type=int, default=None,
                        help="evaluate every Nth bar of the resolution (12 = hourly on 5Min)")
    parser.add_argument("--warmup", type=int, default=BACKTEST["warmup_bars"])
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 1) - 1))
    parser.add_argument("--limit", type=int, default=None, help="evaluations per symbol, for a trial")
    parser.add_argument("--out", default=None,
                        help="where the per-symbol files go; default is the folder for the "
                             "chosen resolution. Point a trial run somewhere else so its short "
                             "files are never mistaken for finished ones.")
    parser.add_argument("--estimate", action="store_true", help="measure and print the cost, run nothing")
    arguments = parser.parse_args()
    setup_logging()
    resolution = arguments.resolution
    rules = RESOLUTIONS[resolution]
    if arguments.stride is None:
        arguments.stride = BACKTEST["sweep_stride" if resolution == INTRADAY
                                    else "sweep_stride_daily"]
    default_destination = resolution_dir(resolution)

    folder = project_path(CONFIG["cache"]["dir"]) / f"{BACKTEST.get('sweep_feed', 'sip')}_" \
                                                    f"{BACKTEST.get('sweep_adjustment', 'all')}" / "5Min"
    symbols = ([s.strip().upper() for s in arguments.symbols.split(",")] if arguments.symbols
               else sorted(path.stem for path in folder.glob("*.parquet")))

    spacing = (f"{arguments.stride * MINUTES_PER_BAR} minutes" if resolution == INTRADAY
               else f"{arguments.stride} session{'' if arguments.stride == 1 else 's'}")
    log.info("=" * 70)
    log.info(f"BACKTEST SWEEP | {resolution} | {len(symbols)} symbols | "
             f"every {arguments.stride} bars ({spacing})")
    log.info(f"holding limit {BACKTEST[rules['holding']]} {resolution} bars | "
             f"cost legs entry={rules['entry_bucket'] or 'from the stamp'} "
             f"exit={rules['exit_bucket'] or 'from the stamp'}")
    log.info("=" * 70)

    # Clock aliasing is a question about times of day, which only the intraday
    # sweep samples. One evaluation per session cannot land on a few moments of
    # the day because it lands on exactly one by construction: the close.
    if resolution == INTRADAY:
        aliased = aliasing(arguments.stride)
        if aliased:
            log.warning(f"SAMPLING: {aliased}")
    per_evaluation = estimate(symbols[0], arguments.stride, arguments.warmup,
                              resolution=resolution)
    if per_evaluation is None:
        log.error(f"no cached history for {symbols[0]}")
        return
    sample = cached_timeframes(symbols[0])[resolution]
    points = len(sample.index[::arguments.stride])
    total = points * len(symbols) * per_evaluation
    log.info(f"Cost per evaluation : {per_evaluation:.2f} s (measured on {symbols[0]})")
    log.info(f"Evaluations         : {points:,} per symbol, {points * len(symbols):,} in total")
    log.info(f"Estimated wall time : {total / 3600:.1f} h on one core, "
             f"{total / 3600 / arguments.workers:.1f} h on {arguments.workers}")
    if arguments.estimate:
        log.info("Nothing was run. Drop --estimate to start; each symbol is skipped if its "
                 "file already exists, so an interrupted run resumes.")
        return

    from concurrent.futures import ProcessPoolExecutor

    destination = Path(arguments.out) if arguments.out else default_destination
    if arguments.limit and destination == default_destination:
        log.warning(f"--limit writes short files into {destination}; a later full run would skip "
                    f"those symbols. Pass --out to keep a trial separate.")
    options = {"start": arguments.start, "end": arguments.end, "stride": arguments.stride,
               "warmup": arguments.warmup, "limit": arguments.limit, "resolution": resolution}
    started, found = time.monotonic(), 0
    with ProcessPoolExecutor(max_workers=arguments.workers) as pool:
        for symbol, took, count in pool.map(_worker, [(s, options, destination) for s in symbols]):
            found += count
            log.info(f"  {symbol:6} {took:>8}  {count:>5} signals")
    log.info("-" * 70)
    log.info(f"{found:,} signals from {len(symbols)} symbols in "
             f"{(time.monotonic() - started) / 60:.1f} minutes -> {destination}")


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "backtest_sweep")
