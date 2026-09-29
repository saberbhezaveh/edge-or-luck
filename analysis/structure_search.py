"""Do these entries pay better under a different shape of trade?

    python analysis/structure_search.py --estimate
    python analysis/structure_search.py

The grid, the measurement, the decision rule and the predictions were all fixed
in `docs/structure-search.md` and committed BEFORE this file existed. That
ordering is the guard; `git log` is the evidence of it. Nothing here chooses
what to try.

Three numbers were chosen once and never revisited: the holding horizon, the
target, and the stop width. They are suspect for reasons that are not about the
market. Forty-eight per cent of trades end at the horizon rather than at a
level, and only 14.5% reach the 2R target -- so the target and the horizon
disagree. And because cost per share is roughly fixed, the stop width *sets the
entry fee*: at the median 0.39% stop it is 0.10 R, which the gross edge cannot
pay.

**This re-scores; it does not re-simulate.** The signals on disk were produced
under the original 2-hour horizon with one position at a time, so a longer
horizon would really have blocked later signals that this still counts. The
question answered is "do these entries pay better under different exits", not
"what would a system with this geometry have traded". The second needs a fresh
five-hour sweep per combination and is not done on speculation.

What makes it affordable is that no indicator is recomputed. The entry, stop and
target are already on disk; only `analysis.fills`-style arithmetic over the bars
is repeated, in numpy, once per combination.
"""
import argparse
import logging
import sys
import time
from itertools import product
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import numpy as np                                          # noqa: E402
import pandas as pd                                         # noqa: E402

from analysis.backtest_sweep import cached_timeframes       # noqa: E402
from analysis.robustness import sensitivity, sidak_threshold, total_trials  # noqa: E402
from analysis.sweep_report import cluster_test, load        # noqa: E402
from core.config import CONFIG                              # noqa: E402

log = logging.getLogger("analysis.structure_search")

# The grid, copied from docs/structure-search.md. If these ever disagree, the
# document is right and this is a bug: the document was committed first.
HORIZONS = (12, 24, 48, 78, 156, 390)
TARGETS = (1.0, 1.5, 2.0, 3.0, None)
STOPS = (0.75, 1.0, 1.5, 2.0, 3.0)
LONGEST = max(HORIZONS)
PERCENT = 100.0


def combinations():
    """Every cell of the pre-registered grid, in a fixed order."""
    return list(product(HORIZONS, TARGETS, STOPS))


def bars_for(symbols, feed=None, adjustment=None):
    """The 5Min frame of each symbol, as plain numpy for the inner loop."""
    frames = {}
    for symbol in symbols:
        data = cached_timeframes(symbol, feed=feed, adjustment=adjustment)
        if data is None:
            continue
        frame = data["5Min"]
        frames[symbol] = {
            "index": frame.index,
            "high": frame["high"].to_numpy(dtype=float),
            "low": frame["low"].to_numpy(dtype=float),
            "close": frame["close"].to_numpy(dtype=float),
        }
    return frames


def _positions(frames, signals):
    """Where each signal's entry bar sits in its symbol's array, once."""
    where = np.full(len(signals), -1, dtype=int)
    for symbol, part in signals.groupby("symbol", observed=True):
        book = frames.get(symbol)
        if book is None:
            continue
        found = book["index"].get_indexer(part["entry_timestamp"])
        where[part.index.to_numpy()] = found
    return where


