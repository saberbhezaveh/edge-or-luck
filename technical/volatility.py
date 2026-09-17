import pandas as pd
import numpy as np


def calculate_volatility_indicators(df):
    """
    Calculate comprehensive volatility indicators.

    Includes:
    - ATR 7 / 14 / 21
    - ATR %
    - Bollinger Bands
    - Bollinger Band Width
    - Historical Volatility
    - Volatility percentile
    - Volatility regime
    """

    df = df.copy()

    # =========================================================
    # TRUE RANGE
    # =========================================================

    prev_close = df["close"].shift(1)

    tr1 = df["high"] - df["low"]
    tr2 = (df["high"] - prev_close).abs()
    tr3 = (df["low"] - prev_close).abs()

    true_range = pd.concat(
        [tr1, tr2, tr3],
        axis=1
    ).max(axis=1)

    # =========================================================
    # ATR
    # =========================================================

    for period in [7, 14, 21]:

        df[f"ATR{period}"] = true_range.ewm(
            alpha=1 / period,
            adjust=False
        ).mean()

        df[f"ATR{period}_pct"] = (
            df[f"ATR{period}"]
            / df["close"]
            * 100
        )

    # =========================================================
    # BOLLINGER BANDS
    # =========================================================

    bb_period = 20
    bb_std = 2

    df["BB_middle"] = (
        df["close"]
        .rolling(bb_period)
        .mean()
    )

    rolling_std = (
        df["close"]
        .rolling(bb_period)
        .std()
    )

    df["BB_upper"] = (
        df["BB_middle"]
        + bb_std * rolling_std
    )

    df["BB_lower"] = (
        df["BB_middle"]
        - bb_std * rolling_std
    )

    # =========================================================
    # BOLLINGER BAND WIDTH
    # =========================================================

    df["BB_width"] = (
        (df["BB_upper"] - df["BB_lower"])
        / df["BB_middle"]
        * 100
    )

    # =========================================================
    # BOLLINGER %B
    # =========================================================

    bb_range = (
        df["BB_upper"] - df["BB_lower"]
    ).replace(0, np.nan)

    df["BB_percent_b"] = (
        (df["close"] - df["BB_lower"])
        / bb_range
    )

    # =========================================================
    # HISTORICAL VOLATILITY
    # =========================================================

    daily_returns = df["close"].pct_change()

    for period in [10, 20, 30]:

        df[f"HistoricalVolatility{period}"] = (
            daily_returns
            .rolling(period)
            .std()
            * np.sqrt(252)
            * 100
        )

    # =========================================================
    # VOLATILITY PERCENTILE
    # =========================================================

    df["volatility_percentile"] = (
        df["HistoricalVolatility20"]
        .rolling(100)
        .rank(pct=True)
        * 100
    )

    # =========================================================
    # VOLATILITY REGIME
    # =========================================================

    df["volatility_regime"] = "NORMAL"

    df.loc[
        df["volatility_percentile"] < 20,
        "volatility_regime"
    ] = "LOW"

    df.loc[
        df["volatility_percentile"] > 80,
        "volatility_regime"
    ] = "HIGH"

    df.loc[
        df["volatility_percentile"] > 95,
        "volatility_regime"
    ] = "EXTREME"

    # =========================================================
    # VOLATILITY DIRECTION
    # =========================================================

    df["volatility_rising"] = (
        df["HistoricalVolatility20"]
        > df["HistoricalVolatility20"].shift(5)
    )

    # =========================================================
    # VOLATILITY SCORE
    # =========================================================

    score = pd.Series(
        0.0,
        index=df.index
    )

    # Rising volatility
    score += np.where(
        df["volatility_rising"],
        10,
        -10
    )

    # High volatility
    score += np.where(
        df["volatility_percentile"] > 80,
        10,
        0
    )

    # Low volatility
    score += np.where(
        df["volatility_percentile"] < 20,
        -10,
        0
    )

    # Price above middle Bollinger Band
    score += np.where(
        df["close"] > df["BB_middle"],
        10,
        -10
    )

    # Price near/above upper Bollinger Band
    score += np.where(
        df["BB_percent_b"] > 0.8,
        10,
        0
    )

    df["volatility_score"] = score.clip(
        -100,
        100
    )

    return df


def get_latest_volatility_analysis(df):
    """
    Return a clean summary of the latest volatility conditions.
    """

    latest = df.iloc[-1]

    return {

        "ATR7": latest["ATR7"],
        "ATR14": latest["ATR14"],
        "ATR21": latest["ATR21"],

        "ATR7_pct": latest["ATR7_pct"],
        "ATR14_pct": latest["ATR14_pct"],
        "ATR21_pct": latest["ATR21_pct"],

        "BB_middle": latest["BB_middle"],
        "BB_upper": latest["BB_upper"],
        "BB_lower": latest["BB_lower"],

        "BB_width": latest["BB_width"],
        "BB_percent_b": latest["BB_percent_b"],

        "HistoricalVolatility10":
            latest["HistoricalVolatility10"],

        "HistoricalVolatility20":
            latest["HistoricalVolatility20"],

        "HistoricalVolatility30":
            latest["HistoricalVolatility30"],

        "volatility_percentile":
            latest["volatility_percentile"],

        "volatility_regime":
            latest["volatility_regime"],

        "volatility_rising":
            bool(latest["volatility_rising"]),

        "volatility_score":
            latest["volatility_score"],
    }
