import pandas as pd
import numpy as np


def calculate_volume_indicators(df):
    """
    Calculate comprehensive volume indicators.

    Includes:
    - Volume SMA 10 / 20 / 50
    - Relative Volume (RVOL)
    - Volume spike detection
    - OBV
    - Money Flow Index (MFI)
    - Accumulation/Distribution
    - Volume trend
    - Volume score
    """

    df = df.copy()

    # =========================================================
    # VOLUME SMA
    # =========================================================

    for period in [10, 20, 50]:
        df[f"Volume_SMA{period}"] = (
            df["volume"]
            .rolling(period)
            .mean()
        )

    # =========================================================
    # RELATIVE VOLUME (RVOL)
    # =========================================================

    df["RVOL"] = (
        df["volume"]
        / df["Volume_SMA20"]
    )

    # =========================================================
    # VOLUME SPIKE
    # =========================================================

    df["Volume_Spike"] = (
        df["RVOL"] >= 2.0
    )

    df["Volume_High"] = (
        df["RVOL"] >= 1.5
    )

    df["Volume_Low"] = (
        df["RVOL"] <= 0.5
    )

    # =========================================================
    # OBV
    # =========================================================

    price_change = df["close"].diff()

    direction = np.where(
        price_change > 0,
        1,
        np.where(
            price_change < 0,
            -1,
            0
        )
    )

    df["OBV"] = (
        pd.Series(
            direction,
            index=df.index
        )
        * df["volume"]
    ).cumsum()

    # OBV moving average

    df["OBV_SMA20"] = (
        df["OBV"]
        .rolling(20)
        .mean()
    )

    df["OBV_bullish"] = (
        df["OBV"] > df["OBV_SMA20"]
    )

    # OBV slope

    df["OBV_slope"] = (
        df["OBV"]
        .pct_change(5)
        * 100
    )

    # =========================================================
    # MONEY FLOW INDEX (MFI)
    # =========================================================

    typical_price = (
        df["high"]
        + df["low"]
        + df["close"]
    ) / 3

    raw_money_flow = (
        typical_price
        * df["volume"]
    )

    typical_price_change = (
        typical_price.diff()
    )

    positive_money_flow = pd.Series(
        np.where(
            typical_price_change > 0,
            raw_money_flow,
            0
        ),
        index=df.index
    )

    negative_money_flow = pd.Series(
        np.where(
            typical_price_change < 0,
            raw_money_flow,
            0
        ),
        index=df.index
    )

    positive_flow_sum = (
        positive_money_flow
        .rolling(14)
        .sum()
    )

    negative_flow_sum = (
        negative_money_flow
        .rolling(14)
        .sum()
    )

    money_ratio = (
        positive_flow_sum
        /
        negative_flow_sum.replace(0, np.nan)
    )

    df["MFI14"] = (
        100
        - (
            100
            / (1 + money_ratio)
        )
    )

    df["MFI_overbought"] = (
        df["MFI14"] > 80
    )

    df["MFI_oversold"] = (
        df["MFI14"] < 20
    )

    # =========================================================
    # ACCUMULATION / DISTRIBUTION
    # =========================================================

    high_low_range = (
        df["high"] - df["low"]
    ).replace(0, np.nan)

    money_flow_multiplier = (
        (
            (df["close"] - df["low"])
            - (df["high"] - df["close"])
        )
        / high_low_range
    )

    money_flow_volume = (
        money_flow_multiplier
        * df["volume"]
    )

    df["AD_Line"] = (
        money_flow_volume
        .cumsum()
    )

    df["AD_SMA20"] = (
        df["AD_Line"]
        .rolling(20)
        .mean()
    )

    df["AD_bullish"] = (
        df["AD_Line"] > df["AD_SMA20"]
    )

    df["AD_slope"] = (
        df["AD_Line"]
        .diff(5)
    )

    # =========================================================
    # VOLUME TREND
    # =========================================================

    df["Volume_trend"] = "NEUTRAL"

    df.loc[
        df["Volume_SMA20"]
        > df["Volume_SMA50"],
        "Volume_trend"
    ] = "INCREASING"

    df.loc[
        df["Volume_SMA20"]
        < df["Volume_SMA50"],
        "Volume_trend"
    ] = "DECREASING"

    # =========================================================
    # VOLUME SCORE
    # =========================================================

    score = pd.Series(
        0.0,
        index=df.index
    )

    # RVOL
    score += np.where(
        df["RVOL"] > 1.5,
        20,
        np.where(
            df["RVOL"] < 0.75,
            -10,
            0
        )
    )

    # OBV
    score += np.where(
        df["OBV_bullish"],
        20,
        -20
    )

    # MFI
    score += np.where(
        df["MFI14"] > 50,
        20,
        -20
    )

    # Accumulation / Distribution
    score += np.where(
        df["AD_bullish"],
        20,
        -20
    )

    # Volume trend
    score += np.where(
        df["Volume_trend"] == "INCREASING",
        20,
        np.where(
            df["Volume_trend"] == "DECREASING",
            -10,
            0
        )
    )

    df["volume_score"] = score.clip(
        -100,
        100
    )

    # =========================================================
    # VOLUME CLASSIFICATION
    # =========================================================

    df["volume_signal"] = "NEUTRAL"

    df.loc[
        df["volume_score"] >= 50,
        "volume_signal"
    ] = "BULLISH"

    df.loc[
        df["volume_score"] <= -50,
        "volume_signal"
    ] = "BEARISH"

    return df


def get_latest_volume_analysis(df):
    """
    Return a clean summary of the latest volume conditions.
    """

    latest = df.iloc[-1]

    return {

        "volume": latest["volume"],

        "Volume_SMA10":
            latest["Volume_SMA10"],

        "Volume_SMA20":
            latest["Volume_SMA20"],

        "Volume_SMA50":
            latest["Volume_SMA50"],

        "RVOL":
            latest["RVOL"],

        "Volume_Spike":
            bool(latest["Volume_Spike"]),

        "Volume_High":
            bool(latest["Volume_High"]),

        "Volume_Low":
            bool(latest["Volume_Low"]),

        "OBV":
            latest["OBV"],

        "OBV_SMA20":
            latest["OBV_SMA20"],

        "OBV_bullish":
            bool(latest["OBV_bullish"]),

        "OBV_slope":
            latest["OBV_slope"],

        "MFI14":
            latest["MFI14"],

        "MFI_overbought":
            bool(latest["MFI_overbought"]),

        "MFI_oversold":
            bool(latest["MFI_oversold"]),

        "AD_Line":
            latest["AD_Line"],

        "AD_bullish":
            bool(latest["AD_bullish"]),

        "AD_slope":
            latest["AD_slope"],

        "Volume_trend":
            latest["Volume_trend"],

        "volume_score":
            latest["volume_score"],

        "volume_signal":
            latest["volume_signal"],
    }