def resolve_all(frames, signals, positions, horizon, target_r, stop_multiple):
    """Every signal re-scored under one cell of the grid.

    The same three rules as `analysis/fills.py`: a fill needs a bar whose range
    contains the entry, watching starts on the filling bar, and a bar that could
    be either is a stop. Written in numpy because it runs 150 times.
    """
    entries = signals["signal_entry"].to_numpy(dtype=float)
    plan_stops = signals["stop_loss"].to_numpy(dtype=float)
    longs = (signals["direction"].to_numpy() == "LONG")
    sign = np.where(longs, 1.0, -1.0)

    risk = np.abs(entries - plan_stops) * stop_multiple
    stops = entries - sign * risk
    targets = entries + sign * risk * target_r if target_r is not None else None

    out = np.full(len(signals), np.nan)
    symbols = signals["symbol"].to_numpy()
    for row in range(len(signals)):
        start = positions[row]
        if start < 0:
            continue
        book = frames.get(symbols[row])
        if book is None:
            continue
        first = start + 1
        high = book["high"][first:first + horizon]
        low = book["low"][first:first + horizon]
        if high.size == 0:
            continue
        entry = entries[row]
        touched = np.nonzero((low <= entry) & (high >= entry))[0]
        if touched.size == 0:                      # the market never gave this price
            continue
        fill = touched[0]
        high, low = high[fill:], low[fill:]
        long_side = longs[row]
        hit_stop = (low <= stops[row]) if long_side else (high >= stops[row])
        stop_at = np.argmax(hit_stop) if hit_stop.any() else None
        if targets is None:
            target_at = None
        else:
            hit_target = (high >= targets[row]) if long_side else (low <= targets[row])
            target_at = np.argmax(hit_target) if hit_target.any() else None
        if stop_at is not None and (target_at is None or stop_at <= target_at):
            move = -risk[row]                      # a bar that could be either is a stop
        elif target_at is not None:
            move = risk[row] * target_r
        else:
            close = book["close"][first + fill:first + horizon][-1]
            move = (close - entry) * sign[row]
        out[row] = move / risk[row]
    return out


def search(signals, frames, cells=None):
    """Every cell, clustered the same way as everywhere else."""
    signals = signals.reset_index(drop=True)
    positions = _positions(frames, signals)
    costs = signals["estimated_costs_per_share"].to_numpy(dtype=float)
    plan_risk = np.abs(signals["signal_entry"].to_numpy(dtype=float)
                       - signals["stop_loss"].to_numpy(dtype=float))
    rows = []
    for horizon, target_r, stop_multiple in (cells or combinations()):
        gross = resolve_all(frames, signals, positions, horizon, target_r, stop_multiple)
        taken = ~np.isnan(gross)
        if taken.sum() < CONFIG["sweep_report"]["min_trades_per_level"]:
            continue
        frame = signals.loc[taken, ["symbol", "date", "entry_timestamp"]].copy()
        frame["gross_r"] = gross[taken]
        cost_r = costs[taken] / (plan_risk[taken] * stop_multiple)
        result = cluster_test(frame)
        rows.append({
            "horizon": horizon, "target": target_r, "stop": stop_multiple,
            "trades": int(taken.sum()), "gross_r": result["cluster_mean"],
            "se": result["se"], "t": result["cluster_t"],
            "cost_r": float(cost_r.mean()),
            "net_r": float(result["cluster_mean"] - cost_r.mean()),
        })
    return pd.DataFrame(rows)


def halves_agree(signals, frames, cell):
    """The same cell on each half of the in-sample period. A sign flip is fatal."""
    stamps = signals["entry_timestamp"]
    middle = stamps.min() + (stamps.max() - stamps.min()) / 2
    signs = []
    for part in (signals[stamps <= middle], signals[stamps > middle]):
        found = search(part, frames, cells=[cell])
        if found.empty:
            return None
        signs.append(float(found.iloc[0]["gross_r"]))
    return {"early": signs[0], "late": signs[1], "same_sign": np.sign(signs[0]) == np.sign(signs[1])}


def drift_control(signals, frames, cell):
    """Is this cell an edge, or is it just holding exposure for longer?

    The control that the first run of this search needed and did not have. A
    signal that picks direction should improve in BOTH directions when it is
    given more room. Market drift improves one and damages the other, in
    mirror, because the book is mostly long and equities rise.

    Measured on 2026-09-29 at horizon 390 with no target: LONG +0.287 and SHORT
    -0.109, against +0.067 and +0.015 at horizon 12. That is drift, and it is
    why nothing from that run went forward.
    """
    sides = {}
    for side in ("LONG", "SHORT"):
        part = signals[signals["direction"] == side].reset_index(drop=True)
        found = search(part, frames, cells=[cell])
        sides[side] = float(found.iloc[0]["gross_r"]) if not found.empty else np.nan
    mirrored = (np.sign(sides["LONG"]) != np.sign(sides["SHORT"])
                if not (np.isnan(sides["LONG"]) or np.isnan(sides["SHORT"])) else None)
    return {**sides, "mirrored": mirrored,
            "verdict": "DRIFT, not edge" if mirrored else "both sides agree"}


