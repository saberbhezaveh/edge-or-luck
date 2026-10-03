"""How bad the same trades could have looked in a different order.

Kept deliberately thin, and the reason is written down rather than implied:
**Monte Carlo cannot change the verdict.** It resamples the trades we had, so
its mean is our mean by construction. On a strategy with negative expectancy it
answers "how bad could it get" and nothing else. Eleven precise descriptions of
a coin are still a coin.

What it does add is the one thing the single realised path cannot say: whether
the drawdown we saw was lucky. We observed −2.62%; the same trades dealt in
another order might routinely have given twice that, and the plan's criterion
-- a confidence interval on drawdown -- is exactly that question.

**Blocks of whole days, not individual trades.** This is the whole design and it
is the same lesson the clustering taught: the day is the unit. Resampling trades
one at a time pretends they are independent, which diversifies away the bad days
that make drawdowns, and hands back a flatteringly narrow interval. Both are
computed here and printed side by side, so the size of that flattery is visible
rather than argued about.

Two things it does not model, stated because they are the kind of thing that
quietly makes a number look better than it is:

  * **No compounding.** The profits resampled are the dollar amounts the
    original run produced at the position sizes it actually used. At a total
    move of 2.5% the difference is immaterial; on a strategy that moved the
    account properly it would not be.
  * **Equity from realised profit only.** The real curve also carries the mark
    on open positions; these paths are the daily realised sums. For a strategy
    that is flat by the bell those are nearly the same thing, and for one that
    is not they would not be.
"""
import logging
import sys
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.config import CONFIG                                     # noqa: E402

log = logging.getLogger("analysis.monte_carlo")

CARLO = CONFIG["backtest"]["monte_carlo"]
PERCENT = 100
SESSIONS_A_YEAR = CONFIG["backtest"]["metrics"]["trading_days_per_year"]


def daily_profit(closed):
    """One total per session, which is the unit the resampling deals in."""
    if closed is None or not len(closed):
        return None
    frame = closed.copy()
    frame["session"] = pd.to_datetime(frame["closed"], utc=True).dt.date
    return frame.groupby("session")["profit"].sum().to_numpy(dtype=float)


def worst_fall(path, equity):
    """The deepest drop from a peak along one path, as a share of equity."""
    curve = equity + np.concatenate([[0.0], np.cumsum(path)])
    peak = np.maximum.accumulate(curve)
    return float(((curve - peak) / peak).min())


def paths(profits, draws=None, seed=None, equity=None, size=None):
    """`draws` resamples of `profits`, each the same length as the original.

    With replacement, which is what makes it a bootstrap: the question is what
    this population of outcomes could produce, not what a reordering of exactly
    these outcomes could.
    """
    if profits is None or not len(profits):
        return None
    draws = CARLO["draws"] if draws is None else draws
    equity = CARLO["equity"] if equity is None else equity
    rng = np.random.default_rng(CARLO["seed"] if seed is None else seed)
    size = len(profits) if size is None else size
    drawn = rng.choice(profits, size=(draws, size), replace=True)
    return {"drawdown": np.array([worst_fall(row, equity) for row in drawn]),
            "final": equity + drawn.sum(axis=1)}


def bleed(expectancy, equity=None, levels=None):
    """How many trades a given loss takes, at the expectancy we measured.

    The honest form of "probability of ruin" for this account. Ruin needs the
    whole account; at this size and this expectancy that is a number of trades
    nobody will ever place, so the risk is not ruin. It is the bleed, and the
    useful statement is how long each slice of it takes.
    """
    equity = CARLO["equity"] if equity is None else equity
    levels = CARLO["levels"] if levels is None else levels
    if expectancy >= 0:
        return None
    return {level: int(equity * level / -expectancy) for level in levels}


def report(closed, equity=None, draws=None, seed=None):
    """The drawdown interval, both ways of resampling, and the bleed."""
    profits = daily_profit(closed)
    if profits is None:
        return None
    equity = CARLO["equity"] if equity is None else equity
    trades = (closed["profit"].to_numpy(dtype=float) if closed is not None else None)
    return {
        "sessions": len(profits),
        "by_day": paths(profits, draws, seed, equity),
        # The naive one, kept only to show what it costs to assume independence.
        "by_trade": paths(trades, draws, seed, equity, size=len(trades)),
        "bleed": bleed(float(np.mean(trades)), equity),
        "expectancy": float(np.mean(trades)),
        # So the bleed can be read as time rather than as a count nobody has a
        # feel for. 252 sessions a year at the rate this account actually traded.
        "per_year": len(trades) / len(profits) * SESSIONS_A_YEAR,
    }


def _band(values, quantiles=(0.05, 0.50, 0.95)):
    return [float(np.quantile(values, q)) for q in quantiles]


def lines(numbers, observed=None):
    """The report as text, with the realised path beside the distribution."""
    out = [f"{numbers['sessions']:,} sessions resampled "
           f"{CARLO['draws']:,} times, with replacement"]
    for name, label in (("by_day", "blocks of whole days (the honest one)"),
                        ("by_trade", "single trades, assumed independent")):
        drawn = numbers[name]
        if drawn is None:
            continue
        low, mid, high = _band(drawn["drawdown"])
        out.append(f"  {label:38} worst fall  5% {PERCENT * high:+6.2f}   "
                   f"median {PERCENT * mid:+6.2f}   95% {PERCENT * low:+6.2f}")
    if observed is not None:
        # Said this way round on purpose. The first draft read "the drawdown we
        # had is deeper than 72% of the paths", which is the exact opposite of
        # what the comparison computes -- 72% of the paths were deeper than
        # ours. An inverted sentence here would have turned a warning into
        # reassurance.
        deeper = float(np.mean(numbers["by_day"]["drawdown"] <= observed / PERCENT))
        out.append(f"  {PERCENT * deeper:.0f}% of the resampled paths fell FURTHER than the "
                   f"{observed:+.2f}% we actually had, so the realised drawdown is the "
                   f"lucky end of this distribution and not the number to quote")
    final = numbers["by_day"]["final"]
    low, mid, high = _band(final)
    out.append(f"  where the account ends:   5% ${low:,.0f}   median ${mid:,.0f}   "
               f"95% ${high:,.0f}")
    out.append(f"  paths that finish ahead:  {PERCENT * float(np.mean(final > CARLO['equity'])):.1f}%")
    worn = numbers["bleed"]
    if worn:
        out.append(f"  at an expectancy of ${numbers['expectancy']:+.2f} a trade, the bleed takes:")
        for level, count in worn.items():
            out.append(f"      {PERCENT * level:>5.0f}% of the account   "
                       f"{count:>9,} trades"
                       + (f"   about {count / numbers['per_year']:,.0f} years at the rate "
                          f"this strategy is allowed to trade"
                          if numbers.get("per_year") else ""))
    else:
        out.append("  expectancy is not negative, so there is no bleed to measure")
    return out
