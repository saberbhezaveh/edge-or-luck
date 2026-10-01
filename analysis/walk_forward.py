"""The same measurement, rolled forward through time — and our own search rolled with it.

    python analysis/walk_forward.py

The grid, the window lengths and the four predictions are frozen in
`docs/walk-forward.md`, committed before this file existed.

The plan asked for «optimise on the previous window, test on the next». We
have nothing fitted to optimise, so that would have meant adding an
optimisation in order to have something to walk forward. What is done instead:

  * the whole decision pipeline re-measured on each rolling window, to see
    whether the result is stable or an average over periods that differ;
  * the project's own go-live rule run on each train window, as if deciding at
    that moment, to see whether it would ever have been fooled;
  * the pre-registered structural grid fitted on each train window and its
    winner carried to the next, which is the honest version of optimise-then-
    test: the grid is the only search we have and rolling it adds no new
    dimension of freedom.

Nothing here can make a negative result positive. At best it shows the negative
is steady. And no window can be significant -- that was settled by arithmetic
before the run, in the pre-registration, so a significant window means an error.
"""
import argparse
import logging
import sys
import time
from pathlib import Path
from statistics import NormalDist

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from analysis.reprice import markets, priced                      # noqa: E402
from analysis.robustness import sidak_threshold, total_trials     # noqa: E402
from analysis.sweep_report import cluster_test, load              # noqa: E402
from core.config import CONFIG                                    # noqa: E402

log = logging.getLogger("analysis.walk_forward")

# Pre-registered in docs/walk-forward.md and frozen by that commit. In config
# they could change without one, which is the whole point of freezing them.
GEOMETRY = ((126, 126), (252, 252))          # (train days, test days), stepping by test
TWO_SIDED = 2
CONFIDENCE = NormalDist().inv_cdf(1 - CONFIG["robustness"]["alpha"] / TWO_SIDED)


def folds(days, train, test):
    """Rolling train windows with NON-overlapping test windows, in trading days.

    Non-overlapping because two test windows sharing days share their errors,
    and the whole question is whether independent stretches of time agree.
    """
    days = sorted(days)
    out = []
    start = 0
    while start + train + test <= len(days):
        out.append((days[start:start + train], days[start + train:start + train + test]))
        start += test
    return out


def measure(frame, days, value="net_r_new"):
    """The clustered test on the trades whose decision fell inside `days`."""
    part = frame[frame["date"].isin(set(days))]
    if part.empty:
        return None
    result = cluster_test(part, value=value)
    return None if result is None else {**result, "days": len(days)}


def would_declare(frame, days, bar):
    """Would the project's own rule have called this an edge, deciding then?

    The rule is not invented here: net R above zero, and BOTH the two-way
    clustered t and the unweighted per-symbol t clearing the Šidák floor. It is
    the same pair of bars every finding in this project has had to clear.
    """
    result = measure(frame, days)
    if result is None:
        return None
    return {"net_r": result["mean"], "cluster_t": result["cluster_t"],
            "symbol_t": result["symbol_t"],
            "declare": bool(result["mean"] > 0
                            and abs(result["cluster_t"]) >= bar
                            and abs(result["symbol_t"]) >= bar)}


def same_cell(table, cell):
    """The row of `table` that is the same grid cell as `cell`.

    Matched with pd.isna, not `is None`. The grid's open-ended target is None
    going in and NaN coming back out of a DataFrame, and `nan == nan` is False,
    so matching on identity silently dropped every fold whose winner had no
    target -- five of the seven. P3 was then answered on two folds and looked
    perfectly reasonable, which is the dangerous kind of wrong.
    """
    same = (table["horizon"] == cell["horizon"]) & (table["stop"] == cell["stop"])
    return table[same & (table["target"].isna() if pd.isna(cell["target"])
                         else table["target"] == cell["target"])]


def grid_control(signals, frames, train_days, test_days, cells=None):
    """Fit the pre-registered grid on the train window, carry the winner forward.

    The number that matters is the LAST one: the winner's out-of-sample result
    minus what the average cell did on the same window. If fitting carries no
    information, that difference is zero. Costs here come from the sweep's own
    column, which is the old flat costing -- it is the same offset for every
    cell, so it cannot change which cell wins.
    """
    from analysis.structure_search import combinations, search

    cells = cells or combinations()
    on_train = signals[signals["date"].isin(set(train_days))]
    on_test = signals[signals["date"].isin(set(test_days))]
    if on_train.empty or on_test.empty:
        return None
    trained = search(on_train, frames, cells)
    if trained.empty:
        return None
    best = trained.loc[trained["t"].idxmax()]
    tested = search(on_test, frames, cells)
    if tested.empty:
        return None
    carried = same_cell(tested, best)
    if carried.empty:
        return None
    cell = (int(best["horizon"]), best["target"], float(best["stop"]))
    carried = carried.iloc[0]
    average = float(tested["gross_r"].mean())
    return {"cell": f"h{cell[0]} t{cell[1]} s{cell[2]}",
            "train_gross_r": float(best["gross_r"]), "train_t": float(best["t"]),
            "test_gross_r": float(carried["gross_r"]), "test_average": average,
            "carried": float(carried["gross_r"]) - average}


