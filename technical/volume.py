"""Volume engine: time-of-day relative volume, OBV, MFI, A/D line and a score.

RVOL is the part that matters and the part that was wrong. See
technical/volume_profile.py: a bar is loud or quiet relative to what this symbol
usually trades in that slot of the session, not relative to a flat average that
mostly reports the clock.

All periods, thresholds and score points come from config.toml [volume].
"""
import numpy as np
import pandas as pd

from core.config import CONFIG
from technical.volume_profile import relative_volume

VOLUME = CONFIG["volume"]


def money_flow_index(df, period):
    """Volume-weighted RSI of the typical price."""
    typical_price = (df["high"] + df["low"] + df["close"]) / 3
    raw_money_flow = typical_price * df["volume"]
    change = typical_price.diff()

    positive = raw_money_flow.where(change > 0, 0.0).rolling(period).sum()
    negative = raw_money_flow.where(change < 0, 0.0).rolling(period).sum()

    ratio = positive / negative.replace(0, np.nan)
    index = 100 - 100 / (1 + ratio)
    # All flow on one side: 100 when nothing sold, 0 when nothing bought.
    index = index.where(negative != 0, 100.0).where(~((positive == 0) & (negative == 0)), 50.0)
    return index.where(positive.notna())


def calculate_volume_indicators(df):
    """Volume averages, time-of-day RVOL, OBV, MFI, A/D line, trend and score."""
    df = df.copy()

    # =========================================================
    # VOLUME AVERAGES (used for the slow volume trend)
    # =========================================================
    periods = [int(p) for p in VOLUME["sma_periods"]]
    for period in periods:
        df[f"Volume_SMA{period}"] = df["volume"].rolling(period).mean()

    # =========================================================
    # RELATIVE VOLUME, AGAINST THE TIME OF DAY
    # =========================================================
    for column, series in relative_volume(df).items():
        df[column] = series

    df["Volume_Spike"] = df["RVOL"] >= float(VOLUME["spike_rvol"])
    df["Volume_High"] = df["RVOL"] >= float(VOLUME["high_rvol"])
    df["Volume_Low"] = df["RVOL"] <= float(VOLUME["low_rvol"])

    # =========================================================
    # OBV
    # =========================================================
    direction = np.sign(df["close"].diff().fillna(0.0))
    df["OBV"] = (direction * df["volume"]).cumsum()
    signal_line = int(VOLUME["signal_line_period"])
    df[f"OBV_SMA{signal_line}"] = df["OBV"].rolling(signal_line).mean()
    df["OBV_bullish"] = df["OBV"] > df[f"OBV_SMA{signal_line}"]

    # Net volume over the last N bars, in units of an average bar. The old
    # pct_change was meaningless: OBV starts at zero and changes sign.
    slope_bars = int(VOLUME["obv_slope_bars"])
    average_volume = df["volume"].rolling(slope_bars).mean().replace(0, np.nan)
    df["OBV_slope"] = df["OBV"].diff(slope_bars) / (average_volume * slope_bars)

    # =========================================================
    # MONEY FLOW INDEX
    # =========================================================
    mfi_period = int(VOLUME["mfi_period"])
    df[f"MFI{mfi_period}"] = money_flow_index(df, mfi_period)
    df["MFI"] = df[f"MFI{mfi_period}"]
    df["MFI_overbought"] = df["MFI"] > float(VOLUME["mfi_overbought"])
    df["MFI_oversold"] = df["MFI"] < float(VOLUME["mfi_oversold"])

    # =========================================================
    # ACCUMULATION / DISTRIBUTION
    # =========================================================
    bar_range = (df["high"] - df["low"]).replace(0, np.nan)
    money_flow_multiplier = ((df["close"] - df["low"]) - (df["high"] - df["close"])) / bar_range
    df["AD_Line"] = (money_flow_multiplier.fillna(0.0) * df["volume"]).cumsum()
    df[f"AD_SMA{signal_line}"] = df["AD_Line"].rolling(signal_line).mean()
    df["AD_bullish"] = df["AD_Line"] > df[f"AD_SMA{signal_line}"]
    df["AD_slope"] = df["AD_Line"].diff(slope_bars) / (average_volume * slope_bars)

    # =========================================================
    # VOLUME TREND
    # =========================================================
    slow, slower = f"Volume_SMA{periods[-2]}", f"Volume_SMA{periods[-1]}"
    df["Volume_trend"] = np.select(
        [df[slow] > df[slower], df[slow] < df[slower]],
        ["INCREASING", "DECREASING"],
        "NEUTRAL",
    )

    # =========================================================
    # VOLUME SCORE
    # =========================================================
    points = VOLUME["score_points"]
    score = pd.Series(0.0, index=df.index)

    score += np.select(
        [df["RVOL"] > float(VOLUME["score_rvol_high"]), df["RVOL"] < float(VOLUME["score_rvol_low"])],
        [points["rvol_high"], points["rvol_low"]],
        0,
    )
    score += np.where(df["OBV_bullish"], points["obv"], -points["obv"])
    score += np.where(df["MFI"] > 50, points["mfi"], -points["mfi"])
    score += np.where(df["AD_bullish"], points["accumulation"], -points["accumulation"])
    score += np.select(
        [df["Volume_trend"] == "INCREASING", df["Volume_trend"] == "DECREASING"],
        [points["volume_trend_up"], points["volume_trend_down"]],
        0,
    )

    df["volume_score"] = score.clip(-100, 100)

    # =========================================================
    # SIGNAL
    # =========================================================
    threshold = float(VOLUME["signal_threshold"])
    df["volume_signal"] = "NEUTRAL"
    df.loc[df["volume_score"] >= threshold, "volume_signal"] = "BULLISH"
    df.loc[df["volume_score"] <= -threshold, "volume_signal"] = "BEARISH"

    return df


def get_latest_volume_analysis(df):
    """Clean summary of the latest volume conditions."""
    latest = df.iloc[-1]
    mfi_period = int(VOLUME["mfi_period"])

    summary = {
        "volume": latest["volume"],
        "Volume_baseline": latest["Volume_baseline"],
        "RVOL": latest["RVOL"],
        "RVOL_day": latest["RVOL_day"],
        "Volume_session_to_date": latest["Volume_session_to_date"],
        "Volume_session_baseline": latest["Volume_session_baseline"],
        "Volume_Spike": bool(latest["Volume_Spike"]),
        "Volume_High": bool(latest["Volume_High"]),
        "Volume_Low": bool(latest["Volume_Low"]),
        "OBV": latest["OBV"],
        "OBV_bullish": bool(latest["OBV_bullish"]),
        "OBV_slope": latest["OBV_slope"],
        "MFI": latest["MFI"],
        f"MFI{mfi_period}": latest[f"MFI{mfi_period}"],
        "MFI_overbought": bool(latest["MFI_overbought"]),
        "MFI_oversold": bool(latest["MFI_oversold"]),
        "AD_Line": latest["AD_Line"],
        "AD_bullish": bool(latest["AD_bullish"]),
        "AD_slope": latest["AD_slope"],
        "Volume_trend": latest["Volume_trend"],
        "volume_score": latest["volume_score"],
        "volume_signal": latest["volume_signal"],
    }
    for period in VOLUME["sma_periods"]:
        summary[f"Volume_SMA{int(period)}"] = latest[f"Volume_SMA{int(period)}"]
    signal_line = int(VOLUME["signal_line_period"])
    summary[f"OBV_SMA{signal_line}"] = latest[f"OBV_SMA{signal_line}"]
    return summary
