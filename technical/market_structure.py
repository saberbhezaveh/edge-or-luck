import pandas as pd
import numpy as np


def calculate_market_structure(df, swing_window=2):
    """
    Professional Market Structure Engine.

    Includes:
    - Swing High / Swing Low
    - Higher High (HH)
    - Higher Low (HL)
    - Lower High (LH)
    - Lower Low (LL)
    - Break of Structure (BOS)
    - Change of Character (CHoCH)
    - Structure Trend
    - Structure Strength
    - Distance to swing levels
    - Market Structure Score
    """

    df = df.copy()

    # =========================================================
    # SWING HIGH / LOW
    # =========================================================

    window = swing_window * 2 + 1

    rolling_high = (
        df["high"]
        .rolling(window=window, center=True)
        .max()
    )

    rolling_low = (
        df["low"]
        .rolling(window=window, center=True)
        .min()
    )

    df["Swing_High"] = (
        df["high"] == rolling_high
    )

    df["Swing_Low"] = (
        df["low"] == rolling_low
    )

    # =========================================================
    # SWING PRICES
    # =========================================================

    df["Swing_High_Price"] = np.where(
        df["Swing_High"],
        df["high"],
        np.nan
    )

    df["Swing_Low_Price"] = np.where(
        df["Swing_Low"],
        df["low"],
        np.nan
    )

    # =========================================================
    # LAST CONFIRMED SWING LEVELS
    # =========================================================

    df["Last_Swing_High"] = (
        df["Swing_High_Price"]
        .ffill()
    )

    df["Last_Swing_Low"] = (
        df["Swing_Low_Price"]
        .ffill()
    )

    # =========================================================
    # PREVIOUS SWING HIGH / LOW
    # =========================================================

    swing_high_values = (
        df.loc[df["Swing_High"], "high"]
    )

    swing_low_values = (
        df.loc[df["Swing_Low"], "low"]
    )

    previous_high = swing_high_values.shift(1)
    previous_low = swing_low_values.shift(1)

    df["Previous_Swing_High"] = np.nan
    df["Previous_Swing_Low"] = np.nan

    df.loc[
        df["Swing_High"],
        "Previous_Swing_High"
    ] = previous_high

    df.loc[
        df["Swing_Low"],
        "Previous_Swing_Low"
    ] = previous_low

    df["Previous_Swing_High"] = (
        df["Previous_Swing_High"]
        .ffill()
    )

    df["Previous_Swing_Low"] = (
        df["Previous_Swing_Low"]
        .ffill()
    )

    # =========================================================
    # HH / LH
    # =========================================================

    df["Higher_High"] = (
        df["Swing_High"]
        & (
            df["high"]
            > df["Previous_Swing_High"]
        )
    )

    df["Lower_High"] = (
        df["Swing_High"]
        & (
            df["high"]
            < df["Previous_Swing_High"]
        )
    )

    # =========================================================
    # HL / LL
    # =========================================================

    df["Higher_Low"] = (
        df["Swing_Low"]
        & (
            df["low"]
            > df["Previous_Swing_Low"]
        )
    )

    df["Lower_Low"] = (
        df["Swing_Low"]
        & (
            df["low"]
            < df["Previous_Swing_Low"]
        )
    )

    # =========================================================
    # LAST HH / HL / LH / LL
    # =========================================================

    df["HH_Event"] = df["Higher_High"]
    df["HL_Event"] = df["Higher_Low"]
    df["LH_Event"] = df["Lower_High"]
    df["LL_Event"] = df["Lower_Low"]

    # =========================================================
    # STRUCTURE STATE
    # =========================================================

    structure_state = []

    current_structure = "NEUTRAL"

    for i in range(len(df)):

        if df["Higher_High"].iloc[i]:
            current_structure = "BULLISH"

        elif df["Higher_Low"].iloc[i]:
            current_structure = "BULLISH"

        elif df["Lower_Low"].iloc[i]:
            current_structure = "BEARISH"

        elif df["Lower_High"].iloc[i]:
            current_structure = "BEARISH"

        structure_state.append(current_structure)

    df["Structure_Trend"] = structure_state

    # =========================================================
    # BOS
    # =========================================================

    previous_high_level = (
        df["Last_Swing_High"].shift(1)
    )

    previous_low_level = (
        df["Last_Swing_Low"].shift(1)
    )

    df["Bullish_BOS"] = (
        (df["close"] > previous_high_level)
        & (df["close"].shift(1) <= previous_high_level)
    )

    df["Bearish_BOS"] = (
        (df["close"] < previous_low_level)
        & (df["close"].shift(1) >= previous_low_level)
    )

    df["BOS"] = (
        df["Bullish_BOS"]
        | df["Bearish_BOS"]
    )

    # =========================================================
    # CHoCH
    # =========================================================

    previous_structure = (
        df["Structure_Trend"].shift(1)
    )

    df["Bullish_CHoCH"] = (
        (previous_structure == "BEARISH")
        & df["Bullish_BOS"]
    )

    df["Bearish_CHoCH"] = (
        (previous_structure == "BULLISH")
        & df["Bearish_BOS"]
    )

    df["CHoCH"] = (
        df["Bullish_CHoCH"]
        | df["Bearish_CHoCH"]
    )

    # =========================================================
    # DISTANCE TO SWING LEVELS
    # =========================================================

    df["Distance_to_Swing_High_pct"] = (
        (
            df["close"]
            - df["Last_Swing_High"]
        )
        / df["Last_Swing_High"]
        * 100
    )

    df["Distance_to_Swing_Low_pct"] = (
        (
            df["close"]
            - df["Last_Swing_Low"]
        )
        / df["Last_Swing_Low"]
        * 100
    )

    # =========================================================
    # STRUCTURE STRENGTH
    # =========================================================

    structure_score = pd.Series(
        0.0,
        index=df.index
    )

    structure_score += np.where(
        df["Higher_High"],
        30,
        0
    )

    structure_score += np.where(
        df["Higher_Low"],
        25,
        0
    )

    structure_score += np.where(
        df["Lower_High"],
        -25,
        0
    )

    structure_score += np.where(
        df["Lower_Low"],
        -30,
        0
    )

    structure_score += np.where(
        df["Bullish_BOS"],
        30,
        0
    )

    structure_score += np.where(
        df["Bearish_BOS"],
        -30,
        0
    )

    structure_score += np.where(
        df["Bullish_CHoCH"],
        25,
        0
    )

    structure_score += np.where(
        df["Bearish_CHoCH"],
        -25,
        0
    )

    df["Structure_Score"] = (
        structure_score
        .clip(-100, 100)
    )

    # =========================================================
    # STRUCTURE SIGNAL
    # =========================================================

    df["Structure_Signal"] = "NEUTRAL"

    df.loc[
        df["Structure_Score"] >= 40,
        "Structure_Signal"
    ] = "BULLISH"

    df.loc[
        df["Structure_Score"] <= -40,
        "Structure_Signal"
    ] = "BEARISH"

    # =========================================================
    # STRUCTURE STRENGTH
    # =========================================================

    df["Structure_Strength"] = (
        df["Structure_Score"].abs()
    )

    return df


