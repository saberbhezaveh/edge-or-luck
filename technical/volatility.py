"""Volatility: ATR, Bollinger Bands, historical volatility, regime and score.

Historical volatility is annualised with the number of bars that timeframe
really produces in a year, not a fixed sqrt(252). A 5-minute bar is not a day:
scaling the standard deviation of 5-minute returns by sqrt(252) understates the
annual figure by sqrt(78). With the right factor, HV20 on 5Min and HV20 on 1D
are on the same scale and can be compared, ranked and fed to the same regime
thresholds.

Intraday HV also drops the first return of each session. That return spans the
overnight gap (17.5 hours), not one bar, so keeping it would let a single
observation dominate an intraday window and make every session open look like
a volatility explosion.

All periods, thresholds and score points come from config.toml [volatility].
"""
import numpy as np
import pandas as pd

from core.config import CONFIG
from technical.sessions import session_starts

VOLATILITY = CONFIG["volatility"]

SESSIONS_PER_YEAR = float(VOLATILITY["sessions_per_year"])
BARS_PER_SESSION = {str(k): float(v) for k, v in VOLATILITY["bars_per_session"].items()}

# Nominal length of one bar, used only to recognise a timeframe from its index.
TIMEFRAME_MINUTES = {"1Min": 1.0, "5Min": 5.0, "15Min": 15.0, "1H": 60.0, "4H": 240.0}


def bars_per_year(timeframe):
    """How many bars of this timeframe a full trading year contains."""
    name = str(timeframe)
    if name not in BARS_PER_SESSION:
        raise ValueError(
            f"unknown timeframe {name!r}; add it to config.toml [volatility].bars_per_session "
            f"(known: {sorted(BARS_PER_SESSION)})"
        )
    return BARS_PER_SESSION[name] * SESSIONS_PER_YEAR


def annualization_factor(timeframe):
    """Multiplier that turns a per-bar return standard deviation into an annual one."""
    return float(np.sqrt(bars_per_year(timeframe)))


def infer_timeframe(index):
    """Recognise the bar timeframe from the index spacing, or None.

    Only gaps inside one session count, so the overnight gap and weekends never
    distort the estimate. A frame with one bar per session is daily.
    """
    if len(index) < 3:
        return None
    index = pd.DatetimeIndex(index)
    minutes = pd.Series(index).diff().dt.total_seconds().div(60.0)
    same_session = ~session_starts(index).to_numpy()
    intraday = minutes.to_numpy()[same_session]
    intraday = intraday[np.isfinite(intraday) & (intraday > 0)]
    if intraday.size == 0:
        return "1D"
    spacing = float(np.median(intraday))
    for name, size in TIMEFRAME_MINUTES.items():
        if abs(spacing - size) <= max(0.5, size * 0.1):
            return name
    return None


def resolve_timeframe(df, timeframe=None):
    """The timeframe to annualise with: the caller's, else read from the index."""
    if timeframe is not None:
        name = str(timeframe)
        if name not in BARS_PER_SESSION:
            raise ValueError(f"unknown timeframe {name!r}; see config.toml [volatility]")
        return name
    inferred = infer_timeframe(df.index)
    if inferred is None:
        raise ValueError(
            "cannot tell the timeframe from the bar index; "
            "pass timeframe= to calculate_volatility_indicators()"
        )
    return inferred


def true_range(df):
    """Classic true range: today's span, or the gap from the previous close."""
    previous_close = df["close"].shift(1)
    return pd.concat(
        [
            df["high"] - df["low"],
            (df["high"] - previous_close).abs(),
            (df["low"] - previous_close).abs(),
        ],
        axis=1,
    ).max(axis=1)


def bar_returns(df, timeframe):
    """Log returns, with each session's first (overnight) return removed intraday."""
    returns = np.log(df["close"] / df["close"].shift(1))
    intraday = BARS_PER_SESSION[timeframe] > 1
    if intraday and VOLATILITY["exclude_overnight_return"]:
        returns = returns.mask(session_starts(df.index))
    return returns


def historical_volatility(df, timeframe, periods=None):
    """Annualised standard deviation of returns, in percent, per period.

    The rolling window is taken over the *usable* returns only, so a window of
    20 always holds 20 real within-session observations; the result is written
    back on the original index and carried over the skipped session opens.
    """
    periods = periods or VOLATILITY["hv_periods"]
    returns = bar_returns(df, timeframe)
    usable = returns.dropna()
    factor = annualization_factor(timeframe) * 100.0
    out = {}
    for period in periods:
        period = int(period)
        rolled = usable.rolling(period, min_periods=period).std(ddof=1)
        out[period] = rolled.reindex(df.index).ffill() * factor
    return out


def percentile_lookback(timeframe):
    """Percentile window in bars: a fixed number of sessions, capped for speed."""
    wanted = VOLATILITY["percentile_sessions"] * BARS_PER_SESSION[timeframe]
    capped = min(float(wanted), float(VOLATILITY["percentile_max_bars"]))
    return int(max(capped, float(VOLATILITY["percentile_min_bars"])))


