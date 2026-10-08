"""What a book that never crossed the spread would have earned, at both ends.

    python analysis/resting.py

Phase 8 task 3. The one consistent thing five years of data showed and that was
never acted on: passive entries carried gross R +0.0279 against -0.0031 for
aggressive ones. Unlike everything else phase 7 found it has a MECHANISM --
instead of paying the spread, receive it -- and it attacks the exact line item
that was the whole four-year loss.

`docs/resting.md` holds the pre-registration and, more usefully, the arithmetic
that sized the question before this module existed: crossing costs 0.0244 R more
on the entry leg and 60.2% of fills pay it, so never crossing saves AT MOST
0.0147 R per trade against a 0.0444 R gap with a 0.0159 standard error. A third
of the hole, under one standard error, and unable to flip the sign.

So this module's job is not to find out whether resting helps. It is to put a
number and an interval on how much, at BOTH ends, and to refuse to quote the
flattering one:

* **the optimistic end** -- every entry passive, filled as the candle says;
* **the pessimistic end** -- every passive fill adversely selected, which this
  project prices as paying the half spread anyway.

Both come through `analysis.reprice.priced`, which already takes a forced entry
style, so there is no second costing path to drift from the first.

Two things this module says out loud because they bound the answer:

**The label is not a selector.** `entry_style_for` derives passive against the
open of the bar AFTER the signal. That is the right way to COST a fill and the
wrong way to SELECT a trade: at the moment the decision is taken that open does
not exist. Phase 7's +0.0310 is a description, not a strategy.

**A one-tick resting limit is nearly free and nearly worthless.** `fill_rate`
measures whether price comes to a limit placed one tick inside the signal bar's
close -- decidable at decision time, unlike the label. It fills about 98% of the
time, because one tick is nothing against a 5-minute bar; which is exactly why
it converts almost no crossings into rests either.
"""
import argparse
import logging
import sys
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from analysis.costs import AGGRESSIVE, PASSIVE, tick_floor              # noqa: E402
from analysis.reprice import markets, priced                            # noqa: E402
from analysis.robustness import CONFIDENCE, sidak_threshold, total_trials  # noqa: E402
from analysis.sweep_report import SIDES, cluster_test, load, mirror, reads_as_beta  # noqa: E402
from core.config import CONFIG                                          # noqa: E402

log = logging.getLogger("analysis.resting")

BACKTEST = CONFIG["backtest"]
HOLDING_BARS = BACKTEST["max_holding_bars"]
# A pullback, reversal or range enters AT the signal bar's close, so resting a
# tick inside it is a small change. A breakout enters above the close by
# construction, so "do not cross" means "do not take it" -- buying below the
# close is not a breakout trade, it is a different hypothesis.
ENTERS_AT_THE_CLOSE = ("pullback", "reversal", "range")
# The two ends, named so a caller cannot ask for one without the other existing.
ENDS = {"optimistic": PASSIVE, "pessimistic": AGGRESSIVE}
CLAIMS = CONFIG["power"]["claims_per_resting_test"]   # the list is in config, not a round figure


def books(frame, table=None):
    """The same trades costed three ways: as they filled, all passive, all crossing.

    `entry_style=None` is the derived mix -- the status quo, and the only one of
    the three that is a measurement rather than a counterfactual.
    """
    if "market_at_order" not in frame or frame["market_at_order"].isna().all():
        frame = markets(frame)
    out = {"as filled": priced(frame, table)}
    for name, style in ENDS.items():
        out[name] = priced(frame, table, entry_style=style)
    return out


def ceiling(as_filled, optimistic, pessimistic):
    """How much the lever can move the mean, against the gap and the error.

    Reported as arithmetic and not as a test, because a cost saving is
    deterministic: if the order does not cross, the half spread is not paid.
    What needs a standard error is whether the GROSS result survives, and that
    is `discrimination`.
    """
    costed = [as_filled, optimistic, pessimistic]
    if any("net_r_new" not in book for book in costed):
        return None            # nothing was priced; not the same as nothing was earned
    current, best, worst = (cluster_test(book, value="net_r_new") for book in costed)
    if current is None or best is None or worst is None:
        return None
    saving = best["mean"] - current["mean"]
    return {"current": current, "optimistic": best, "pessimistic": worst,
            "saving": saving, "gap": -current["mean"], "error": current["se"],
            "share_of_gap": saving / -current["mean"] if current["mean"] < 0 else float("nan"),
            "errors_of_saving": saving / current["se"] if current["se"] else float("nan"),
            "flips_the_sign": best["mean"] > 0}


