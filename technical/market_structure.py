"""Market structure from confirmed swings: HH/HL/LH/LL, BOS, CHoCH, trend and score.

No look-ahead. A swing high at bar i needs `k` bars on each side, so it is only
known at bar i + k; every column records it on that confirmation bar. Values
at bar t therefore depend only on bars up to t, and the latest bar carries a
real, persistent structure state instead of the old event-only score.
"""
import numpy as np
import pandas as pd

from core.config import CONFIG

STRUCTURE = CONFIG["structure"]
_SIGNS = {"BULLISH": 1, "BEARISH": -1, "NEUTRAL": 0}


def _confirmed_swings(series, window, find_high):
    """Boolean confirmation flags and the swing level, both aligned to the confirmation bar."""
    candidate = series.shift(window)                               # bar i seen from t = i + window
    left = series.shift(window + 1).rolling(window, min_periods=window)
    right = series.rolling(window, min_periods=window)             # bars i+1 .. i+window
    if find_high:
        confirmed = (candidate > left.max()) & (candidate >= right.max())
    else:
        confirmed = (candidate < left.min()) & (candidate <= right.min())
    confirmed = confirmed.fillna(False).astype(bool)
    return confirmed, candidate.where(confirmed)


def _classify(levels, confirmed, higher_label, lower_label):
    """+1 / -1 for a higher / lower swing than the previous confirmed one, on confirmation bars."""
    event_levels = levels[confirmed]
    previous = event_levels.shift(1)
    change = pd.Series(np.select([event_levels > previous, event_levels < previous], [1, -1], 0),
                       index=event_levels.index, dtype=float)
    change[previous.isna()] = np.nan
    result = pd.Series(np.nan, index=levels.index)
    result[change.index] = change
    return result, previous.reindex(levels.index)


def _recent(flags, bars):
    """True while an event happened within the last `bars` bars (inclusive)."""
    return flags.astype(int).rolling(bars, min_periods=1).max().astype(bool)


def calculate_market_structure(df, swing_window=None):
    df = df.copy()
    k = int(swing_window or STRUCTURE["swing_window"])
    points = STRUCTURE["points"]

    # ---- confirmed swings
    df["Swing_High"], df["Swing_High_Price"] = _confirmed_swings(df["high"], k, find_high=True)
    df["Swing_Low"], df["Swing_Low_Price"] = _confirmed_swings(df["low"], k, find_high=False)
    df["Last_Swing_High"] = df["Swing_High_Price"].ffill()
    df["Last_Swing_Low"] = df["Swing_Low_Price"].ffill()

    high_class, previous_high = _classify(df["Swing_High_Price"], df["Swing_High"], "HH", "LH")
    low_class, previous_low = _classify(df["Swing_Low_Price"], df["Swing_Low"], "HL", "LL")
    df["Previous_Swing_High"] = previous_high.ffill()
    df["Previous_Swing_Low"] = previous_low.ffill()

    df["Higher_High"] = high_class.eq(1)
    df["Lower_High"] = high_class.eq(-1)
    df["Higher_Low"] = low_class.eq(1)
    df["Lower_Low"] = low_class.eq(-1)
    df["HH_Event"], df["HL_Event"] = df["Higher_High"], df["Higher_Low"]
    df["LH_Event"], df["LL_Event"] = df["Lower_High"], df["Lower_Low"]

    # Latest classification of each swing side stays in force until the next swing.
    last_high_class = high_class.ffill().fillna(0)
    last_low_class = low_class.ffill().fillna(0)

    # ---- trend: both sides agree, otherwise neutral (transition)
    both = last_high_class + last_low_class
    df["Structure_Trend"] = np.select([both == 2, both == -2], ["BULLISH", "BEARISH"], "NEUTRAL")

    # ---- break of structure against the last confirmed swing known on the previous bar
    prior_high = df["Last_Swing_High"].shift(1)
    prior_low = df["Last_Swing_Low"].shift(1)
    previous_close = df["close"].shift(1)
    df["Bullish_BOS"] = ((df["close"] > prior_high) & (previous_close <= prior_high)).fillna(False).astype(bool)
    df["Bearish_BOS"] = ((df["close"] < prior_low) & (previous_close >= prior_low)).fillna(False).astype(bool)
    df["BOS"] = df["Bullish_BOS"] | df["Bearish_BOS"]

    previous_trend = df["Structure_Trend"].shift(1)
    df["Bullish_CHoCH"] = df["Bullish_BOS"] & previous_trend.eq("BEARISH")
    df["Bearish_CHoCH"] = df["Bearish_BOS"] & previous_trend.eq("BULLISH")
    df["CHoCH"] = df["Bullish_CHoCH"] | df["Bearish_CHoCH"]

    # ---- distances
    df["Distance_to_Swing_High_pct"] = (df["close"] - df["Last_Swing_High"]) / df["Last_Swing_High"] * 100
    df["Distance_to_Swing_Low_pct"] = (df["close"] - df["Last_Swing_Low"]) / df["Last_Swing_Low"] * 100

    # ---- persistent score at every bar
    memory = int(STRUCTURE["bos_memory_bars"])
    bos_direction = pd.Series(np.select([df["Bullish_BOS"], df["Bearish_BOS"]], [1, -1], np.nan), index=df.index).ffill()
    recent_bos = _recent(df["BOS"], memory)
    choch_direction = pd.Series(np.select([df["Bullish_CHoCH"], df["Bearish_CHoCH"]], [1, -1], np.nan), index=df.index).ffill()
    recent_choch = _recent(df["CHoCH"], memory)

    score = (
        points["swing_class"] * (last_high_class + last_low_class)
        + points["bos"] * bos_direction.where(recent_bos, 0).fillna(0)
        + points["choch"] * choch_direction.where(recent_choch, 0).fillna(0)
    )
    df["Structure_Score"] = score.clip(-100, 100)
    threshold = STRUCTURE["signal_threshold"]
    df["Structure_Signal"] = np.select([df["Structure_Score"] >= threshold, df["Structure_Score"] <= -threshold],
                                       ["BULLISH", "BEARISH"], "NEUTRAL")
    df["Structure_Strength"] = df["Structure_Score"].abs()
    return df


def get_latest_market_structure_analysis(df):
    latest = df.iloc[-1]
    flags = ("Swing_High", "Swing_Low", "Higher_High", "Higher_Low", "Lower_High", "Lower_Low",
             "Bullish_BOS", "Bearish_BOS", "BOS", "Bullish_CHoCH", "Bearish_CHoCH", "CHoCH")
    values = ("Last_Swing_High", "Last_Swing_Low", "Previous_Swing_High", "Previous_Swing_Low",
              "Structure_Trend", "Distance_to_Swing_High_pct", "Distance_to_Swing_Low_pct",
              "Structure_Score", "Structure_Strength", "Structure_Signal")
    result = {name: bool(latest[name]) for name in flags}
    result.update({name: latest[name] for name in values})
    return result
