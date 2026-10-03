"""What doing nothing clever would have done, over exactly the same days.

A result with no benchmark is not a result. But a benchmark chosen after seeing
the answer is worse than none, so the four below are fixed here, in the file,
and ALL FOUR are reported whatever they say. Each answers a different question
and the first one alone would mislead:

  * **SPY, bought and held.** "Would I have been better off doing nothing
    clever?" The fairest single benchmark, because an index carries its own
    real composition changes.
  * **The 31 traded names, equal-weighted, bought and held.** "Would I have
    been better off just owning what I traded?" Closer to our exposure in kind
    -- and SURVIVORSHIP-BIASED UPWARDS, because those 31 were chosen for being
    large today. The next task is exactly that bias; until it is done,
    this row flatters itself and SPY is the one to trust.
  * **Treasury bills.** "Would I have been better off in cash?" This is the
    real alternative for an account that is 96% cash by the clock, and the
    plan did not name it. It is the benchmark this strategy is actually
    competing with.
  * **SPY held at OUR exposure, the rest in bills.** "Did the strategy beat the
    same amount of market risk?" The only row that compares like with like:
    3.93% in SPY and 96.07% earning the bill.

Total returns throughout: the cached bars are adjusted for dividends as well as
splits, so holding SPY here collects its distributions. A buy-and-hold pays the
spread twice and the sell-side fees once, which is charged for symmetry even
though on a $440 share it is three thousandths of a percent.

Everything is scored by `analysis/metrics.py` -- the same code that scores the
account, on the same dates, from the same starting capital. A benchmark measured
by its own private arithmetic is not a comparison.
"""
import logging
import sys
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from analysis import metrics                                       # noqa: E402
from data.multi_timeframe import EASTERN as EXCHANGE               # noqa: E402
from analysis.costs import round_trip                              # noqa: E402
from core.config import CONFIG                                     # noqa: E402

log = logging.getLogger("analysis.benchmarks")

MARKET = CONFIG["backtest"]["benchmarks"]["market"]
PERCENT = 100
FULLY_INVESTED = 1.0


def closes_on(bars, dates):
    """Each session's OWN closing price, aligned by date.

    By date and not by instant, which matters. A daily bar is stamped at the
    close -- 21:00 UTC, which is the same calendar day in New York -- while a
    session date read as a timestamp is midnight. Asking for "the last value at
    or before midnight on day D" returns day D-1's close, which would lag every
    benchmark by a session and silently drop the first one. (The risk-free in
    `analysis/metrics.py` is the opposite case and is right to look backwards: a
    rate applies forward from its publication, a price does not.)

    A session with no bar at all takes the most recent earlier close; a date
    before the series begins makes the benchmark unavailable rather than
    inventing its own first price.
    """
    if bars is None or bars.empty:
        return None
    index = pd.DatetimeIndex(bars.index)
    sessions = (index.tz_convert(EXCHANGE).date if index.tz is not None else index.date)
    series = pd.Series(bars["close"].to_numpy(dtype=float),
                       index=pd.to_datetime(pd.Index(sessions)))
    series = series[~series.index.duplicated(keep="last")].sort_index()
    wanted = pd.to_datetime(pd.Index(list(dates)))
    where = series.index.searchsorted(wanted, side="right") - 1
    if (where < 0).any():
        return None
    return series.to_numpy()[where]


def cost_of_holding(symbol, price, on):
    """What buying once and selling once costs, per share.

    Charged for symmetry with every other trade here, not because it matters:
    on a $440 share it is three thousandths of a percent of the position.
    """
    from analysis.costs import measured_spread

    try:
        spread = measured_spread(symbol, price, on)
    except Exception:                                              # noqa: BLE001
        return 0.0
    return round_trip(price, price, "LONG", "TIME_EXIT", on=on,
                      entry_spread=spread, exit_spread=spread,
                      entry_style="aggressive")["per_share"]


def hold(closes, dates, equity, cost_per_share=0.0):
    """Buy at the first close with everything, hold to the last.

    Fractional shares, because the question is what the exposure returned and
    not how the rounding fell on one particular account size.
    """
    if closes is None or not len(closes):
        return None
    shares = equity / closes[0]
    return pd.DataFrame({"date": list(dates),
                         "equity": shares * np.asarray(closes) - shares * cost_per_share,
                         "exposure": FULLY_INVESTED})


def equal_weight(books, dates, equity, cost_per_share=0.0):
    """One slice of the account in each name at the start, held throughout.

    Bought once and never rebalanced: rebalancing is a strategy of its own and
    would quietly put a second one in the benchmark.
    """
    curves = []
    for symbol, bars in books.items():
        closes = closes_on(bars, dates)
        if closes is None:
            log.warning(f"{symbol} has no daily close for every session; left out of the basket")
            continue
        # Each name gets equity/N, so the SUM of the slices is the mean of the
        # full-equity curves. Averaging below is that sum.
        curves.append(hold(closes, dates, equity, cost_per_share)["equity"].to_numpy())
    if not curves:
        return None
    return pd.DataFrame({"date": list(dates), "equity": np.mean(curves, axis=0),
                         "exposure": FULLY_INVESTED})


def bills(dates, equity, rate):
    """Cash, compounding at the bill. The alternative to a 96%-cash account."""
    grown = equity * np.cumprod(1 + np.concatenate([[0.0], np.asarray(rate, dtype=float)]))
    return pd.DataFrame({"date": list(dates), "equity": grown[:len(dates)], "exposure": 0.0})


def at_our_exposure(closes, dates, equity, rate, exposure):
    """`exposure` of the account in the market, the rest earning the bill.

    The only row that compares like with like. Rebalanced daily to the fixed
    share, which is the simplest reading of "the same amount of market risk".
    """
    if closes is None or not len(closes):
        return None
    market = np.diff(np.asarray(closes, dtype=float)) / np.asarray(closes[:-1], dtype=float)
    blended = exposure * market + (1 - exposure) * np.asarray(rate, dtype=float)[:len(market)]
    return pd.DataFrame({"date": list(dates),
                         "equity": equity * np.cumprod(np.concatenate([[1.0], 1 + blended])),
                         "exposure": exposure})


def table(ours, benchmarks, closed=None, rate=None, exposure_pct=None):
    """Every curve through the same scorer, so the rows can be read beside each other."""
    rows = {"the account": metrics.report(ours, closed, rate, exposure_pct)}
    for name, curve in benchmarks.items():
        if curve is None or not len(curve):
            continue
        rows[name] = metrics.report(curve, None, rate,
                                    PERCENT * float(curve["exposure"].mean()))
    return rows


def lines(rows):
    """One line per curve, in the order someone reads them."""
    out = [f"{'':34}{'return':>9}{'CAGR':>8}{'vol':>8}{'max DD':>9}{'Sharpe':>9}{'exposure':>10}"]
    out.append("-" * 87)
    for name, numbers in rows.items():
        ratio = numbers["sharpe"]
        out.append(f"{name:34}{numbers['total_return_pct']:>+8.1f}%"
                   f"{numbers['cagr_pct']:>+7.2f}%{numbers['volatility_pct']:>7.2f}%"
                   f"{numbers['depth_pct']:>+8.1f}%"
                   + (f"{ratio['sharpe']:>+9.2f}" if ratio else f"{'-':>9}")
                   + f"{numbers['exposure_pct'] or 0:>9.1f}%")
    return out