def walk(frame, train, test, frames=None, cells=None, bar=None):
    """One row per fold: what the train window said, and what the next one did."""
    bar = sidak_threshold(total_trials()) if bar is None else bar
    rows = []
    for number, (train_days, test_days) in enumerate(folds(frame["date"].unique(), train, test), 1):
        on_train = would_declare(frame, train_days, bar)
        on_test = measure(frame, test_days)
        if on_train is None or on_test is None:
            continue
        row = {"fold": number, "from": test_days[0], "to": test_days[-1],
               "trades": int(on_test["n"]), "days": len(test_days),
               "train_net_r": on_train["net_r"], "declared": on_train["declare"],
               "net_r": on_test["mean"], "se": on_test["se"],
               "t": on_test["cluster_t"], "gross_r": None}
        gross = measure(frame, test_days, value="gross_r")
        row["gross_r"] = None if gross is None else gross["mean"]
        if frames is not None:
            control = grid_control(frame, frames, train_days, test_days, cells)
            row.update({} if control is None else control)
        rows.append(row)
    return pd.DataFrame(rows)


def _print(table, train, test, bar):
    log.info("")
    log.info("=" * 104)
    log.info(f"TRAIN {train} DAYS / TEST {test} DAYS, rolling, non-overlapping test windows "
             f"— {len(table)} folds")
    log.info("=" * 104)
    log.info(f"{'fold':>4} {'test window':>23} {'trades':>7} {'gross R':>9} {'net R':>9} "
             f"{'se':>7} {'t':>7} {'declared?':>10}")
    for _, row in table.iterrows():
        log.info(f"{int(row['fold']):>4} {str(row['from'])} {str(row['to'])} "
                 f"{int(row['trades']):>7} {row['gross_r']:>+9.4f} {row['net_r']:>+9.4f} "
                 f"{row['se']:>7.4f} {row['t']:>+7.2f} "
                 f"{('YES' if row['declared'] else 'no'):>10}")
    positive = int((table["net_r"] > 0).sum())
    cleared = int((table["t"].abs() >= bar).sum())
    log.info("")
    log.info(f"  net R across folds: mean {table['net_r'].mean():+.4f}, "
             f"spread {table['net_r'].min():+.4f} to {table['net_r'].max():+.4f}, "
             f"sd {table['net_r'].std():.4f}")
    log.info(f"  P1  windows clearing the Šidák bar of {bar:.2f}: {cleared}  "
             f"(predicted 0)")
    log.info(f"  P2  windows with net R above zero: {positive} of {len(table)}  "
             f"(predicted at least 1)")
    log.info(f"  P4  windows where the rule would have declared an edge: "
             f"{int(table['declared'].sum())}  (predicted 0)")
    if "carried" in table.columns and table["carried"].notna().any():
        carried = table["carried"].dropna()
        se = carried.std(ddof=1) / np.sqrt(len(carried)) if len(carried) > 1 else float("nan")
        log.info("")
        log.info(f"{'fold':>4} {'fitted cell on the train window':>34} {'train t':>8} "
                 f"{'test gross R':>13} {'window average':>15} {'carried':>9}")
        for _, row in table.iterrows():
            if pd.isna(row.get("carried")):
                continue
            log.info(f"{int(row['fold']):>4} {row['cell']:>34} {row['train_t']:>+8.2f} "
                     f"{row['test_gross_r']:>+13.4f} {row['test_average']:>+15.4f} "
                     f"{row['carried']:>+9.4f}")
        log.info("")
        log.info(f"  P3  the fitted winner carried {carried.mean():+.4f} R out of sample "
                 f"against the window average (se {se:.4f}, "
                 f"95% [{carried.mean() - CONFIDENCE * se:+.4f}, "
                 f"{carried.mean() + CONFIDENCE * se:+.4f}])  (predicted 0)")


def main():
    from core.logging_setup import setup_logging

    parser = argparse.ArgumentParser(description="The same measurement, rolled forward.")
    parser.add_argument("--no-grid", action="store_true",
                        help="skip the structural-grid control (no bars loaded)")
    arguments = parser.parse_args()
    setup_logging()

    frame = load()
    if frame is None:
        log.error("no sweep on disk; run analysis/backtest_sweep.py first")
        return 1
    if "market_at_order" not in frame.columns:
        frame = markets(frame)
    trades = priced(frame)
    trades = trades[trades["new_cost_r"].notna()].reset_index(drop=True)
    bar = sidak_threshold(total_trials())
    log.info(f"{len(trades):,} in-sample filled trades over "
             f"{trades['date'].nunique():,} trading days")
    log.info(f"predictions and window geometry: docs/walk-forward.md "
             f"(committed before analysis/walk_forward.py)")
    log.info(f"the Šidák bar at {total_trials():,} cumulative trials: {bar:.2f}")

    frames = None
    if not arguments.no_grid:
        from analysis.structure_search import bars_for

        symbols = sorted(trades["symbol"].unique())
        log.info(f"loading bars for {len(symbols)} symbols for the grid control…")
        frames = bars_for(symbols)

    for train, test in GEOMETRY:
        started = time.monotonic()
        table = walk(trades, train, test, frames=frames)
        if table.empty:
            log.warning(f"train {train} / test {test}: no complete fold")
            continue
        _print(table, train, test, bar)
        log.info(f"  ({time.monotonic() - started:.0f} s)")
    return 0


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "walk_forward")