def get_latest_market_structure_analysis(df):

    latest = df.iloc[-1]

    return {
        "Swing_High": bool(
            latest["Swing_High"]
        ),

        "Swing_Low": bool(
            latest["Swing_Low"]
        ),

        "Higher_High": bool(
            latest["Higher_High"]
        ),

        "Higher_Low": bool(
            latest["Higher_Low"]
        ),

        "Lower_High": bool(
            latest["Lower_High"]
        ),

        "Lower_Low": bool(
            latest["Lower_Low"]
        ),

        "Last_Swing_High": latest[
            "Last_Swing_High"
        ],

        "Last_Swing_Low": latest[
            "Last_Swing_Low"
        ],

        "Previous_Swing_High": latest[
            "Previous_Swing_High"
        ],

        "Previous_Swing_Low": latest[
            "Previous_Swing_Low"
        ],

        "Bullish_BOS": bool(
            latest["Bullish_BOS"]
        ),

        "Bearish_BOS": bool(
            latest["Bearish_BOS"]
        ),

        "BOS": bool(
            latest["BOS"]
        ),

        "Bullish_CHoCH": bool(
            latest["Bullish_CHoCH"]
        ),

        "Bearish_CHoCH": bool(
            latest["Bearish_CHoCH"]
        ),

        "CHoCH": bool(
            latest["CHoCH"]
        ),

        "Structure_Trend": latest[
            "Structure_Trend"
        ],

        "Distance_to_Swing_High_pct": latest[
            "Distance_to_Swing_High_pct"
        ],

        "Distance_to_Swing_Low_pct": latest[
            "Distance_to_Swing_Low_pct"
        ],

        "Structure_Score": latest[
            "Structure_Score"
        ],

        "Structure_Strength": latest[
            "Structure_Strength"
        ],

        "Structure_Signal": latest[
            "Structure_Signal"
        ],
    }
