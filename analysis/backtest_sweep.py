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

from analysis.backtester import _completed_slice, simulate_trade  # noqa: E402
from analysis.mtf_alignment import build_mtf_alignment        # noqa: E402
from analysis.mtf_technical import TIMEFRAMES, analyze_timeframe  # noqa: E402
from analysis.entry_risk import build_entry_risk_plan         # noqa: E402
from core.config import CONFIG, project_path                  # noqa: E402
from data.bar_cache import BarCache, CacheKey                 # noqa: E402
from data.multi_timeframe import BAR_MINUTES, MultiTimeframeDataEngine  # noqa: E402

log = logging.getLogger("analysis.backtest_sweep")

BACKTEST = CONFIG["backtest"]
SWEEP_DIR = project_path(BACKTEST["output_dir"]) / "sweep"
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
SIGNAL_COLUMNS = ("symbol", "setup", "mtf_score", "confidence", "confidence_score",
                  "market_at_order", "entry_timestamp",
                  "direction", "signal_entry", "stop_loss", "target_2",
                  "max_favorable_pct", "max_adverse_pct", "fill_timestamp",
                  "exit_timestamp", "entry", "exit", "outcome", "bars_held",
                  "gross_pnl_per_share", "estimated_costs_per_share",
                  "net_pnl_per_share", "r_multiple")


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


def results_as_of(data, at, warmup):
    """Every timeframe analysed on the bars complete at `at`, tail-bounded."""
    daily = _completed_slice(data["1D"], "1D", at).tail(warmup)
    results = {}
    for timeframe in TIMEFRAMES:
        history = _completed_slice(data[timeframe], timeframe, at).tail(warmup)
        if history.empty:
            return None
        result = analyze_timeframe(history, timeframe, daily=daily)
        if result is None:
            return None
        results[timeframe] = result
    return results


def signal_row(symbol, plan, trade):
    """One row of a sweep: who, what the plan said, and what the market did.

    Separate from the loop so `SIGNAL_COLUMNS` can be checked against it rather
    than kept in step by hand.
    """
    return {
        "symbol": symbol.upper(), "setup": plan.get("setup"),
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
                 max_holding_bars=None, limit=None):
    """Every signal this symbol's history produces, filled or not."""
    stride = stride or BACKTEST["sweep_stride"]
    warmup = warmup or BACKTEST["warmup_bars"]
    max_holding_bars = max_holding_bars or BACKTEST["max_holding_bars"]
    data = cached_timeframes(symbol)
    if data is None:
        log.warning(f"{symbol}: no complete cache, skipped")
        return None                     # not the same answer as "swept, found nothing"

    bars = data["5Min"]
    inside = bars.index
    if start is not None:
        inside = inside[inside >= pd.Timestamp(start, tz="UTC")]
    if end is not None:
        inside = inside[inside <= pd.Timestamp(end, tz="UTC")]
    points = [stamp for position, stamp in enumerate(inside) if position % stride == 0]
    if limit:
        points = points[:limit]

    signals, busy_until = [], None
    for at in points:
        if busy_until is not None and at <= busy_until:
            continue                       # one position at a time, as live
        results = results_as_of(data, at, warmup)
        if results is None:
            continue
        plan = build_entry_risk_plan(results, build_mtf_alignment(results))
        if plan["action"] == "WAIT" or plan["risk_plan"] is None:
            continue
        index = bars.index.get_loc(at)
        trade = simulate_trade(bars, index, plan["action"], plan["risk_plan"],
                               max_holding_bars, symbol=symbol)
        if trade is None:
            continue
        signals.append(signal_row(symbol, plan, trade))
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


def estimate(symbol, stride, warmup, samples=BACKTEST["estimate_samples"]):
    """Seconds per evaluation, measured here rather than guessed."""
    data = cached_timeframes(symbol)
    if data is None:
        return None
    points = list(data["5Min"].index[-samples * stride::stride])[:samples]
    started = time.monotonic()
    for at in points:
        results_as_of(data, at, warmup)
    return (time.monotonic() - started) / max(1, len(points))


def main():
    from core.logging_setup import setup_logging

    parser = argparse.ArgumentParser(description="Backtest every cached symbol.")
    parser.add_argument("--symbols", default=None, help="comma-separated; default every cached one")
    parser.add_argument("--start", default=None)
    parser.add_argument("--end", default=None)
    parser.add_argument("--stride", type=int, default=BACKTEST["sweep_stride"],
                        help="evaluate every Nth 5Min bar (12 = hourly)")
    parser.add_argument("--warmup", type=int, default=BACKTEST["warmup_bars"])
    parser.add_argument("--workers", type=int, default=max(1, (os.cpu_count() or 1) - 1))
    parser.add_argument("--limit", type=int, default=None, help="evaluations per symbol, for a trial")
    parser.add_argument("--out", default=None,
                        help=f"where the per-symbol files go; default {SWEEP_DIR}. "
                             "Point a trial run somewhere else so its short files are never "
                             "mistaken for finished ones.")
    parser.add_argument("--estimate", action="store_true", help="measure and print the cost, run nothing")
    arguments = parser.parse_args()
    setup_logging()

    folder = project_path(CONFIG["cache"]["dir"]) / f"{BACKTEST.get('sweep_feed', 'sip')}_" \
                                                    f"{BACKTEST.get('sweep_adjustment', 'all')}" / "5Min"
    symbols = ([s.strip().upper() for s in arguments.symbols.split(",")] if arguments.symbols
               else sorted(path.stem for path in folder.glob("*.parquet")))

    log.info("=" * 70)
    log.info(f"BACKTEST SWEEP | {len(symbols)} symbols | every {arguments.stride} bars "
             f"({arguments.stride * MINUTES_PER_BAR} minutes)")
    log.info("=" * 70)

    aliased = aliasing(arguments.stride)
    if aliased:
        log.warning(f"SAMPLING: {aliased}")
    per_evaluation = estimate(symbols[0], arguments.stride, arguments.warmup)
    if per_evaluation is None:
        log.error(f"no cached history for {symbols[0]}")
        return
    sample = cached_timeframes(symbols[0])["5Min"]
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

    destination = Path(arguments.out) if arguments.out else SWEEP_DIR
    if arguments.limit and destination == SWEEP_DIR:
        log.warning(f"--limit writes short files into {destination}; a later full run would skip "
                    f"those symbols. Pass --out to keep a trial separate.")
    options = {"start": arguments.start, "end": arguments.end, "stride": arguments.stride,
               "warmup": arguments.warmup, "limit": arguments.limit}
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
