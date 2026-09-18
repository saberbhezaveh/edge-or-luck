"""Momentum: RSI, MACD, Stochastic, Williams %R, ROC, ADX and a score.

Every indicator here follows its published definition, and tests/test_momentum.py
checks each one against an independent implementation written from that
definition (plus Wilder's own worked RSI example).

Two things the reference tests caught in the previous version:
  * RSI divided by a zero average loss, so a stretch with no down bar produced
    NaN instead of 100 -- and NaN fails `RSI > 50`, which handed a bearish score
    to the strongest uptrends.
  * Wilder smoothing was seeded from the first observation, so RSI14 and ADX
    reported numbers after two bars. See technical/true_range.wilder_average.
"""
import numpy as np
import pandas as pd

from core.config import CONFIG
from technical.true_range import average_true_range, wilder_average

MOMENTUM = CONFIG["momentum"]


def relative_strength_index(close, period):
    """Wilder's RSI. No losses in the window is 100, no gains is 0."""
    delta = close.diff()
    gain = wilder_average(delta.clip(lower=0), period)
    loss = wilder_average(-delta.clip(upper=0), period)

    rsi = 100 - 100 / (1 + gain / loss.replace(0, np.nan))
    flat = (gain == 0) & (loss == 0)
    return rsi.where(loss != 0, 100.0).where(~flat, 50.0).where(gain.notna())


def moving_average_convergence_divergence(close, fast, slow, signal):
    """MACD line, signal line and histogram, from unadjusted EMAs."""
    macd = close.ewm(span=fast, adjust=False).mean() - close.ewm(span=slow, adjust=False).mean()
    signal_line = macd.ewm(span=signal, adjust=False).mean()
    return macd, signal_line, macd - signal_line


def stochastic(df, period, smoothing):
    """Fast %K over the period's range, and %D as its simple average."""
    lowest = df["low"].rolling(period).min()
    highest = df["high"].rolling(period).max()
    span = (highest - lowest).replace(0, np.nan)
    percent_k = (df["close"] - lowest) / span * 100
    return percent_k, percent_k.rolling(smoothing).mean()


def williams_percent_r(df, period):
    """Williams %R: the same range as the stochastic, mapped to -100..0."""
    lowest = df["low"].rolling(period).min()
    highest = df["high"].rolling(period).max()
    span = (highest - lowest).replace(0, np.nan)
    return (highest - df["close"]) / span * -100


def directional_movement(df, period):
    """Wilder's +DI, -DI and ADX, sharing the frame's cached ATR."""
    up_move = df["high"].diff()
    down_move = -df["low"].diff()

    plus = pd.Series(np.where((up_move > down_move) & (up_move > 0), up_move, 0.0), index=df.index)
    minus = pd.Series(np.where((down_move > up_move) & (down_move > 0), down_move, 0.0), index=df.index)

    atr = average_true_range(df, period)
    plus_di = 100 * wilder_average(plus, period) / atr.replace(0, np.nan)
    minus_di = 100 * wilder_average(minus, period) / atr.replace(0, np.nan)

    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)
    return plus_di, minus_di, wilder_average(dx, period)


