"""What the swept trades cost under a measured model instead of an assumed one.

    python analysis/reprice.py

Nothing here re-runs the sweep. Cost does not touch what the market did, so
the gross result of all 38,412 signals is untouched and only the subtraction
changes -- which is the whole point: the difference between the two costings
is exact, even though the level of each carries the two-decimal rounding the
sweep wrote its rows with.

The old costing charged a flat basis point on both legs plus half a cent a
share of commission. The commission does not exist. The flat rate has the
wrong shape: measured, the spread runs from 0.22 basis points for SPY to 6.35
for LIN, rises 2.8 times in the first bar of the session, and is floored by a
tick that halved for the tightest names in November 2025.

It reads in-sample rows only, through the same loader the discriminator report
uses, so the sealed window stays sealed.
"""
import argparse
import logging
import sys
from pathlib import Path

from statistics import NormalDist

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from analysis.costs import (UnknownSpread, in_r, measured_spread,      # noqa: E402
                            measured_table, round_trip)
from analysis.sweep_report import cluster_test, load                   # noqa: E402
from core.config import CONFIG                                         # noqa: E402

log = logging.getLogger("analysis.reprice")

BACKTEST = CONFIG["backtest"]
TWO_SIDED = 2
# The same alpha the overfitting guards are set for, so an interval printed
# here and a bar cleared there mean the same thing.
CONFIDENCE = NormalDist().inv_cdf(1 - CONFIG["robustness"]["alpha"] / TWO_SIDED)
DEAREST = 10          # how many names to name in one line of log


def markets(frame):
    """Where the market was when each order went live, from the bar cache.

    The five years of sweep output on disk predate the column, so it is
    recovered here from the same bars the sweep read: the open of the bar after
    the signal. Sweeps run from 2026-09-30 carry it and this is skipped.
    """
    from data.bar_cache import BarCache, CacheKey
    from data.multi_timeframe import MultiTimeframeDataEngine

    cache, parts = BarCache(), []
    for symbol, part in frame.groupby("symbol"):
        bars, _ = cache.load(CacheKey(symbol, "5Min", BACKTEST["sweep_feed"],
                                      BACKTEST["sweep_adjustment"]))
        if bars is None or bars.empty:
            parts.append(part.assign(market_at_order=None))
            continue
        index = MultiTimeframeDataEngine.filter_regular_session(bars)
        where = index.index.searchsorted(part["entry_timestamp"].to_numpy(), side="right")
        inside = where < len(index)
        found = part.copy()
        found["market_at_order"] = pd.Series(
            index["open"].to_numpy()[where.clip(max=len(index) - 1)],
            index=part.index).where(pd.Series(inside, index=part.index))
        parts.append(found)
    return pd.concat(parts).loc[frame.index]


def priced(frame, table=None, entry_style=None):
    """Every filled trade, with what it would have cost under the measurement.

    A trade whose symbol was never measured is kept with a blank cost rather
    than dropped, so the count of what could not be priced stays visible.
    """
    table = table or measured_table()
    rows = []
    for trade in frame[frame["filled"]].to_dict("records"):
        try:
            entry_spread = measured_spread(trade["symbol"], trade["signal_entry"],
                                           trade["fill_timestamp"], table=table)
            exit_spread = measured_spread(trade["symbol"], trade["exit"],
                                          trade["exit_timestamp"], table=table)
        except UnknownSpread as why:
            rows.append({**trade, "new_cost_per_share": None, "why_unpriced": str(why)})
            continue
        cost = round_trip(trade["signal_entry"], trade["exit"], trade["direction"],
                          trade["outcome"], entry_spread=entry_spread,
                          exit_spread=exit_spread, on=trade["fill_timestamp"],
                          entry_style=entry_style, market=trade.get("market_at_order"))
        rows.append({**trade, "new_cost_per_share": cost["per_share"],
                     "entry_spread": entry_spread, "exit_spread": exit_spread,
                     "entry_style": cost["styles"]["entry"],
                     "spread_cost": (cost["entry"]["spread"] + cost["exit"]["spread"]),
                     "fee_cost": (cost["entry"]["fees"] + cost["exit"]["fees"]),
                     "why_unpriced": None})
    priced_frame = pd.DataFrame(rows)
    if priced_frame.empty:
        return priced_frame
    risk = priced_frame["risk_per_share"]
    priced_frame["new_cost_r"] = [in_r(cost, stop) for cost, stop
                                  in zip(priced_frame["new_cost_per_share"], risk)]
    priced_frame["net_r_old"] = priced_frame["gross_r"] - priced_frame["cost_r"]
    priced_frame["net_r_new"] = priced_frame["gross_r"] - priced_frame["new_cost_r"]
    return priced_frame


def compare(frame):
    """The three numbers that matter, each with a standard error that admits
    what is correlated: gross, net under the assumption, net under the
    measurement."""
    good = frame[frame["new_cost_r"].notna()]
    return {name: cluster_test(good, value=name)
            for name in ("gross_r", "net_r_old", "net_r_new")}


def _line(name, test):
    low = test["mean"] - CONFIDENCE * test["se"]
    high = test["mean"] + CONFIDENCE * test["se"]
    log.info(f"  {name:12}{test['mean']:+8.4f}  se {test['se']:.4f}  "
             f"t {test['cluster_t']:+6.2f}   95% [{low:+.4f}, {high:+.4f}]")


