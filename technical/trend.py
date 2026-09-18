"""Trend: EMA/SMA stack, slopes, crosses, classification and a signed strength.

`trend_strength` runs -100..+100, like every other engine score. It used to run
0..100: each test paid its points when it passed and nothing when it failed, so
a perfectly bearish chart scored 0. Since the alignment layer takes the sign
from the trend label and the magnitude from this number, the trend engine --
the heaviest component of the directional bias -- could argue for a long at full
strength and never argue for a short at all.

Moving averages are NaN until their window has filled. The EMAs previously had
no minimum, so EMA200 reported a value on the third bar and the trend
classification that reads it was built on nothing.
"""
import numpy as np
import pandas as pd

from core.config import CONFIG

TREND = CONFIG["trend"]

EMA_PERIODS = [int(p) for p in TREND["ema_periods"]]
SMA_PERIODS = [int(p) for p in TREND["sma_periods"]]
STACK = [(int(fast), int(slow)) for fast, slow in TREND["stack"]]


def exponential_moving_average(close, period):
    """EMA with span = period, undefined until the window has filled."""
    period = int(period)
    return close.ewm(span=period, adjust=False, min_periods=period).mean()


def simple_moving_average(close, period):
    period = int(period)
    return close.rolling(period, min_periods=period).mean()


def _crossed(above, known):
    """Bars where the stack order flips, ignoring the undefined start."""
    was_known = known.shift(1, fill_value=False)
    flipped = above != above.shift(1, fill_value=False)
    return known & was_known & flipped


def calculate_trend_indicators(df):
    df = df.copy()

    # =========================================================
    # MOVING AVERAGES
    # =========================================================
    for period in EMA_PERIODS:
        df[f"EMA{period}"] = exponential_moving_average(df["close"], period)
    for period in SMA_PERIODS:
        df[f"SMA{period}"] = simple_moving_average(df["close"], period)

    # =========================================================
    # SLOPES AND DISTANCE
    # =========================================================
    for period in EMA_PERIODS:
        df[f"EMA{period}_slope"] = df[f"EMA{period}"].pct_change(fill_method=None) * 100
        df[f"price_vs_EMA{period}_pct"] = (df["close"] - df[f"EMA{period}"]) / df[f"EMA{period}"] * 100
    for period in SMA_PERIODS:
        df[f"price_vs_SMA{period}_pct"] = (df["close"] - df[f"SMA{period}"]) / df[f"SMA{period}"] * 100

    # =========================================================
    # CROSSES
    # =========================================================
    for fast, slow in [tuple(TREND["fast_cross"]), tuple(TREND["slow_cross"])]:
        fast, slow = int(fast), int(slow)
        known = df[f"EMA{fast}"].notna() & df[f"EMA{slow}"].notna()
        above = (df[f"EMA{fast}"] > df[f"EMA{slow}"]) & known
        crossed = _crossed(above, known)
        df[f"EMA{fast}_above_EMA{slow}"] = above
        df[f"EMA{fast}_cross_EMA{slow}"] = crossed
        df[f"GoldenCross_{fast}_{slow}"] = crossed & above
        df[f"DeathCross_{fast}_{slow}"] = crossed & ~above

    # =========================================================
    # TREND CLASSIFICATION
    # =========================================================
    fastest, slowest = STACK[0][0], STACK[-1][1]
    known = df[f"EMA{fastest}"].notna() & df[f"EMA{slowest}"].notna()

    rising = known & (df["close"] > df[f"EMA{fastest}"])
    falling = known & (df["close"] < df[f"EMA{fastest}"])
    for fast, slow in STACK:
        rising &= df[f"EMA{fast}"] > df[f"EMA{slow}"]
        falling &= df[f"EMA{fast}"] < df[f"EMA{slow}"]

    df["trend"] = np.select([rising, falling], ["BULLISH", "BEARISH"], "NEUTRAL")

    # =========================================================
    # TREND STRENGTH, -100 .. +100
    # =========================================================
    points = TREND["strength_points"]
    score = pd.Series(0.0, index=df.index)

    above_fast = float(points["close_above_ema"])
    score += np.where(df["close"] > df[f"EMA{fastest}"], above_fast, -above_fast)

    stack_points = float(points["ema_stack"])
    for fast, slow in STACK:
        score += np.where(df[f"EMA{fast}"] > df[f"EMA{slow}"], stack_points, -stack_points)

    slope_points = float(points["slope"])
    for period in TREND["slope_periods"]:
        score += np.where(df[f"EMA{int(period)}_slope"] > 0, slope_points, -slope_points)

    df["trend_strength"] = score.clip(-100, 100).where(known)

    return df


def get_latest_trend_analysis(df):
    """Clean summary of the latest trend conditions."""
    latest = df.iloc[-1]
    fast, slow = int(TREND["slow_cross"][0]), int(TREND["slow_cross"][1])

    summary = {
        "trend": latest["trend"],
        "trend_strength": latest["trend_strength"],
        "close": latest["close"],
        f"GoldenCross_{fast}_{slow}": bool(latest[f"GoldenCross_{fast}_{slow}"]),
        f"DeathCross_{fast}_{slow}": bool(latest[f"DeathCross_{fast}_{slow}"]),
        # kept under the old names so existing readers keep working
        "GoldenCross_50_200": bool(latest[f"GoldenCross_{fast}_{slow}"]),
        "DeathCross_50_200": bool(latest[f"DeathCross_{fast}_{slow}"]),
    }
    for period in EMA_PERIODS:
        summary[f"EMA{period}"] = latest[f"EMA{period}"]
        summary[f"EMA{period}_slope"] = latest[f"EMA{period}_slope"]
        summary[f"price_vs_EMA{period}_pct"] = latest[f"price_vs_EMA{period}_pct"]
    for period in SMA_PERIODS:
        summary[f"SMA{period}"] = latest[f"SMA{period}"]
        summary[f"price_vs_SMA{period}_pct"] = latest[f"price_vs_SMA{period}_pct"]
    return summary
