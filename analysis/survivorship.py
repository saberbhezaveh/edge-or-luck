"""How much of our result could be the names that happened to survive.

The universe was chosen in 2026 because those names are large and liquid NOW.
Anything that was large in 2021 and then collapsed, was acquired, or dropped out
of its index is simply absent -- from the strategy's results and from the
benchmark basket both. A strategy measured only on survivors looks better than
it is, and the plan asks for the fix: membership as of each date, with the
delisted names present.

**That fix is not available with our data vendor.** Alpaca staff, on their own
forum: "Unfortunately at the moment we do not have an endpoint for historical
assets", and a delisted ticker has its symbol replaced by a number, so its
history cannot be requested by name. Point-in-time MEMBERSHIP is free (there are
public lists back to 1996); point-in-time PRICES for the dead names are not.
See `docs/survivorship.md` for the sources and the condition for unparking it.

What can be done without a new vendor is to BOUND the bias, and the universe
happens to contain its own control: **an index product has no survivorship bias
at all.** SPY holds whatever the index holds, and its price series already
carries every member that ever left. Fifteen of the thirty-one in-sample symbols
are index products and sixteen are single names, which is nearly an even split.

The comparison is not clean and must not be sold as one. Index products differ
from single names in volatility, in spread, in dispersion and in how often they
gap -- survivorship is only one of the things that separates the two halves. So
the difference is an upper bound on survivorship PLUS everything else, not an
estimate of survivorship.
"""
import logging
import sys
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from analysis.robustness import CONFIDENCE, sidak_threshold, total_trials  # noqa: E402
from analysis.sweep_report import cluster_test                         # noqa: E402
from core.config import CONFIG                                         # noqa: E402

log = logging.getLogger("analysis.survivorship")

UNIVERSE = CONFIG["history"]["universe"]
FREE_OF_IT, PRONE_TO_IT = "index product", "single name"


def kinds(frame, products=None):
    """Label each row by whether its symbol can carry survivorship bias at all."""
    products = set(products or UNIVERSE["index_products"])
    return np.where(frame["symbol"].isin(products), FREE_OF_IT, PRONE_TO_IT)


def difference(frame, column, above, below, value="gross_r"):
    """`above` minus `below`, as the mean of one variable so the same two-way
    clustered estimator applies to it unchanged."""
    part = frame[frame[column].isin([above, below])].copy()
    if part.empty:
        return None
    share = (part[column] == above).mean()
    if not 0 < share < 1:
        return None
    part["difference"] = part[value] * np.where(part[column] == above,
                                                1 / share, -1 / (1 - share))
    return cluster_test(part, value="difference")


def bound(frame, value="gross_r", trials=5):
    """The bias-free half against the bias-prone half, with the bar it must clear.

    Five trials, not one: the two half-means, the difference between them, and
    the difference again on each side of the mirror. Every one of those is a t
    that could have been reported as a finding had it come out large, so every
    one of them is counted. The ledger's whole purpose is that the count is of
    what was LOOKED at, not of what was claimed afterwards.
    """
    frame = frame.copy()
    frame["kind"] = kinds(frame)
    each = {kind: cluster_test(part, value=value)
            for kind, part in frame.groupby("kind")}
    gap = difference(frame, "kind", PRONE_TO_IT, FREE_OF_IT, value)
    if gap is None:
        return None
    looked = total_trials() + trials
    bar = sidak_threshold(looked)
    mirror = {side: difference(frame[frame["direction"] == side], "kind",
                              PRONE_TO_IT, FREE_OF_IT, value)
              for side in ("LONG", "SHORT")}
    return {"each": each, "gap": gap, "mirror": mirror, "bar": bar, "trials": looked,
            "clears": bool(abs(gap["cluster_t"]) >= bar and abs(gap["symbol_t"]) >= bar)}


def lines(found, value="gross R"):
    """The bound as text, with what it is NOT an estimate of said out loud."""
    if found is None:
        return ["the universe has only one kind of symbol, so there is nothing to compare"]
    out = []
    for kind, test in sorted(found["each"].items()):
        out.append(f"  {kind:16} {value} {test['mean']:+.4f}   two-way t {test['cluster_t']:+.2f}"
                   f"   per-symbol t {test['symbol_t']:+.2f}   n={int(test['n']):,}")
    gap = found["gap"]
    out.append(f"  {PRONE_TO_IT} minus {FREE_OF_IT}: {gap['mean']:+.4f} {value}, "
               f"two-way t {gap['cluster_t']:+.2f}, per-symbol t {gap['symbol_t']:+.2f}")
    low = gap["mean"] - CONFIDENCE * gap["se"]
    high = gap["mean"] + CONFIDENCE * gap["se"]
    out.append(f"  95% [{low:+.4f}, {high:+.4f}]  against a Sidak bar of {found['bar']:.2f} "
               f"at {found['trials']:,} trials -- "
               f"{'CLEARS' if found['clears'] else 'BELOW THE BAR'}")
    for side, test in found["mirror"].items():
        if test:
            out.append(f"      {side:6} {test['mean']:+.4f} (t {test['cluster_t']:+.2f})")
    out.append("  This is an upper bound on survivorship PLUS everything else that separates "
               "an index product from a single name -- volatility, spread, dispersion, how "
               "often it gaps. It is not an estimate of survivorship, and it is not tight.")
    return out


def main():
    from core.logging_setup import setup_logging

    from analysis.reprice import markets, priced
    from analysis.sweep_report import load

    setup_logging()
    frame = load()
    if frame is None:
        log.error("no sweep on disk; run analysis/backtest_sweep.py first")
        return 1
    if "market_at_order" not in frame.columns:
        frame = markets(frame)
    trades = priced(frame)
    trades = trades[trades["new_cost_r"].notna()]
    log.info("=" * 96)
    log.info("HOW MUCH OF THIS COULD BE THE NAMES THAT SURVIVED")
    log.info("=" * 96)
    log.info(f"  universe chosen on {UNIVERSE['chosen_on']}: "
             f"{len(set(trades['symbol']) & set(UNIVERSE['index_products']))} index products, "
             f"{len(set(trades['symbol']) - set(UNIVERSE['index_products']))} single names")
    for line in lines(bound(trades)):
        log.info(line)
    log.info("")
    log.info("  The plan's fix -- membership as of each date, with the delisted names "
             "present -- is NOT available from our vendor. See docs/survivorship.md.")
    return 0


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "survivorship")
