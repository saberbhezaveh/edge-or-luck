"""The standard ratios, on an equity curve that exists.

Phase 7 could not have these until there was an account to measure: Sharpe,
Sortino and drawdown are properties of a curve, and until `analysis/portfolio.py`
there was no curve, only R per share. These functions take a curve and a ledger
of closed trades and know nothing else, so the Buy & Hold comparison next can
be handed its own curve and scored by the same code.

Three things here are deliberate and would be easy to get wrong the other way.

**The risk-free rate is required.** Not defaulted to zero, which is the usual
shortcut and which over 2021-2025 is worth about three percentage points a
year -- more than this strategy's whole return. It comes from the 3-month bill,
the thing the cash in this account would actually have earned.

**The Sharpe is reported with its standard error.** It is a ratio of two small
numbers here and a point estimate alone invites a confidence nobody has.

**No deflated Sharpe is reported, and the reason is stated** rather than the
number quietly omitted: deflation needs the spread of Sharpe ratios ACROSS the
trials, and nothing was searched over at the portfolio level -- there is one
configuration, not a grid. (And a negative Sharpe needs no deflating: the
correction can only push it further down.)
"""
import logging
import sys
from math import sqrt
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.config import CONFIG                                     # noqa: E402

log = logging.getLogger("analysis.metrics")

METRICS = CONFIG["backtest"]["metrics"]
YEAR = METRICS["trading_days_per_year"]
PERCENT = 100
HALF = 0.5                     # the 1 + S^2/2 of the Sharpe's own variance
# Below this, a daily standard deviation is not a market -- it is the rounding
# error left over from subtracting a series from itself. The benchmark table is
# what found this: Treasury bills measured against Treasury bills must have NO
# Sharpe, and instead reported +0.26 on a confident-looking line, because the
# guard tested for a standard deviation of exactly zero and got 1e-16.
NOISE = 1e-12


class MissingRate(Exception):
    """No risk-free series, and this module will not pretend it is zero."""


def risk_free(dates, cache=None, series_id=None):
    """The daily risk-free return for each date, from the cached bill series.

    FRED quotes the bill as an annual percentage, so it is turned into the
    daily compounding rate that actually applies, not divided by 252 -- the
    difference is small and the wrong one is wrong for no reason.
    """
    from core.config import project_path
    from data.fred import read_cache

    series_id = series_id or METRICS["risk_free_series"]
    path = project_path(cache or METRICS["risk_free_cache"])
    quoted = read_cache(path)
    if quoted is None or not len(quoted):
        raise MissingRate(
            f"{series_id} is not cached at {path}. Fetch it once with network: "
            f"python -c \"from data.fred import series; "
            f"series('{series_id}', '{cache or METRICS['risk_free_cache']}')\"")
    # The cache stamps each value at the close it was published at, not at
    # midnight, so an exact reindex matches nothing and returns a column of
    # NaN -- which then quietly turns every ratio into NaN. `asof` takes the
    # last value published at or before the moment asked about, which is also
    # the only reading that cannot see a rate before it existed.
    wanted = pd.DatetimeIndex(pd.to_datetime(list(dates)))
    wanted = wanted.tz_localize("UTC") if wanted.tz is None else wanted.tz_convert("UTC")
    annual = quoted.sort_index().asof(wanted)
    if annual.isna().any():
        raise MissingRate(
            f"{series_id} has no value at or before {wanted[annual.isna()][0].date()}; "
            f"the cached series starts {quoted.index[0].date()}")
    return ((1 + annual.to_numpy(dtype=float) / PERCENT) ** (1 / YEAR)) - 1


def returns(curve):
    """Daily returns of the account, from its own equity."""
    equity = pd.Series(curve["equity"].to_numpy(dtype=float))
    return equity.pct_change().dropna().to_numpy()


def drawdown(curve):
    """The deepest fall from a peak, and how long the account spent under water."""
    equity = pd.Series(curve["equity"].to_numpy(dtype=float))
    peak = equity.cummax()
    under = (equity - peak) / peak
    deepest = float(under.min())
    below = (under < 0).to_numpy()
    longest, run = 0, 0
    for day in below:
        run = run + 1 if day else 0
        longest = max(longest, run)
    return {"depth_pct": PERCENT * deepest, "longest_days": longest,
            "days_under_water": int(below.sum())}


def sharpe(daily, rate):
    """Annualised Sharpe, with the standard error of the estimate beside it.

    The error is Lo's: for a per-period Sharpe s over n observations,
    se(s) = sqrt((1 + s^2/2) / n). Both are annualised by the same root, so the
    ratio of the two is the same either way -- which is the point of printing
    them together.
    """
    excess = np.asarray(daily, dtype=float) - np.asarray(rate, dtype=float)
    if len(excess) < 2 or excess.std(ddof=1) <= NOISE:
        return None
    per_period = excess.mean() / excess.std(ddof=1)
    error = sqrt((1 + HALF * per_period ** 2) / len(excess))
    root = sqrt(YEAR)
    return {"sharpe": per_period * root, "se": error * root,
            "per_period": per_period, "observations": len(excess)}


def sortino(daily, rate):
    """Like Sharpe, but only the downside counts as risk."""
    excess = np.asarray(daily, dtype=float) - np.asarray(rate, dtype=float)
    below = np.minimum(excess, 0.0)
    downside = sqrt((below ** 2).mean())
    if len(excess) < 2 or downside <= NOISE:
        return None
    return excess.mean() / downside * sqrt(YEAR)