def calculate_volatility_indicators(df, timeframe=None):
    """ATR, Bollinger Bands, historical volatility, percentile, regime and score."""
    df = df.copy()
    tf = resolve_timeframe(df, timeframe)

    # =========================================================
    # ATR
    # =========================================================
    tr = true_range(df)
    for period in VOLATILITY["atr_periods"]:
        period = int(period)
        df[f"ATR{period}"] = tr.ewm(alpha=1 / period, adjust=False).mean()
        df[f"ATR{period}_pct"] = df[f"ATR{period}"] / df["close"] * 100

    # =========================================================
    # BOLLINGER BANDS
    # =========================================================
    bb_period = int(VOLATILITY["bb_period"])
    bb_std = float(VOLATILITY["bb_std"])

    df["BB_middle"] = df["close"].rolling(bb_period).mean()
    rolling_std = df["close"].rolling(bb_period).std()
    df["BB_upper"] = df["BB_middle"] + bb_std * rolling_std
    df["BB_lower"] = df["BB_middle"] - bb_std * rolling_std
    df["BB_width"] = (df["BB_upper"] - df["BB_lower"]) / df["BB_middle"] * 100
    df["BB_percent_b"] = (df["close"] - df["BB_lower"]) / (df["BB_upper"] - df["BB_lower"]).replace(0, np.nan)

    # =========================================================
    # HISTORICAL VOLATILITY (annualised for THIS timeframe)
    # =========================================================
    for period, series in historical_volatility(df, tf).items():
        df[f"HistoricalVolatility{period}"] = series

    df["HV_timeframe"] = tf
    df["HV_bars_per_year"] = bars_per_year(tf)

    reference = f"HistoricalVolatility{int(VOLATILITY['hv_reference_period'])}"

    # =========================================================
    # VOLATILITY PERCENTILE
    # =========================================================
    lookback = percentile_lookback(tf)
    min_periods = int(VOLATILITY["percentile_min_bars"])
    df["volatility_lookback_bars"] = lookback
    df["volatility_percentile"] = (
        df[reference].rolling(lookback, min_periods=min(min_periods, lookback)).rank(pct=True) * 100
    )

    # =========================================================
    # VOLATILITY REGIME
    # =========================================================
    thresholds = VOLATILITY["regime_thresholds"]
    percentile = df["volatility_percentile"]

    df["volatility_regime"] = "NORMAL"
    df.loc[percentile < thresholds["low"], "volatility_regime"] = "LOW"
    df.loc[percentile > thresholds["high"], "volatility_regime"] = "HIGH"
    df.loc[percentile > thresholds["extreme"], "volatility_regime"] = "EXTREME"
    df.loc[percentile.isna(), "volatility_regime"] = "UNKNOWN"

    # =========================================================
    # VOLATILITY DIRECTION
    # =========================================================
    rising_lookback = int(VOLATILITY["rising_lookback_bars"])
    df["volatility_rising"] = df[reference] > df[reference].shift(rising_lookback)

    # =========================================================
    # VOLATILITY SCORE
    # =========================================================
    points = VOLATILITY["score_points"]
    score = pd.Series(0.0, index=df.index)
    score += np.where(df["volatility_rising"], points["rising"], -points["rising"])
    score += np.where(percentile > thresholds["high"], points["high_vol"], 0)
    score += np.where(percentile < thresholds["low"], points["low_vol"], 0)
    score += np.where(df["close"] > df["BB_middle"], points["above_bb_middle"], -points["above_bb_middle"])
    score += np.where(df["BB_percent_b"] > VOLATILITY["bb_upper_zone"], points["near_bb_upper"], 0)

    df["volatility_score"] = score.clip(-100, 100)

    return df


def get_latest_volatility_analysis(df):
    """Clean summary of the latest volatility conditions."""
    latest = df.iloc[-1]
    summary = {
        "timeframe": latest.get("HV_timeframe"),
        "bars_per_year": float(latest.get("HV_bars_per_year", np.nan)),
        "BB_middle": latest["BB_middle"],
        "BB_upper": latest["BB_upper"],
        "BB_lower": latest["BB_lower"],
        "BB_width": latest["BB_width"],
        "BB_percent_b": latest["BB_percent_b"],
        "volatility_percentile": latest["volatility_percentile"],
        "volatility_lookback_bars": int(latest["volatility_lookback_bars"]),
        "volatility_regime": latest["volatility_regime"],
        "volatility_rising": bool(latest["volatility_rising"]),
        "volatility_score": latest["volatility_score"],
    }
    for period in VOLATILITY["atr_periods"]:
        period = int(period)
        summary[f"ATR{period}"] = latest[f"ATR{period}"]
        summary[f"ATR{period}_pct"] = latest[f"ATR{period}_pct"]
    for period in VOLATILITY["hv_periods"]:
        period = int(period)
        summary[f"HistoricalVolatility{period}"] = latest[f"HistoricalVolatility{period}"]
    return summary
