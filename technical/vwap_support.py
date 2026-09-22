import pandas as pd
import numpy as np

from core.config import CONFIG
from technical.daily_levels import add_daily_levels
from technical.sessions import SESSION_TIMEZONE, session_keys as _session_keys  # noqa: F401

LEVELS = CONFIG["levels"]


def session_vwap(df):
    """Volume-weighted average price accumulated from each session's first bar.

    Uses each bar's own VWAP (Alpaca's trade-weighted `vwap` column) when
    present, otherwise the typical price (H+L+C)/3. On daily bars every bar is
    its own session, so the value is that day's VWAP.
    """
    if "vwap" in df.columns:
        price = df["vwap"].where(df["vwap"].notna(), (df["high"] + df["low"] + df["close"]) / 3)
    else:
        price = (df["high"] + df["low"] + df["close"]) / 3
    volume = df["volume"].fillna(0)
    session = _session_keys(df.index)
    cumulative_price_volume = (price * volume).groupby(session).cumsum()
    cumulative_volume = volume.groupby(session).cumsum()
    return cumulative_price_volume / cumulative_volume.replace(0, np.nan)


def calculate_vwap_support_indicators(df, daily=None):
    """
    Calculate VWAP and support/resistance indicators.

    Includes:
    - Session VWAP
    - Price vs VWAP
    - VWAP distance %
    - VWAP trend
    - Rolling VWAP
    - Previous day / week high, low and close, from daily sessions
    - 52-week high / low, from daily sessions plus today so far
    - Rolling support / resistance over the timeframe's own bars
    - Distance to each level and proximity flags
    - VWAP / level score

    `daily` is the symbol's daily bars. The day-based levels are read from them,
    so they mean the same thing on every timeframe. Without them a 52-week level
    cannot exist on a month of 5-minute bars and stays NaN rather than wrong.
    """

    df = df.copy()

    # =========================================================
    # SESSION VWAP (resets at every session open)
    # =========================================================

    df["VWAP"] = session_vwap(df)

    # =========================================================
    # PRICE VS VWAP
    # =========================================================

    df["price_vs_VWAP_pct"] = (
        (df["close"] - df["VWAP"])
        / df["VWAP"]
        * 100
    )

    df["above_VWAP"] = (
        df["close"] > df["VWAP"]
    )

    df["below_VWAP"] = (
        df["close"] < df["VWAP"]
    )

    # =========================================================
    # VWAP SLOPE (within the session; undefined for its first 5 bars)
    # =========================================================

    session = _session_keys(df.index)
    previous_vwap = df["VWAP"].groupby(session).shift(int(LEVELS["vwap_slope_bars"]))
    df["VWAP_slope"] = (
        (df["VWAP"] / previous_vwap - 1)
        * 100
    )

    typical_price = (
        df["high"]
        + df["low"]
        + df["close"]
    ) / 3

    df["VWAP_trend"] = "FLAT"

    df.loc[
        df["VWAP_slope"] > 0,
        "VWAP_trend"
    ] = "UP"

    df.loc[
        df["VWAP_slope"] < 0,
        "VWAP_trend"
    ] = "DOWN"

    # =========================================================
    # ROLLING VWAP
    # =========================================================

    for period in LEVELS["rolling_vwap_periods"]:
        period = int(period)

        price_volume = (
            typical_price
            * df["volume"]
        ).rolling(period).sum()

        volume_sum = (
            df["volume"]
            .rolling(period)
            .sum()
        )

        df[f"VWAP{period}"] = (
            price_volume
            / volume_sum.replace(0, np.nan)
        )

    # =========================================================
    # DAY-BASED LEVELS (previous day / week, 52 weeks)
    #
    # Read from daily sessions, never from the running timeframe, so
    # "previous day" is never "previous 5-minute bar".
    # =========================================================

    df = add_daily_levels(df, daily)

    # =========================================================
    # ROLLING SUPPORT / RESISTANCE (in bars of THIS timeframe)
    # =========================================================

    for period in LEVELS["rolling_periods"]:
        period = int(period)
        df[f"Resistance_{period}"] = df["high"].rolling(period).max().shift(1)
        df[f"Support_{period}"] = df["low"].rolling(period).min().shift(1)

    # =========================================================
    # DISTANCE TO LEVELS
    # =========================================================

    def distance_pct(level):
        return (
            (df["close"] - level)
            / level
            * 100
        )

    df["distance_to_previous_day_high_pct"] = distance_pct(df["Previous_Day_High"])
    df["distance_to_previous_day_low_pct"] = distance_pct(df["Previous_Day_Low"])
    df["distance_to_previous_week_high_pct"] = distance_pct(df["Previous_Week_High"])
    df["distance_to_previous_week_low_pct"] = distance_pct(df["Previous_Week_Low"])
    df["distance_to_52W_high_pct"] = distance_pct(df["52W_High"])
    df["distance_to_52W_low_pct"] = distance_pct(df["52W_Low"])

    for period in LEVELS["rolling_periods"]:
        period = int(period)
        df[f"distance_to_resistance{period}_pct"] = distance_pct(df[f"Resistance_{period}"])
        df[f"distance_to_support{period}_pct"] = distance_pct(df[f"Support_{period}"])

    # =========================================================
    # NEAR / BROKEN LEVELS
    # =========================================================

    near = float(LEVELS["near_level_pct"])

    for period in LEVELS["rolling_periods"]:
        period = int(period)
        resistance_distance = df[f"distance_to_resistance{period}_pct"]
        support_distance = df[f"distance_to_support{period}_pct"]
        df[f"near_resistance{period}"] = resistance_distance.abs() <= near
        df[f"near_support{period}"] = support_distance.abs() <= near
        df[f"break_above_resistance{period}"] = df["close"] > df[f"Resistance_{period}"]
        df[f"break_below_support{period}"] = df["close"] < df[f"Support_{period}"]

    # =========================================================
    # VWAP / LEVEL SCORE
    # =========================================================

    points = LEVELS["score_points"]
    score = pd.Series(0.0, index=df.index)

    score += np.where(df["above_VWAP"], points["above_vwap"], -points["above_vwap"])
    score += np.select(
        [df["VWAP_trend"] == "UP", df["VWAP_trend"] == "DOWN"],
        [points["vwap_trend"], -points["vwap_trend"]],
        0,
    )
    score += np.where(
        df["close"] > df["Previous_Day_High"], points["above_previous_day_high"], 0
    )

    fast = int(LEVELS["rolling_periods"][0])
    score += np.where(df[f"break_above_resistance{fast}"], points["break_resistance"], 0)
    score += np.where(df[f"break_below_support{fast}"], points["break_support"], 0)
    score += np.where(df[f"near_resistance{fast}"], points["near_resistance"], 0)
    score += np.where(df[f"near_support{fast}"], points["near_support"], 0)

    df["vwap_level_score"] = score.clip(-100, 100)

    # =========================================================
    # SIGNAL
    # =========================================================

    threshold = float(LEVELS["signal_threshold"])
    df["vwap_level_signal"] = "NEUTRAL"
    df.loc[df["vwap_level_score"] >= threshold, "vwap_level_signal"] = "BULLISH"
    df.loc[df["vwap_level_score"] <= -threshold, "vwap_level_signal"] = "BEARISH"

    return df