def annual_return(curve, years=None):
    """CAGR, from the first equity to the last."""
    equity = curve["equity"].to_numpy(dtype=float)
    if years is None:
        span = (curve["date"].iloc[-1] - curve["date"].iloc[0]).days
        years = span / 365.25
    if years <= 0 or equity[0] <= 0:
        return None
    return PERCENT * ((equity[-1] / equity[0]) ** (1 / years) - 1)


def per_trade(closed):
    """What the ledger of closed positions says, trade by trade."""
    if closed is None or not len(closed):
        return None
    profit = pd.Series(closed["profit"].to_numpy(dtype=float))
    won, lost = profit[profit > 0], profit[profit < 0]
    gross_lost = float(-lost.sum())
    return {"trades": int(len(profit)),
            "win_rate_pct": PERCENT * float((profit > 0).mean()),
            "average_win": float(won.mean()) if len(won) else 0.0,
            "average_loss": float(lost.mean()) if len(lost) else 0.0,
            "expectancy": float(profit.mean()),
            # Infinite when nothing was lost, which is a fact about the sample
            # and not a good score; None says so rather than printing inf.
            "profit_factor": (float(won.sum()) / gross_lost) if gross_lost > 0 else None,
            "largest_win": float(profit.max()), "largest_loss": float(profit.min())}


def with_cash_credited(curve, daily, rate):
    """The same returns, if idle cash had earned the bill instead of nothing.

    The simulation holds cash at zero, and this account is 96% cash. Measured
    that way its Sharpe is mostly the opportunity cost of not owning T-bills,
    which is a fact about the simulation and not about the strategy. Crediting
    the unexposed share at the risk-free separates the two, and both are
    reported because each answers a different question: the uncredited one is
    what the simulated account literally did, the credited one is what the
    strategy did to an account that was otherwise sensibly parked.
    """
    if "exposure" not in curve:
        return None
    idle = 1 - curve["exposure"].to_numpy(dtype=float)[1:len(daily) + 1]
    return np.asarray(daily) + idle * np.asarray(rate)


def report(curve, closed=None, rate=None, exposure_pct=None):
    """Every ratio the task asks for, on one curve, with what it was measured against."""
    curve = curve.reset_index(drop=True)
    daily = returns(curve)
    rate = risk_free(curve["date"].iloc[1:]) if rate is None else np.asarray(rate)[-len(daily):]
    ratio = sharpe(daily, rate)
    credited = with_cash_credited(curve, daily, rate)
    annual_rf = PERCENT * (float(np.mean(rate)) + 1) ** YEAR - PERCENT
    return {"sessions": len(curve),
            "total_return_pct": PERCENT * (curve["equity"].iloc[-1] / curve["equity"].iloc[0] - 1),
            "cagr_pct": annual_return(curve),
            "risk_free_pct": annual_rf,
            "volatility_pct": PERCENT * float(np.std(daily, ddof=1)) * sqrt(YEAR),
            "sharpe": ratio, "sortino": sortino(daily, rate),
            "sharpe_cash_credited": None if credited is None else sharpe(credited, rate),
            "cagr_cash_credited_pct": None if credited is None else
            PERCENT * ((1 + float(np.mean(credited))) ** YEAR - 1),
            **drawdown(curve),
            "exposure_pct": exposure_pct,
            "per_trade": per_trade(closed)}


def lines(numbers, name="the account"):
    """The report as text, in the order someone reads it."""
    out = [f"{name}: {numbers['sessions']:,} sessions",
           f"  total return   {numbers['total_return_pct']:+8.2f}%",
           f"  CAGR           {numbers['cagr_pct']:+8.2f}%   "
           f"against a risk-free {numbers['risk_free_pct']:+.2f}% a year",
           f"  volatility     {numbers['volatility_pct']:8.2f}%   annualised",
           f"  max drawdown   {numbers['depth_pct']:+8.2f}%   "
           f"{numbers['longest_days']:,} sessions at the longest, "
           f"{numbers['days_under_water']:,} under water in all"]
    ratio = numbers["sharpe"]
    if ratio:
        out.append(f"  Sharpe         {ratio['sharpe']:+8.2f}    "
                   f"+/- {ratio['se']:.2f} on {ratio['observations']:,} daily returns")
    if numbers["sortino"] is not None:
        out.append(f"  Sortino        {numbers['sortino']:+8.2f}")
    credited = numbers.get("sharpe_cash_credited")
    if credited:
        out += [f"  Sharpe         {credited['sharpe']:+8.2f}    "
                f"+/- {credited['se']:.2f}  IF idle cash had earned the bill",
                f"  CAGR           {numbers['cagr_cash_credited_pct']:+8.2f}%   "
                f"on the same assumption"]
    if numbers["exposure_pct"] is not None:
        out.append(f"  exposure       {numbers['exposure_pct']:8.2f}%   "
                   f"of equity, weighted by time at risk")
    trades = numbers["per_trade"]
    if trades:
        factor = ("none lost" if trades["profit_factor"] is None
                  else f"{trades['profit_factor']:.3f}")
        out += [f"  {trades['trades']:,} trades, {trades['win_rate_pct']:.1f}% profitable",
                f"  expectancy     ${trades['expectancy']:+8.2f} a trade   "
                f"profit factor {factor}",
                f"  average win    ${trades['average_win']:+8.2f}   "
                f"average loss ${trades['average_loss']:+8.2f}",
                f"  largest win    ${trades['largest_win']:+8.2f}   "
                f"largest loss ${trades['largest_loss']:+8.2f}"]
    return out