def calculate_momentum_indicators(df):
    df = df.copy()

    # =========================================================
    # RSI
    # =========================================================
    for period in MOMENTUM["rsi_periods"]:
        period = int(period)
        df[f"RSI{period}"] = relative_strength_index(df["close"], period)
    df["RSI"] = df[f"RSI{int(MOMENTUM['rsi_reference_period'])}"]

    # =========================================================
    # MACD
    # =========================================================
    df["MACD"], df["MACD_signal"], df["MACD_histogram"] = moving_average_convergence_divergence(
        df["close"], int(MOMENTUM["macd_fast"]), int(MOMENTUM["macd_slow"]), int(MOMENTUM["macd_signal"])
    )
    above = df["MACD"] > df["MACD_signal"]
    below = df["MACD"] < df["MACD_signal"]
    df["MACD_bullish"] = above
    df["MACD_cross_up"] = above & ~above.shift(1, fill_value=False).astype(bool)
    df["MACD_cross_down"] = below & ~below.shift(1, fill_value=False).astype(bool)

    # =========================================================
    # STOCHASTIC
    # =========================================================
    df["Stoch_K"], df["Stoch_D"] = stochastic(
        df, int(MOMENTUM["stochastic_period"]), int(MOMENTUM["stochastic_smoothing"])
    )
    df["Stoch_bullish"] = df["Stoch_K"] > df["Stoch_D"]
    df["Stoch_overbought"] = df["Stoch_K"] > float(MOMENTUM["stochastic_overbought"])
    df["Stoch_oversold"] = df["Stoch_K"] < float(MOMENTUM["stochastic_oversold"])

    # =========================================================
    # WILLIAMS %R
    # =========================================================
    df["Williams_R"] = williams_percent_r(df, int(MOMENTUM["williams_period"]))

    # =========================================================
    # RATE OF CHANGE
    # =========================================================
    for period in MOMENTUM["roc_periods"]:
        period = int(period)
        df[f"ROC{period}"] = df["close"].pct_change(periods=period, fill_method=None) * 100

    # =========================================================
    # ADX / +DI / -DI
    # =========================================================
    df["Plus_DI"], df["Minus_DI"], df["ADX"] = directional_movement(df, int(MOMENTUM["adx_period"]))
    df["ADX_trending"] = df["ADX"] > float(MOMENTUM["adx_trending"])

    # =========================================================
    # MOMENTUM SCORE
    # =========================================================
    points = MOMENTUM["score_points"]
    roc = df[f"ROC{int(MOMENTUM['roc_reference_period'])}"]
    bullish_dm = df["Plus_DI"] > df["Minus_DI"]

    score = pd.Series(0.0, index=df.index)
    score += np.where(df["RSI"] > 50, points["rsi"], -points["rsi"])
    score += np.where(df["MACD"] > df["MACD_signal"], points["macd"], -points["macd"])
    score += np.where(df["Stoch_K"] > df["Stoch_D"], points["stochastic"], -points["stochastic"])
    score += np.where(roc > 0, points["roc"], -points["roc"])
    score += np.where(bullish_dm, points["directional"], -points["directional"])
    score += np.where(
        df["ADX_trending"],
        np.where(bullish_dm, points["adx_confirmation"], -points["adx_confirmation"]),
        0,
    )

    df["momentum_score"] = score.clip(-100, 100)

    # =========================================================
    # CLASSIFICATION
    # =========================================================
    threshold = float(MOMENTUM["signal_threshold"])
    df["momentum"] = "NEUTRAL"
    df.loc[df["momentum_score"] >= threshold, "momentum"] = "BULLISH"
    df.loc[df["momentum_score"] <= -threshold, "momentum"] = "BEARISH"

    return df


def get_latest_momentum_analysis(df):
    """Clean summary of the latest momentum conditions."""
    latest = df.iloc[-1]

    summary = {
        "RSI": latest["RSI"],
        "MACD": latest["MACD"],
        "MACD_signal": latest["MACD_signal"],
        "MACD_histogram": latest["MACD_histogram"],
        "MACD_cross_up": bool(latest["MACD_cross_up"]),
        "MACD_cross_down": bool(latest["MACD_cross_down"]),
        "Stoch_K": latest["Stoch_K"],
        "Stoch_D": latest["Stoch_D"],
        "Stoch_overbought": bool(latest["Stoch_overbought"]),
        "Stoch_oversold": bool(latest["Stoch_oversold"]),
        "Williams_R": latest["Williams_R"],
        "ADX": latest["ADX"],
        "ADX_trending": bool(latest["ADX_trending"]),
        "Plus_DI": latest["Plus_DI"],
        "Minus_DI": latest["Minus_DI"],
        "momentum_score": latest["momentum_score"],
        "momentum": latest["momentum"],
    }
    for period in MOMENTUM["rsi_periods"]:
        summary[f"RSI{int(period)}"] = latest[f"RSI{int(period)}"]
    for period in MOMENTUM["roc_periods"]:
        summary[f"ROC{int(period)}"] = latest[f"ROC{int(period)}"]
    return summary
