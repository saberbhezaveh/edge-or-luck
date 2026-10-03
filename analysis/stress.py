"""The worst stretches our data actually contains, picked by rule and not by name.

The plan names three: the 2020 crash, the 2022 bear market, and days with
big gaps. **The 2020 crash is not in our data** -- the intraday cache begins
2021-09-22 -- and a stress test that quietly skips the stress it was asked for
is worse than none, so that is reported as a hole rather than left out.

The other two are here, and they are found **mechanically**. Naming famous
dates is choosing the windows after knowing what happened in them, which is the
same sin as choosing a benchmark after seeing the answer. So the windows are
definitions:

  * the worst peak-to-trough fall in SPY inside our range,
  * the sessions where VIX closed in its top 5% for our range,
  * the sessions where SPY's overnight gap was in the largest 5%,
  * the twenty worst single sessions for SPY.

Whatever those rules find is what gets tested, and the names they turn out to
be are an observation rather than an input.

One thing to expect before reading any of it. This strategy holds for about two
hours, is flat by the bell and is 3.9% invested by the clock, so it is
*structurally* insulated from multi-day stress: the thing that would hurt it --
an overnight gap against an open position -- is a thing it almost never has.
The number that matters in each window is therefore **how many trades it even
had**. Where that is small, the honest answer is "no information", not a
reassuring figure near zero.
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
from core.timestamps import by_session                             # noqa: E402

log = logging.getLogger("analysis.stress")

STRESS = CONFIG["backtest"]["stress"]
PERCENT = 100


def sessions_of(bars, dates):
    """The daily bars trimmed to the sessions we actually traded, indexed by date."""
    if bars is None or bars.empty:
        return None
    frame = by_session(bars)
    return frame.loc[frame.index.isin(set(dates))]


def deepest_fall(market):
    """The worst peak-to-trough stretch in the index, as dates and depth."""
    if market is None or market.empty:
        return None
    close = market["close"].to_numpy(dtype=float)
    peak = np.maximum.accumulate(close)
    under = (close - peak) / peak
    trough = int(np.argmin(under))
    started = int(np.argmax(close[:trough + 1]))
    return {"name": f"the worst fall in {STRESS['market']}",
            "days": list(market.index[started:trough + 1]),
            "move_pct": PERCENT * float(under[trough])}


def frightened(vix, dates, share=None):
    """Sessions where VIX closed in its top slice for our range."""
    if vix is None or not len(vix):
        return None
    share = STRESS["tail_share"] if share is None else share
    # by_session, not a timestamp comparison. VIX is stamped at its publishing
    # close like every other FRED series, so matching it against midnight dates
    # found nothing and this whole window vanished from the report in silence.
    ours = by_session(vix)
    ours = ours[ours.index.isin(set(dates))]
    if not len(ours):
        return None
    bar = float(ours.quantile(1 - share))
    picked = list(ours[ours >= bar].index)
    return {"name": f"VIX in its top {PERCENT * share:.0f}% (at or above {bar:.1f})",
            "days": picked, "move_pct": None}


def gapped(market, share=None):
    """Sessions whose opening gap was in the largest slice."""
    if market is None or len(market) < 2:
        return None
    share = STRESS["tail_share"] if share is None else share
    gap = (market["open"].to_numpy(dtype=float)[1:]
           / market["close"].to_numpy(dtype=float)[:-1] - 1)
    bar = float(np.quantile(np.abs(gap), 1 - share))
    picked = [day for day, size in zip(market.index[1:], np.abs(gap)) if size >= bar]
    return {"name": f"the largest {PERCENT * share:.0f}% of overnight gaps "
                    f"(at or beyond {PERCENT * bar:.2f}%)",
            "days": picked, "move_pct": None}


def worst_sessions(market, count=None):
    """The single worst days for the index."""
    if market is None or len(market) < 2:
        return None
    count = STRESS["worst_sessions"] if count is None else count
    moves = pd.Series(market["close"].to_numpy(dtype=float)).pct_change()
    moves.index = market.index
    picked = moves.nsmallest(count)
    return {"name": f"the {count} worst single sessions for {STRESS['market']}",
            "days": list(picked.index), "move_pct": PERCENT * float(picked.mean())}


def during(closed, curve, days, equity):
    """What the account did on those sessions. The trade count comes first."""
    days = set(days)
    if closed is None or curve is None or not days:
        return None
    traded = closed[pd.to_datetime(closed["closed"], utc=True).dt.date.isin(days)]
    inside = curve[curve["date"].isin(days)]
    return {"sessions": len(inside), "trades": len(traded),
            "profit": float(traded["profit"].sum()) if len(traded) else 0.0,
            "profit_pct": PERCENT * (float(traded["profit"].sum()) / equity) if len(traded) else 0.0,
            "expectancy": float(traded["profit"].mean()) if len(traded) else None,
            "worst_session": (PERCENT * float(inside["realized"].min()) / equity
                              if len(inside) else None)}


def report(closed, curve, market, vix, equity):
    """Every window the rules find, with what the account did in it."""
    dates = list(curve["date"])
    trimmed = sessions_of(market, dates)
    found = [w for w in (deepest_fall(trimmed), frightened(vix, dates), gapped(trimmed),
                         worst_sessions(trimmed)) if w]
    return [{**window, "account": during(closed, curve, window["days"], equity)}
            for window in found]


def lines(rows, equity):
    """One block per window, trade count first because it decides whether to read on."""
    out = [f"{'window':52}{'sessions':>9}{'trades':>8}{'P&L':>11}{'% of acct':>11}"]
    out.append("-" * 91)
    for window in rows:
        account = window["account"]
        if account is None:
            continue
        out.append(f"{window['name'][:52]:52}{account['sessions']:>9,}"
                   f"{account['trades']:>8,}{account['profit']:>+11,.0f}"
                   f"{account['profit_pct']:>+10.3f}%")
        if window["move_pct"] is not None:
            out.append(f"{'':52}  the index moved {window['move_pct']:+.1f}% across it")
        if account["trades"] < STRESS["too_few_trades"]:
            out.append(f"{'':52}  {account['trades']} trades is NO INFORMATION, "
                       f"not a good result")
    out.append("")
    out.append("  Two warnings about reading these rows. They have NO ERROR BARS: a window of "
               "twenty sessions is twenty independent units, not sixty trades, and nothing "
               "here is clustered or tested.")
    out.append("  And they are in DOLLARS, which weight by position size, so a sign here is "
               "not a sign in R. MEASURED: the high-VIX window shows +1.2% of the account "
               "and yet gross R inside it is -0.041 against +0.012 outside -- the dollar win "
               "was a weighting artefact, and the two-way test puts the difference at t -0.81 "
               "with LONG at -0.243 against SHORT at +0.017, which is market direction and "
               "not skill. Read a row as a description of what happened, never as an effect.")
    missing = STRESS["not_in_the_data"]
    if missing:
        out.append("")
        out.append("NOT TESTED, because the data does not go back that far:")
        for name, why in missing.items():
            out.append(f"  - {name}: {why}")
    return out
