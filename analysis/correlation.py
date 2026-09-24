"""How much the things we might trade are really the same trade.

    python analysis/correlation.py

Two positions in names that move together are not two positions. The risk
engine of phase 6 needs this to stop the portfolio from holding one bet in
several costumes -- the scan of 2026-09-16 wanted twenty-two short positions at
once, and nearly all of them were the same short.

Measured on daily **log returns**, not prices: correlating price levels would
mostly measure that both went up over the year, which is not the question.

Three readings:

  matrix               every pair, over the last `window_sessions` returns
  clusters             groups where each name is tied to at least one other at
                       or above `pair_high`; inside a cluster, sizing should
                       treat the members as one position
  average correlation  one number for the whole universe. When it rises,
                       diversification is failing everywhere at once, which is
                       itself a market state worth recording.

A pair without enough overlapping history is left unmeasured rather than
assumed to be uncorrelated -- the assumption that would understate risk.
"""
import logging
import sys
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.config import CONFIG  # noqa: E402
from core.timestamps import now  # noqa: E402
from data.multi_timeframe import MultiTimeframeDataEngine, completed_bars  # noqa: E402

log = logging.getLogger("analysis.correlation")

CORRELATION = CONFIG["correlation"]
UNIVERSE = list(CONFIG["history"]["symbols"])
PERCENT = 100.0
LOW, NORMAL, HIGH, UNKNOWN = "LOW", "NORMAL", "HIGH", "UNKNOWN"


def log_returns(closes):
    """Daily log returns; the first one is dropped, it has no yesterday."""
    if closes is None or len(closes) < 2:
        return None
    returns = np.log(closes / closes.shift(1))
    return returns.iloc[1:]


def matrix(closes_by_symbol, window=None, min_sessions=None):
    """Pairwise correlation of daily log returns over the last `window` sessions."""
    window = window or CORRELATION["window_sessions"]
    min_sessions = min_sessions or CORRELATION["min_sessions"]
    columns = {symbol: log_returns(closes) for symbol, closes in closes_by_symbol.items()}
    columns = {symbol: series for symbol, series in columns.items() if series is not None}
    if len(columns) < 2:
        return None
    frame = pd.DataFrame(columns).tail(window)
    result = frame.corr(min_periods=min_sessions)
    return None if result.isna().all().all() else result


def _upper(values):
    """Every pair once: the upper triangle, without the diagonal."""
    if values is None:
        return pd.Series(dtype="float64")
    mask = np.triu(np.ones(values.shape, dtype=bool), k=1)
    return values.where(mask).stack()


def average_correlation(values):
    pairs = _upper(values).dropna()
    return None if pairs.empty else round(float(pairs.mean()), 3)


def state(average):
    if average is None:
        return UNKNOWN
    thresholds = CORRELATION["market_thresholds"]
    if average >= thresholds["high"]:
        return HIGH
    if average <= thresholds["low"]:
        return LOW
    return NORMAL


def closest_pairs(values, count=None):
    """The most tightly linked pairs, strongest first."""
    pairs = _upper(values).dropna().sort_values(ascending=False)
    count = CORRELATION["top_pairs"] if count is None else count
    return [{"pair": [left, right], "correlation": round(float(value), 3)}
            for (left, right), value in pairs.head(count).items()]


def clusters(values, threshold=None):
    """Groups joined by any link at or above `threshold`, largest first.

    A chain counts: if A moves with B and B moves with C, all three belong to
    one group even when A and C are not directly linked. For sizing that is the
    conservative reading, and conservative is the point.
    """
    if values is None:
        return []
    threshold = CORRELATION["pair_high"] if threshold is None else threshold
    symbols = list(values.columns)
    parent = {symbol: symbol for symbol in symbols}

    def root(symbol):
        while parent[symbol] != symbol:
            parent[symbol] = parent[parent[symbol]]
            symbol = parent[symbol]
        return symbol

    for (left, right), value in _upper(values).dropna().items():
        if value >= threshold:
            first, second = root(left), root(right)
            if first != second:
                parent[second] = first

    grouped = {}
    for symbol in symbols:
        grouped.setdefault(root(symbol), []).append(symbol)
    joined = [sorted(members) for members in grouped.values() if len(members) > 1]
    joined.sort(key=lambda members: (-len(members), members[0]))
    return joined


def symbol_correlation(values):
    """For each name, how correlated it is with everything else on average."""
    if values is None:
        return {}
    without_self = values.where(~np.eye(len(values), dtype=bool))
    return {symbol: round(float(value), 3)
            for symbol, value in without_self.mean().dropna().items()}


def build_correlation(closes_by_symbol):
    """The whole reading, ready to sit in the regime and be recorded."""
    values = matrix(closes_by_symbol)
    if values is None:
        return {"correlation_matrix": {}, "correlation_symbols": [], "average_correlation": None,
                "correlation_state": UNKNOWN, "correlation_clusters": [], "correlation_pairs": [],
                "correlation_window_sessions": CORRELATION["window_sessions"],
                "correlation_by_symbol": {}}
    average = average_correlation(values)
    return {
        "correlation_matrix": {symbol: {other: None if pd.isna(value) else round(float(value), 3)
                                        for other, value in row.items()}
                               for symbol, row in values.iterrows()},
        "correlation_symbols": list(values.columns),
        "average_correlation": average,
        "correlation_state": state(average),
        "correlation_clusters": clusters(values),
        "correlation_pairs": closest_pairs(values),
        "correlation_window_sessions": CORRELATION["window_sessions"],
        "correlation_by_symbol": symbol_correlation(values),
    }


def analyze_correlation(at=None, engine=None, symbols=None):
    """Fetch daily bars for the universe and correlate their returns."""
    at = now() if at is None else at
    engine = engine or MultiTimeframeDataEngine()
    symbols = list(symbols or UNIVERSE)
    bars, errors = engine.fetch_bars_many(symbols, "1D", days=CORRELATION["lookback_days"],
                                          mode="historical")
    for symbol, error in errors.items():
        log.warning("No correlation data for %s: %s", symbol, error)
    closes = {}
    for symbol in symbols:
        usable = completed_bars(bars.get(symbol), at)
        if usable is not None:
            closes[symbol] = usable["close"]
    return build_correlation(closes)


def print_correlation(reading):
    log.info("=" * 70)
    log.info(f"CORRELATION | {reading['correlation_window_sessions']} sessions of daily returns")
    log.info("=" * 70)
    if reading["average_correlation"] is None:
        log.info("Not enough shared history to correlate anything.")
        return
    log.info(f"Names correlated   : {len(reading['correlation_symbols'])}")
    log.info(f"Average pair       : {reading['average_correlation']:+.3f} "
             f"({reading['correlation_state']})")
    log.info(f"Closest pairs (>= {CORRELATION['pair_high']:.2f} is one position):")
    for pair in reading["correlation_pairs"]:
        left, right = pair["pair"]
        log.info(f"  {left:5} {right:5} {pair['correlation']:+.3f}")
    if reading["correlation_clusters"]:
        log.info(f"Groups that move as one (link >= {CORRELATION['pair_high']:.2f}):")
        for members in reading["correlation_clusters"]:
            log.info(f"  {', '.join(members)}")
    else:
        log.info(f"No group is linked at {CORRELATION['pair_high']:.2f} or above.")


def main():
    print_correlation(analyze_correlation())


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "correlation")