def main():
    from core.logging_setup import setup_logging

    parser = argparse.ArgumentParser(description="Re-cost the swept trades, measured not assumed.")
    parser.add_argument("--folder", default=None)
    arguments = parser.parse_args()
    setup_logging()

    frame = load(arguments.folder)
    if frame is None:
        log.error("No swept signals to re-cost. Run the sweep first.")
        return 1
    if "market_at_order" not in frame.columns:
        log.info("the sweep output predates market_at_order; recovering it from the bar cache")
        frame = markets(frame)
    table = measured_table()
    log.info(f"measured on {table['measured']['on']} from {table['measured']['quotes']:,} quotes, "
             f"{len(table['by_symbol'])} symbols")

    trades = priced(frame, table)
    unpriced = trades["new_cost_per_share"].isna().sum()
    log.info(f"{len(trades):,} filled trades in sample; {unpriced:,} could not be priced")
    if unpriced:
        for why, count in trades["why_unpriced"].value_counts().head().items():
            log.info(f"    {count:>6}  {why}")
    good = trades[trades["new_cost_r"].notna()]

    log.info("")
    log.info("COST PER SHARE")
    log.info(f"  assumed   mean ${good['estimated_costs_per_share'].mean():.4f}   "
             f"median ${good['estimated_costs_per_share'].median():.4f}")
    log.info(f"  measured  mean ${good['new_cost_per_share'].mean():.4f}   "
             f"median ${good['new_cost_per_share'].median():.4f}   "
             f"p90 ${good['new_cost_per_share'].quantile(0.9):.4f}")
    log.info(f"    of which spread {100 * good['spread_cost'].sum() / good['new_cost_per_share'].sum():.1f}%, "
             f"published fees {100 * good['fee_cost'].sum() / good['new_cost_per_share'].sum():.1f}%")
    log.info("")
    log.info("COST IN R  (against each trade's own stop, which is what R is measured against)")
    log.info(f"  assumed   mean {good['cost_r'].mean():.4f}   median {good['cost_r'].median():.4f}")
    log.info(f"  measured  mean {good['new_cost_r'].mean():.4f}   median {good['new_cost_r'].median():.4f}"
             f"   p90 {good['new_cost_r'].quantile(0.9):.4f}")
    log.info("")
    log.info("THE RESULT, two-way clustered by symbol and by day")
    tests = compare(trades)
    for name, test in tests.items():
        _line(name, test)
    log.info("")
    gross = tests["gross_r"]
    top = gross["mean"] + CONFIDENCE * gross["se"]
    cost = good["new_cost_r"].mean()
    log.info(f"  the best the entry rules could be, at the top of their interval: {top:+.4f} R")
    log.info(f"  what a round trip now costs, on average:                        {cost:+.4f} R")
    log.info(f"  ratio: {top / cost:.2f}" if cost else "  ratio: undefined")

    # The entry is charged a half-spread although it is a limit order, to stand
    # in for the adverse selection a touch-fills-it rule hands us for free. That
    # is a choice, and this is what the choice is worth.
    log.info("")
    log.info("HOW THE ENTRY ORDER ACTUALLY ASKED  (derived per trade, not configured)")
    known = good["market_at_order"].notna().sum()
    log.info(f"  market price recovered for {known:,} of {len(good):,} trades")
    for style, part in good.groupby("entry_style"):
        log.info(f"  {style:11} {100 * len(part) / len(good):5.1f}%  n={len(part):6,}  "
                 f"cost {part['new_cost_r'].mean():.4f} R   "
                 f"gross {part['gross_r'].mean():+.4f} R")
    by_setup = pd.crosstab(good["setup"].fillna("(none)"), good["entry_style"],
                           normalize="index").mul(100).round(1)
    for setup, row in by_setup.iterrows():
        log.info(f"    {str(setup):10} " + "  ".join(f"{k} {v:.1f}%" for k, v in row.items()))
    log.info("")
    log.info("WHAT THE GLOBAL CHOICE WAS WORTH, now that it is not a choice")
    free = priced(frame, table, entry_style="passive")
    free = free[free["new_cost_r"].notna()]
    log.info(f"  entry charged (as configured)  cost {good['new_cost_r'].mean():.4f} R")
    log.info(f"  entry free (a limit order is)  cost {free['new_cost_r'].mean():.4f} R")
    _line("net, free", cluster_test(free, value="net_r_new"))
    log.info("")
    log.info("WHERE THE MONEY GOES")
    by = good.groupby("symbol")["new_cost_per_share"].sum().sort_values()
    worst = by.tail(DEAREST).index
    log.info(f"  the {DEAREST} dearest names pay "
             f"{100 * by.tail(DEAREST).sum() / by.sum():.0f}% of the dollars "
             f"from {100 * good['symbol'].isin(worst).mean():.0f}% of the trades: "
             f"{', '.join(reversed(list(worst)))}")
    for outcome, part in good.groupby("outcome"):
        log.info(f"  {outcome:10} n={len(part):6,}  cost {part['new_cost_r'].mean():.4f} R "
                 f"(was {part['cost_r'].mean():.4f})")
    return 0


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "reprice")