def discrimination(frame, value="gross_r"):
    """Does resting go with a better GROSS result -- and on both sides?

    This is the part that needs an error, and the part that is contaminated:
    `entry_style` is derived against the open of the bar after the signal, so it
    is not knowable when the trade is decided. Reported as a description.
    """
    if "entry_style" not in frame:
        return None
    out = {style: cluster_test(frame[frame["entry_style"] == style], value=value)
           for style in (PASSIVE, AGGRESSIVE)}
    rows = frame.assign(rests=(frame["entry_style"] == PASSIVE))
    from analysis.survivorship import difference
    out["gap"] = difference(rows, "rests", True, False, value)
    out["mirror"] = {side: difference(rows[rows["direction"] == side], "rests", True, False, value)
                     for side in SIDES}
    return out


def fill_rate(frame, symbols=None, holding=HOLDING_BARS, cache=None):
    """Would price come to a limit one tick inside the signal bar's close?

    The only version of "rest" that is decidable when the decision is taken: it
    is placed relative to the last close, not to a price that does not exist
    yet. Returns one row per signal, so the caller can cut it by setup and side.
    """
    from data.bar_cache import BarCache, CacheKey
    from data.multi_timeframe import MultiTimeframeDataEngine

    cache = cache or BarCache()
    wanted = frame[frame["setup"].isin(ENTERS_AT_THE_CLOSE)]
    rows = []
    for symbol in (symbols if symbols is not None else sorted(wanted["symbol"].unique())):
        bars, _ = cache.load(CacheKey(symbol, "5Min", BACKTEST["sweep_feed"],
                                      BACKTEST["sweep_adjustment"]))
        if bars is None or bars.empty:
            continue
        bars = MultiTimeframeDataEngine.filter_regular_session(bars)
        index = bars.index
        for trade in wanted[wanted["symbol"] == symbol].itertuples():
            position = int(index.searchsorted(trade.entry_timestamp))
            if position >= len(index) or index[position] != trade.entry_timestamp:
                continue
            close = float(bars["close"].iloc[position])
            tick = tick_floor(close, trade.entry_timestamp)
            long_side = trade.direction == "LONG"
            limit = close - tick if long_side else close + tick
            window = bars.iloc[position + 1:position + 1 + holding]
            if window.empty:
                continue
            came = bool((window["low"] <= limit).any() if long_side
                        else (window["high"] >= limit).any())
            opened = float(window["open"].iloc[0])
            rows.append({"symbol": symbol, "setup": trade.setup, "direction": trade.direction,
                         "close": close, "limit": limit, "filled": came,
                         # Already executable at the next open, so it crosses whatever
                         # we intended -- the share the offset cannot reach.
                         "marketable": bool(opened <= limit if long_side else opened >= limit)})
    return pd.DataFrame(rows)


def _interval(test):
    return (test["mean"] - CONFIDENCE * test["se"], test["mean"] + CONFIDENCE * test["se"])


