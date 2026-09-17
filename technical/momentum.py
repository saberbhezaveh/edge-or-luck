import pandas as pd
import numpy as np


def calculate_momentum_indicators(df):
    """
    Calculate comprehensive momentum indicators.

    Includes:
    - RSI 7 / 14 / 21
    - MACD 12 / 26 / 9
    - Stochastic %K / %D
    - Williams %R
    - ROC 5 / 10 / 20
    - ADX
    - +DI / -DI
    - Momentum score
    """

    df = df.copy()

    # =========================================================
    # RSI
    # =========================================================

    for period in [7, 14, 21]:

        delta = df["close"].diff()

        gain = delta.clip(lower=0)
        loss = -delta.clip(upper=0)

        avg_gain = gain.ewm(
            alpha=1 / period,
            adjust=False
        ).mean()

        avg_loss = loss.ewm(
            alpha=1 / period,
            adjust=False
        ).mean()

        rs = avg_gain / avg_loss.replace(0, np.nan)

        df[f"RSI{period}"] = (
            100 - (100 / (1 + rs))
        )

    # =========================================================
    # MACD
    # =========================================================

    ema12 = df["close"].ewm(
        span=12,
        adjust=False
    ).mean()

    ema26 = df["close"].ewm(
        span=26,
        adjust=False
    ).mean()

    df["MACD"] = ema12 - ema26

    df["MACD_signal"] = df["MACD"].ewm(
        span=9,
        adjust=False
    ).mean()

    df["MACD_histogram"] = (
        df["MACD"] - df["MACD_signal"]
    )

    df["MACD_bullish"] = (
        df["MACD"] > df["MACD_signal"]
    )

    df["MACD_cross_up"] = (
        (df["MACD"] > df["MACD_signal"])
        &
        (df["MACD"].shift(1) <= df["MACD_signal"].shift(1))
    )

    df["MACD_cross_down"] = (
        (df["MACD"] < df["MACD_signal"])
        &
        (df["MACD"].shift(1) >= df["MACD_signal"].shift(1))
    )

    # =========================================================
    # STOCHASTIC
    # =========================================================

    lowest_low = df["low"].rolling(14).min()
    highest_high = df["high"].rolling(14).max()

    price_range = (
        highest_high - lowest_low
    ).replace(0, np.nan)

    df["Stoch_K"] = (
        (df["close"] - lowest_low)
        / price_range
        * 100
    )

    df["Stoch_D"] = (
        df["Stoch_K"]
        .rolling(3)
        .mean()
    )

    df["Stoch_bullish"] = (
        df["Stoch_K"] > df["Stoch_D"]
    )

    df["Stoch_overbought"] = (
        df["Stoch_K"] > 80
    )

    df["Stoch_oversold"] = (
        df["Stoch_K"] < 20
    )

    # =========================================================
    # WILLIAMS %R
    # =========================================================

    df["Williams_R"] = (
        (highest_high - df["close"])
        / price_range
        * -100
    )

    # =========================================================
    # RATE OF CHANGE
    # =========================================================

    for period in [5, 10, 20]:

        df[f"ROC{period}"] = (
            df["close"].pct_change(periods=period)
            * 100
        )

    # =========================================================
    # ADX / +DI / -DI
    # =========================================================

    high = df["high"]
    low = df["low"]
    close = df["close"]

    prev_high = high.shift(1)
    prev_low = low.shift(1)
    prev_close = close.shift(1)

    # True Range

    tr1 = high - low
    tr2 = (high - prev_close).abs()
    tr3 = (low - prev_close).abs()

    true_range = pd.concat(
        [tr1, tr2, tr3],
        axis=1
    ).max(axis=1)

    # Directional Movement

    up_move = high - prev_high
    down_move = prev_low - low

    plus_dm = pd.Series(
        np.where(
            (up_move > down_move) & (up_move > 0),
            up_move,
            0
        ),
        index=df.index
    )

    minus_dm = pd.Series(
        np.where(
            (down_move > up_move) & (down_move > 0),
            down_move,
            0
        ),
        index=df.index
    )

    # Wilder smoothing

    period = 14

    atr = true_range.ewm(
        alpha=1 / period,
        adjust=False
    ).mean()

    plus_dm_smoothed = plus_dm.ewm(
        alpha=1 / period,
        adjust=False
    ).mean()

    minus_dm_smoothed = minus_dm.ewm(
        alpha=1 / period,
        adjust=False
    ).mean()

    df["Plus_DI"] = (
        100
        * plus_dm_smoothed
        / atr.replace(0, np.nan)
    )

    df["Minus_DI"] = (
        100
        * minus_dm_smoothed
        / atr.replace(0, np.nan)
    )

    dx = (
        100
        * (df["Plus_DI"] - df["Minus_DI"]).abs()
        /
        (df["Plus_DI"] + df["Minus_DI"])
            .replace(0, np.nan)
    )

    df["ADX"] = dx.ewm(
        alpha=1 / period,
        adjust=False
    ).mean()

    # =========================================================
    # MOMENTUM SCORE
    # =========================================================

    score = pd.Series(
        0.0,
        index=df.index
    )

    # RSI14
    score += np.where(
        df["RSI14"] > 50,
        20,
        -20
    )

    # MACD
    score += np.where(
        df["MACD"] > df["MACD_signal"],
        20,
        -20
    )

    # Stochastic
    score += np.where(
        df["Stoch_K"] > df["Stoch_D"],
        15,
        -15
    )

    # ROC
    score += np.where(
        df["ROC10"] > 0,
        15,
        -15
    )

    # Directional movement
    score += np.where(
        df["Plus_DI"] > df["Minus_DI"],
        15,
        -15
    )

    # ADX confirms strength
    score += np.where(
        df["ADX"] > 25,
        np.where(
            df["Plus_DI"] > df["Minus_DI"],
            15,
            -15
        ),
        0
    )

    df["momentum_score"] = score.clip(
        -100,
        100
    )

    # =========================================================
    # MOMENTUM CLASSIFICATION
    # =========================================================

    df["momentum"] = "NEUTRAL"

    df.loc[
        df["momentum_score"] >= 50,
        "momentum"
    ] = "BULLISH"

    df.loc[
        df["momentum_score"] <= -50,
        "momentum"
    ] = "BEARISH"

    return df


def get_latest_momentum_analysis(df):
    """
    Return a clean summary of the latest momentum conditions.
    """

    latest = df.iloc[-1]

    return {

        "RSI7": latest["RSI7"],
        "RSI14": latest["RSI14"],
        "RSI21": latest["RSI21"],

        "MACD": latest["MACD"],
        "MACD_signal": latest["MACD_signal"],
        "MACD_histogram": latest["MACD_histogram"],

        "MACD_cross_up": bool(
            latest["MACD_cross_up"]
        ),

        "MACD_cross_down": bool(
            latest["MACD_cross_down"]
        ),

        "Stoch_K": latest["Stoch_K"],
        "Stoch_D": latest["Stoch_D"],

        "Williams_R": latest["Williams_R"],

        "ROC5": latest["ROC5"],
        "ROC10": latest["ROC10"],
        "ROC20": latest["ROC20"],

        "ADX": latest["ADX"],
        "Plus_DI": latest["Plus_DI"],
        "Minus_DI": latest["Minus_DI"],

        "momentum_score": latest["momentum_score"],
        "momentum": latest["momentum"],
    }
