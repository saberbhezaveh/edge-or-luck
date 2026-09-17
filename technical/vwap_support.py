import pandas as pd
import numpy as np

SESSION_TIMEZONE = "America/New_York"


def _session_keys(index):
    """Trading date of each bar in New York time (the session it belongs to)."""
    if index.tz is None:
        index = index.tz_localize("UTC")
    return pd.Index(index.tz_convert(SESSION_TIMEZONE).date, name="session")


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


def calculate_vwap_support_indicators(df):
    """
    Calculate VWAP and support/resistance indicators.

    Includes:
    - Session VWAP
    - Price vs VWAP
    - VWAP distance %
    - VWAP trend
    - Rolling VWAP
    - Previous Day High / Low
    - Previous Week High / Low
    - Rolling support / resistance
    - 20 / 50 period highs and lows
    - 52-week high / low
    - Distance to support / resistance
    - Support / resistance proximity
    - VWAP / level score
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
    previous_vwap = df["VWAP"].groupby(session).shift(5)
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

    for period in [20, 50]:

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
    # PREVIOUS DAY HIGH / LOW
    # =========================================================

    df["Previous_Day_High"] = (
        df["high"].shift(1)
    )

    df["Previous_Day_Low"] = (
        df["low"].shift(1)
    )

    # =========================================================
    # PREVIOUS WEEK HIGH / LOW
    # =========================================================

    # For daily data, calculate the previous
    # 5 trading-day high / low.

    df["Previous_Week_High"] = (
        df["high"]
        .rolling(5)
        .max()
        .shift(1)
    )

    df["Previous_Week_Low"] = (
        df["low"]
        .rolling(5)
        .min()
        .shift(1)
    )

    # =========================================================
    # ROLLING SUPPORT / RESISTANCE
    # =========================================================

    df["Resistance_20"] = (
        df["high"]
        .rolling(20)
        .max()
        .shift(1)
    )

    df["Support_20"] = (
        df["low"]
        .rolling(20)
        .min()
        .shift(1)
    )

    df["Resistance_50"] = (
        df["high"]
        .rolling(50)
        .max()
        .shift(1)
    )

    df["Support_50"] = (
        df["low"]
        .rolling(50)
        .min()
        .shift(1)
    )

    # =========================================================
    # 52-WEEK HIGH / LOW
    # =========================================================

    # Approximately 252 trading days.

    df["52W_High"] = (
        df["high"]
        .rolling(252)
        .max()
    )

    df["52W_Low"] = (
        df["low"]
        .rolling(252)
        .min()
    )

    # =========================================================
    # DISTANCE TO LEVELS
    # =========================================================

    def distance_pct(level):
        return (
            (df["close"] - level)
            / level
            * 100
        )

    df["distance_to_previous_day_high_pct"] = (
        distance_pct(df["Previous_Day_High"])
    )

    df["distance_to_previous_day_low_pct"] = (
        distance_pct(df["Previous_Day_Low"])
    )

    df["distance_to_resistance20_pct"] = (
        distance_pct(df["Resistance_20"])
    )

    df["distance_to_support20_pct"] = (
        distance_pct(df["Support_20"])
    )

    df["distance_to_resistance50_pct"] = (
        distance_pct(df["Resistance_50"])
    )

    df["distance_to_support50_pct"] = (
        distance_pct(df["Support_50"])
    )

    df["distance_to_52W_high_pct"] = (
        distance_pct(df["52W_High"])
    )

    df["distance_to_52W_low_pct"] = (
        distance_pct(df["52W_Low"])
    )

    # =========================================================
    # NEAR SUPPORT / RESISTANCE
    # =========================================================

    # Within 1% of a level.

    df["near_resistance20"] = (
        df["distance_to_resistance20_pct"]
        >= -1.0
    ) & (
        df["distance_to_resistance20_pct"]
        <= 1.0
    )

    df["near_support20"] = (
        df["distance_to_support20_pct"]
        >= -1.0
    ) & (
        df["distance_to_support20_pct"]
        <= 1.0
    )

    df["near_resistance50"] = (
        df["distance_to_resistance50_pct"]
        >= -1.0
    ) & (
        df["distance_to_resistance50_pct"]
        <= 1.0
    )

    df["near_support50"] = (
        df["distance_to_support50_pct"]
        >= -1.0
    ) & (
        df["distance_to_support50_pct"]
        <= 1.0
    )

    # =========================================================
    # BREAK ABOVE / BELOW LEVELS
    # =========================================================

    df["break_above_resistance20"] = (
        df["close"]
        > df["Resistance_20"]
    )

    df["break_below_support20"] = (
        df["close"]
        < df["Support_20"]
    )

    df["break_above_resistance50"] = (
        df["close"]
        > df["Resistance_50"]
    )

    df["break_below_support50"] = (
        df["close"]
        < df["Support_50"]
    )

    # =========================================================
    # VWAP SCORE
    # =========================================================

    score = pd.Series(
        0.0,
        index=df.index
    )

    # Price above VWAP
    score += np.where(
        df["above_VWAP"],
        25,
        -25
    )

    # VWAP trend
    score += np.where(
        df["VWAP_trend"] == "UP",
        20,
        np.where(
            df["VWAP_trend"] == "DOWN",
            -20,
            0
        )
    )

    # Price above previous day high
    score += np.where(
        df["close"] > df["Previous_Day_High"],
        15,
        0
    )

    # Price above 20-period resistance
    score += np.where(
        df["break_above_resistance20"],
        20,
        0
    )

    # Price below 20-period support
    score += np.where(
        df["break_below_support20"],
        -20,
        0
    )

    # Price near resistance
    score += np.where(
        df["near_resistance20"],
        -10,
        0
    )

    # Price near support
    score += np.where(
        df["near_support20"],
        10,
        0
    )

    df["vwap_level_score"] = score.clip(
        -100,
        100
    )

    # =========================================================
    # SIGNAL
    # =========================================================

    df["vwap_level_signal"] = "NEUTRAL"

    df.loc[
        df["vwap_level_score"] >= 40,
        "vwap_level_signal"
    ] = "BULLISH"

    df.loc[
        df["vwap_level_score"] <= -40,
        "vwap_level_signal"
    ] = "BEARISH"

    return df


def get_latest_vwap_support_analysis(df):
    """
    Return latest VWAP and support/resistance analysis.
    """

    latest = df.iloc[-1]

    return {

        "VWAP":
            latest["VWAP"],

        "price_vs_VWAP_pct":
            latest["price_vs_VWAP_pct"],

        "above_VWAP":
            bool(latest["above_VWAP"]),

        "below_VWAP":
            bool(latest["below_VWAP"]),

        "VWAP_slope":
            latest["VWAP_slope"],

        "VWAP_trend":
            latest["VWAP_trend"],

        "VWAP20":
            latest["VWAP20"],

        "VWAP50":
            latest["VWAP50"],

        "Previous_Day_High":
            latest["Previous_Day_High"],

        "Previous_Day_Low":
            latest["Previous_Day_Low"],

        "Previous_Week_High":
            latest["Previous_Week_High"],

        "Previous_Week_Low":
            latest["Previous_Week_Low"],

        "Resistance_20":
            latest["Resistance_20"],

        "Support_20":
            latest["Support_20"],

        "Resistance_50":
            latest["Resistance_50"],

        "Support_50":
            latest["Support_50"],

        "52W_High":
            latest["52W_High"],

        "52W_Low":
            latest["52W_Low"],

        "distance_to_previous_day_high_pct":
            latest[
                "distance_to_previous_day_high_pct"
            ],

        "distance_to_previous_day_low_pct":
            latest[
                "distance_to_previous_day_low_pct"
            ],

        "distance_to_resistance20_pct":
            latest[
                "distance_to_resistance20_pct"
            ],

        "distance_to_support20_pct":
            latest[
                "distance_to_support20_pct"
            ],

        "distance_to_resistance50_pct":
            latest[
                "distance_to_resistance50_pct"
            ],

        "distance_to_support50_pct":
            latest[
                "distance_to_support50_pct"
            ],

        "distance_to_52W_high_pct":
            latest[
                "distance_to_52W_high_pct"
            ],

        "distance_to_52W_low_pct":
            latest[
                "distance_to_52W_low_pct"
            ],

        "near_resistance20":
            bool(latest["near_resistance20"]),

        "near_support20":
            bool(latest["near_support20"]),

        "near_resistance50":
            bool(latest["near_resistance50"]),

        "near_support50":
            bool(latest["near_support50"]),

        "break_above_resistance20":
            bool(
                latest[
                    "break_above_resistance20"
                ]
            ),

        "break_below_support20":
            bool(
                latest[
                    "break_below_support20"
                ]
            ),

        "break_above_resistance50":
            bool(
                latest[
                    "break_above_resistance50"
                ]
            ),

        "break_below_support50":
            bool(
                latest[
                    "break_below_support50"
                ]
            ),

        "vwap_level_score":
            latest["vwap_level_score"],

        "vwap_level_signal":
            latest["vwap_level_signal"],
    }