def shape_along(table, axis, cell):
    """Is this cell a plateau or a spike along one axis, holding the others fixed?"""
    others = [name for name in ("horizon", "target", "stop") if name != axis]
    line = table
    for name in others:
        line = line[line[name].astype(str) == str(cell[name])]
    if len(line) < 3:
        return None
    line = line.sort_values(axis, key=lambda column: column.astype(str))
    # `at=` so the answer is about THIS cell, not about the line's best.
    return sensitivity({row[axis]: row["gross_r"] for _, row in line.iterrows()},
                       at=cell[axis])


def main():
    from core.logging_setup import setup_logging

    parser = argparse.ArgumentParser(description="Where could the edge be? The pre-registered grid.")
    parser.add_argument("--estimate", action="store_true", help="time one cell and stop")
    arguments = parser.parse_args()
    setup_logging()

    frame = load()                                   # in-sample only, by construction
    if frame is None:
        log.error("no sweep on disk; run analysis/backtest_sweep.py first")
        return
    signals = frame[frame["filled"]].reset_index(drop=True)
    symbols = sorted(signals["symbol"].unique())
    log.info(f"loading bars for {len(symbols)} symbols…")
    frames = bars_for(symbols)
    cells = combinations()

    log.info("=" * 96)
    log.info(f"STRUCTURAL SEARCH — {len(cells)} pre-registered combinations, "
             f"{len(signals):,} in-sample trades")
    log.info(f"grid and decision rule: docs/structure-search.md (committed {'before':>6} this file)")
    log.info("=" * 96)

    if arguments.estimate:
        started = time.monotonic()
        search(signals, frames, cells=cells[:1])
        one = time.monotonic() - started
        log.info(f"one cell: {one:.1f} s -> {len(cells)} cells about "
                 f"{one * len(cells) / 60:.0f} minutes. Nothing was run.")
        return

    started = time.monotonic()
    table = search(signals, frames)
    log.info(f"{len(table)} cells in {(time.monotonic() - started) / 60:.1f} minutes")

    looked = total_trials() + len(cells)
    bar = sidak_threshold(looked)
    log.info("")
    log.info(f"Trials after this search: {looked:,}. The bar a cell must clear is "
             f"|t| >= {bar:.2f} (Sidak, a floor).")
    log.info("")
    log.info(f"{'horizon':>8} {'target':>7} {'stop':>5} {'trades':>7} {'gross R':>9} "
             f"{'t':>7} {'cost R':>8} {'net R':>8}")
    for _, row in table.sort_values("t", ascending=False).head(12).iterrows():
        log.info(f"{int(row['horizon']):>8} {str(row['target']):>7} {row['stop']:>5} "
                 f"{int(row['trades']):>7,} {row['gross_r']:>+9.3f} {row['t']:>+7.2f} "
                 f"{row['cost_r']:>8.3f} {row['net_r']:>+8.3f}")
    log.info("   … (the twelve best by t; every cell is in the returned table)")

    cleared = table[table["t"].abs() >= bar]
    log.info("")
    log.info("=" * 96)
    log.info(f"CLEARED THE BAR: {len(cleared)} of {len(table)} cells")
    log.info("=" * 96)
    for _, row in cleared.iterrows():
        cell = row.to_dict()
        shapes = {axis: shape_along(table, axis, cell) for axis in ("horizon", "target", "stop")}
        spikes = [axis for axis, shape in shapes.items() if shape and shape["is_spike"]]
        target = None if pd.isna(row["target"]) else row["target"]
        whole = (int(row["horizon"]), target, row["stop"])
        agree = halves_agree(signals, frames, whole)
        drift = drift_control(signals, frames, whole)
        log.info(f"  horizon {int(row['horizon'])}, target {row['target']}, stop {row['stop']}: "
                 f"gross R {row['gross_r']:+.3f}, t {row['t']:+.2f}; "
                 f"{'spike along ' + ', '.join(spikes) if spikes else 'a plateau on every axis'}; "
                 f"halves {'agree' if agree and agree['same_sign'] else 'disagree'}; "
                 f"LONG {drift['LONG']:+.3f} vs SHORT {drift['SHORT']:+.3f} — {drift['verdict']}")
    if cleared.empty:
        log.info("  none — which docs/structure-search.md predicted, and said would mean the "
                 "entry signal is the problem rather than the shape of the trade.")

    log.info("")
    log.info("Record this search: python analysis/robustness.py --record "
             f"'structural grid' --combinations {len(cells)}")
    return table


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "structure_search")