def get_latest_vwap_support_analysis(df):
    """Latest VWAP, day-based levels and rolling support/resistance."""
    latest = df.iloc[-1]

    summary = {
        "VWAP": latest["VWAP"],
        "price_vs_VWAP_pct": latest["price_vs_VWAP_pct"],
        "above_VWAP": bool(latest["above_VWAP"]),
        "below_VWAP": bool(latest["below_VWAP"]),
        "VWAP_slope": latest["VWAP_slope"],
        "VWAP_trend": latest["VWAP_trend"],
        "VWAP20": latest["VWAP20"],
        "VWAP50": latest["VWAP50"],

        "Day_High": latest["Day_High"],
        "Day_Low": latest["Day_Low"],

        "Previous_Day_High": latest["Previous_Day_High"],
        "Previous_Day_Low": latest["Previous_Day_Low"],
        "Previous_Day_Close": latest["Previous_Day_Close"],
        "Previous_Week_High": latest["Previous_Week_High"],
        "Previous_Week_Low": latest["Previous_Week_Low"],
        "52W_High": latest["52W_High"],
        "52W_Low": latest["52W_Low"],

        "distance_to_previous_day_high_pct": latest["distance_to_previous_day_high_pct"],
        "distance_to_previous_day_low_pct": latest["distance_to_previous_day_low_pct"],
        "distance_to_previous_week_high_pct": latest["distance_to_previous_week_high_pct"],
        "distance_to_previous_week_low_pct": latest["distance_to_previous_week_low_pct"],
        "distance_to_52W_high_pct": latest["distance_to_52W_high_pct"],
        "distance_to_52W_low_pct": latest["distance_to_52W_low_pct"],

        "vwap_level_score": latest["vwap_level_score"],
        "vwap_level_signal": latest["vwap_level_signal"],
    }

    for period in LEVELS["rolling_periods"]:
        period = int(period)
        summary[f"Resistance_{period}"] = latest[f"Resistance_{period}"]
        summary[f"Support_{period}"] = latest[f"Support_{period}"]
        summary[f"distance_to_resistance{period}_pct"] = latest[f"distance_to_resistance{period}_pct"]
        summary[f"distance_to_support{period}_pct"] = latest[f"distance_to_support{period}_pct"]
        summary[f"near_resistance{period}"] = bool(latest[f"near_resistance{period}"])
        summary[f"near_support{period}"] = bool(latest[f"near_support{period}"])
        summary[f"break_above_resistance{period}"] = bool(latest[f"break_above_resistance{period}"])
        summary[f"break_below_support{period}"] = bool(latest[f"break_below_support{period}"])

    return summary
