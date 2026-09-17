import pandas as pd


def calculate_trend_indicators(df):
    """
    Calculate comprehensive trend indicators.

    Includes:
    - EMA 9 / 20 / 50 / 100 / 200
    - SMA 20 / 50 / 100 / 200
    - EMA slopes
    - Price distance from EMA/SMA
    - Golden Cross / Death Cross
    - Trend classification
    - Trend strength
    """

    df = df.copy()

    # =========================================================
    # EMA
    # =========================================================

    ema_periods = [9, 20, 50, 100, 200]

    for period in ema_periods:
        df[f"EMA{period}"] = (
            df["close"]
            .ewm(span=period, adjust=False)
            .mean()
        )

    # =========================================================
    # SMA
    # =========================================================

    sma_periods = [20, 50, 100, 200]

    for period in sma_periods:
        df[f"SMA{period}"] = (
            df["close"]
            .rolling(window=period)
            .mean()
        )

    # =========================================================
    # EMA SLOPE
    # =========================================================

    for period in ema_periods:
        df[f"EMA{period}_slope"] = (
            df[f"EMA{period}"].pct_change() * 100
        )

    # =========================================================
    # PRICE DISTANCE FROM EMA
    # =========================================================

    for period in ema_periods:
        df[f"price_vs_EMA{period}_pct"] = (
            (df["close"] - df[f"EMA{period}"])
            / df[f"EMA{period}"]
            * 100
        )

    # =========================================================
    # PRICE DISTANCE FROM SMA
    # =========================================================

    for period in sma_periods:
        df[f"price_vs_SMA{period}_pct"] = (
            (df["close"] - df[f"SMA{period}"])
            / df[f"SMA{period}"]
            * 100
        )

    # =========================================================
    # GOLDEN CROSS / DEATH CROSS
    # =========================================================

    # EMA20 vs EMA50
    df["EMA20_above_EMA50"] = (
        df["EMA20"] > df["EMA50"]
    )

    df["EMA20_cross_EMA50"] = (
        df["EMA20_above_EMA50"]
        != df["EMA20_above_EMA50"].shift(1)
    )

    df["EMA20_GoldenCross_EMA50"] = (
        df["EMA20_cross_EMA50"]
        & df["EMA20_above_EMA50"]
    )

    df["EMA20_DeathCross_EMA50"] = (
        df["EMA20_cross_EMA50"]
        & ~df["EMA20_above_EMA50"]
    )

    # EMA50 vs EMA200
    df["EMA50_above_EMA200"] = (
        df["EMA50"] > df["EMA200"]
    )

    df["EMA50_cross_EMA200"] = (
        df["EMA50_above_EMA200"]
        != df["EMA50_above_EMA200"].shift(1)
    )

    df["GoldenCross_50_200"] = (
        df["EMA50_cross_EMA200"]
        & df["EMA50_above_EMA200"]
    )

    df["DeathCross_50_200"] = (
        df["EMA50_cross_EMA200"]
        & ~df["EMA50_above_EMA200"]
    )

    # =========================================================
    # TREND STRUCTURE
    # =========================================================

    bullish_conditions = (
        (df["close"] > df["EMA20"])
        & (df["EMA20"] > df["EMA50"])
        & (df["EMA50"] > df["EMA200"])
    )

    bearish_conditions = (
        (df["close"] < df["EMA20"])
        & (df["EMA20"] < df["EMA50"])
        & (df["EMA50"] < df["EMA200"])
    )

    df["trend"] = "NEUTRAL"

    df.loc[bullish_conditions, "trend"] = "BULLISH"
    df.loc[bearish_conditions, "trend"] = "BEARISH"

    # =========================================================
    # TREND STRENGTH
    # =========================================================

    trend_score = pd.Series(0.0, index=df.index)

    # Price above/below EMA20
    trend_score += (
        (df["close"] > df["EMA20"]).astype(int) * 20
    )

    # EMA20 vs EMA50
    trend_score += (
        (df["EMA20"] > df["EMA50"]).astype(int) * 20
    )

    # EMA50 vs EMA100
    trend_score += (
        (df["EMA50"] > df["EMA100"]).astype(int) * 20
    )

    # EMA100 vs EMA200
    trend_score += (
        (df["EMA100"] > df["EMA200"]).astype(int) * 20
    )

    # Positive EMA20 slope
    trend_score += (
        (df["EMA20_slope"] > 0).astype(int) * 10
    )

    # Positive EMA50 slope
    trend_score += (
        (df["EMA50_slope"] > 0).astype(int) * 10
    )

    df["trend_strength"] = trend_score

    return df


def get_latest_trend_analysis(df):
    """
    Return a clean summary of the latest trend conditions.
    """

    latest = df.iloc[-1]

    return {
        "trend": latest["trend"],
        "trend_strength": latest["trend_strength"],

        "close": latest["close"],

        "EMA9": latest["EMA9"],
        "EMA20": latest["EMA20"],
        "EMA50": latest["EMA50"],
        "EMA100": latest["EMA100"],
        "EMA200": latest["EMA200"],

        "SMA20": latest["SMA20"],
        "SMA50": latest["SMA50"],
        "SMA100": latest["SMA100"],
        "SMA200": latest["SMA200"],

        "EMA20_slope": latest["EMA20_slope"],
        "EMA50_slope": latest["EMA50_slope"],
        "EMA100_slope": latest["EMA100_slope"],
        "EMA200_slope": latest["EMA200_slope"],

        "price_vs_EMA20_pct": latest["price_vs_EMA20_pct"],
        "price_vs_EMA50_pct": latest["price_vs_EMA50_pct"],
        "price_vs_EMA200_pct": latest["price_vs_EMA200_pct"],

        "GoldenCross_50_200": bool(
            latest["GoldenCross_50_200"]
        ),

        "DeathCross_50_200": bool(
            latest["DeathCross_50_200"]
        ),
    }