def _report(result):
    bar = sidak_threshold(total_trials() + CLAIMS)
    sizes = result["ceiling"]
    log.info("=" * 92)
    log.info("A BOOK THAT NEVER CROSSED THE SPREAD -- both ends, and neither alone")
    log.info("=" * 92)
    log.info("No conclusion is drawn from the optimistic end. The pessimistic one is quoted.")
    log.info("")
    for name in ("current", "optimistic", "pessimistic"):
        test = sizes[name]
        low, high = _interval(test)
        label = {"current": "as filled (the mix)", "optimistic": "all passive, filled as modelled",
                 "pessimistic": "all passive, every one adversely selected"}[name]
        log.info(f"  net R, {label:42} {test['mean']:+8.4f}  se {test['se']:.4f}  "
                 f"t {test['cluster_t']:+6.2f}  95% [{low:+.4f}, {high:+.4f}]")
    log.info("")
    log.info(f"  the lever is worth      {sizes['saving']:+.4f} R  "
             f"({100 * sizes['share_of_gap']:.0f}% of the {sizes['gap']:.4f} R gap, "
             f"{sizes['errors_of_saving']:.2f} standard errors of it)")
    log.info(f"  does it flip the sign?  {'YES' if sizes['flips_the_sign'] else 'NO'}")
    if not sizes["flips_the_sign"]:
        log.info(f"  So this is not the answer to G2. It is a preference worth holding where it "
                 f"costs nothing, and {100 * sizes['share_of_gap']:.0f}% of a hole. "
                 f"A line that said 'a third' while the number said 40% was the first draft.")

    rate = result["fill_rate"]
    if rate is not None and len(rate):
        log.info("")
        log.info(f"--- would price come to a limit one tick inside the close? "
                 f"{len(rate):,} signals, {rate['symbol'].nunique()} symbols")
        log.info(f"  filled within {HOLDING_BARS} bars {100 * rate['filled'].mean():5.1f}%   "
                 f"NEVER FILLED {100 * (~rate['filled']).mean():5.1f}%   "
                 f"already marketable at the next open {100 * rate['marketable'].mean():5.1f}%")
        for column in ("direction", "setup"):
            for level, part in rate.groupby(column):
                log.info(f"    {str(level):10} filled {100 * part['filled'].mean():5.1f}%  "
                         f"never {100 * (~part['filled']).mean():5.1f}%  (n={len(part):,})")
        log.info("  A one-tick offset costs almost no fills, which is why it converts almost no "
                 "crossings either. A wider one is a parameter and is capped by the lever above.")

    gross = result["discrimination"]
    if gross is not None:
        log.info("")
        log.info("--- and the gross side, which is a DESCRIPTION and not a selector")
        for style in (PASSIVE, AGGRESSIVE):
            test = gross[style]
            log.info(f"  gross R, {style:11} {test['mean']:+8.4f}  two-way t {test['cluster_t']:+6.2f}"
                     f"  (n={test['n']:,})")
        gap = gross["gap"]
        log.info(f"  passive minus aggressive {gap['mean']:+8.4f}  two-way t {gap['cluster_t']:+6.2f}"
                 f"  per-symbol t {gap['symbol_t']:+6.2f}  against a bar of {bar:.2f}")
        pair = gross["mirror"]
        shown = "   ".join(f"{side} {pair[side]['mean']:+.4f} (t {pair[side]['cluster_t']:+.2f})"
                           if pair[side] else f"{side} too thin" for side in SIDES)
        beta = reads_as_beta(pair)
        log.info(f"  mirror  {shown}"
                 + ("   <- THE SIDES DISAGREE IN SIGN: beta, and the mechanism dies with it"
                    if beta else "   <- same sign on both sides: consistent" if beta is False
                    else ""))
        log.info("  CONSISTENT IS NOT LARGE. And `entry_style` is derived against the open of the "
                 "bar AFTER the signal, which does not exist when the trade is decided, so this "
                 "cannot be selected on however large it were.")


def measure(frame=None, symbols=None):
    """Everything above, once."""
    frame = load() if frame is None else frame
    if frame is None:
        return None
    costed = books(frame)
    sizes = ceiling(costed["as filled"], costed["optimistic"], costed["pessimistic"])
    return {"books": costed, "ceiling": sizes,
            "discrimination": discrimination(costed["as filled"]),
            "fill_rate": fill_rate(frame, symbols=symbols)}


def main():
    from core.logging_setup import setup_logging

    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--folder", default=None)
    parser.add_argument("--symbols", nargs="*", default=None,
                        help="limit the fill-rate measurement, which reads bars")
    arguments = parser.parse_args()
    setup_logging()
    frame = load(arguments.folder)
    if frame is None:
        log.error("no sweep files; run analysis/backtest_sweep.py first")
        return 1
    result = measure(frame, symbols=arguments.symbols)
    _report(result)
    return 0


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "resting")
