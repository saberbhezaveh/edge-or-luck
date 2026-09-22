import pandas as pd
import numpy as np

from technical.market_structure import _confirmed_swings
from technical.sessions import session_gap_pct

PA_SWING_WINDOW = 1


def calculate_price_action_indicators(df):
    """
    Calculate comprehensive price action indicators.

    Includes:
    - Candle body / range
    - Upper / lower wick
    - Candle direction
    - Gap Up / Gap Down
    - Higher High / Higher Low
    - Lower High / Lower Low
    - Swing High / Swing Low
    - Breakout / Breakdown
    - Inside Bar / Outside Bar
    - Doji
    - Hammer
    - Shooting Star
    - Bullish / Bearish Engulfing
    - Marubozu
    - Price action score
    """

    df = df.copy()

    # =========================================================
    # BASIC CANDLE STRUCTURE
    # =========================================================

    df["candle_range"] = (
        df["high"] - df["low"]
    )

    df["candle_body"] = (
        df["close"] - df["open"]
    )

    df["candle_body_abs"] = (
        df["candle_body"].abs()
    )

    df["upper_wick"] = (
        df["high"]
        - df[["open", "close"]].max(axis=1)
    )

    df["lower_wick"] = (
        df[["open", "close"]].min(axis=1)
        - df["low"]
    )

    # =========================================================
    # CANDLE DIRECTION
    # =========================================================

    df["bullish_candle"] = (
        df["close"] > df["open"]
    )

    df["bearish_candle"] = (
        df["close"] < df["open"]
    )

    df["neutral_candle"] = (
        df["close"] == df["open"]
    )

    # =========================================================
    # BODY / RANGE RATIO
    # =========================================================

    safe_range = (
        df["candle_range"]
        .replace(0, np.nan)
    )

    df["body_to_range"] = (
        df["candle_body_abs"]
        / safe_range
    )

    # =========================================================
    # GAP UP / GAP DOWN
    # =========================================================

    previous_close = (
        df["close"].shift(1)
    )

    # A gap is the session's open against the previous session's close. It
    # used to be measured bar to bar, which on intraday bars is just the next
    # print -- and a later engine then overwrote gap_pct with the real session
    # gap, leaving the flags below derived from a different number.
    df["gap_pct"] = session_gap_pct(df)

    df["gap_up"] = df["gap_pct"] > 0

    df["gap_down"] = df["gap_pct"] < 0

    df["large_gap_up"] = (
        df["gap_pct"] >= 1.0
    )

    df["large_gap_down"] = (
        df["gap_pct"] <= -1.0
    )

    # =========================================================
    # HIGHER HIGH / LOWER HIGH
    # =========================================================

    previous_high = (
        df["high"].shift(1)
    )

    previous_low = (
        df["low"].shift(1)
    )

    df["Bar_Higher_High"] = (
        df["high"] > previous_high
    )

    df["Bar_Lower_High"] = (
        df["high"] < previous_high
    )

    df["Bar_Higher_Low"] = (
        df["low"] > previous_low
    )

    df["Bar_Lower_Low"] = (
        df["low"] < previous_low
    )

    # =========================================================
    # CONFIRMED SWING HIGH / SWING LOW (no look-ahead)
    # A 1-bar swing at bar i needs bar i+1, so it is recorded
    # on bar i+1, with the swing bar's price as its level.
    # =========================================================

    df["PA_Swing_High"], swing_high_price = _confirmed_swings(df["high"], PA_SWING_WINDOW, find_high=True)
    df["PA_Swing_Low"], swing_low_price = _confirmed_swings(df["low"], PA_SWING_WINDOW, find_high=False)

    # =========================================================
    # RECENT SWING LEVELS
    # =========================================================

    df["Recent_Swing_High"] = swing_high_price.ffill()
    df["Recent_Swing_Low"] = swing_low_price.ffill()

    # =========================================================
    # BREAKOUT / BREAKDOWN
    # =========================================================

    previous_swing_high = (
        df["Recent_Swing_High"].shift(1)
    )

    previous_swing_low = (
        df["Recent_Swing_Low"].shift(1)
    )

    df["Breakout"] = (
        df["close"]
        > previous_swing_high
    )

    df["Breakdown"] = (
        df["close"]
        < previous_swing_low
    )

    # =========================================================
    # BREAKOUT / BREAKDOWN STRENGTH
    # =========================================================

    df["Breakout_strength"] = 0.0

    breakout_distance = (
        df["close"]
        - previous_swing_high
    )

    df.loc[
        df["Breakout"],
        "Breakout_strength"
    ] = (
        breakout_distance
        / previous_swing_high
        * 100
    )

    df["Breakdown_strength"] = 0.0

    breakdown_distance = (
        previous_swing_low
        - df["close"]
    )

    df.loc[
        df["Breakdown"],
        "Breakdown_strength"
    ] = (
        breakdown_distance
        / previous_swing_low
        * 100
    )

    # =========================================================
    # INSIDE BAR
    # =========================================================

    df["Inside_Bar"] = (
        (df["high"] < previous_high)
        &
        (df["low"] > previous_low)
    )

    # =========================================================
    # OUTSIDE BAR
    # =========================================================

    df["Outside_Bar"] = (
        (df["high"] > previous_high)
        &
        (df["low"] < previous_low)
    )

    # =========================================================
    # DOJI
    # =========================================================

    df["Doji"] = (
        df["body_to_range"] <= 0.10
    )

    # =========================================================
    # HAMMER
    # =========================================================

    df["Hammer"] = (
        (df["lower_wick"] >=
         df["candle_body_abs"] * 2)
        &
        (df["upper_wick"] <=
         df["candle_body_abs"])
        &
        (df["body_to_range"] <= 0.50)
    )

    # =========================================================
    # SHOOTING STAR
    # =========================================================

    df["Shooting_Star"] = (
        (df["upper_wick"] >=
         df["candle_body_abs"] * 2)
        &
        (df["lower_wick"] <=
         df["candle_body_abs"])
        &
        (df["body_to_range"] <= 0.50)
    )

    # =========================================================
    # BULLISH ENGULFING
    # =========================================================

    previous_open = (
        df["open"].shift(1)
    )

    previous_close = (
        df["close"].shift(1)
    )

    previous_bearish = (
        previous_close < previous_open
    )

    current_bullish = (
        df["close"] > df["open"]
    )

    df["Bullish_Engulfing"] = (
        previous_bearish
        &
        current_bullish
        &
        (df["open"] <= previous_close)
        &
        (df["close"] >= previous_open)
    )

    # =========================================================
    # BEARISH ENGULFING
    # =========================================================

    previous_bullish = (
        previous_close > previous_open
    )

    current_bearish = (
        df["close"] < df["open"]
    )

    df["Bearish_Engulfing"] = (
        previous_bullish
        &
        current_bearish
        &
        (df["open"] >= previous_close)
        &
        (df["close"] <= previous_open)
    )

    # =========================================================
    # MARUBOZU
    # =========================================================

    small_wick = (
        df["candle_range"] * 0.05
    )

    df["Bullish_Marubozu"] = (
        current_bullish
        &
        (df["upper_wick"] <= small_wick)
        &
        (df["lower_wick"] <= small_wick)
    )

    df["Bearish_Marubozu"] = (
        current_bearish
        &
        (df["upper_wick"] <= small_wick)
        &
        (df["lower_wick"] <= small_wick)
    )

    # =========================================================
    # PRICE ACTION SCORE
    # =========================================================

    score = pd.Series(
        0.0,
        index=df.index
    )

    # Bullish candle
    score += np.where(
        df["bullish_candle"],
        10,
        np.where(
            df["bearish_candle"],
            -10,
            0
        )
    )

    # Higher High
    score += np.where(
        df["Bar_Higher_High"],
        10,
        0
    )

    # Higher Low
    score += np.where(
        df["Bar_Higher_Low"],
        10,
        0
    )

    # Lower High
    score += np.where(
        df["Bar_Lower_High"],
        -10,
        0
    )

    # Lower Low
    score += np.where(
        df["Bar_Lower_Low"],
        -10,
        0
    )

    # Breakout
    score += np.where(
        df["Breakout"],
        25,
        0
    )

    # Breakdown
    score += np.where(
        df["Breakdown"],
        -25,
        0
    )

    # Bullish patterns
    score += np.where(
        df["Hammer"],
        10,
        0
    )

    score += np.where(
        df["Bullish_Engulfing"],
        15,
        0
    )

    score += np.where(
        df["Bullish_Marubozu"],
        10,
        0
    )

    # Bearish patterns
    score += np.where(
        df["Shooting_Star"],
        -10,
        0
    )

    score += np.where(
        df["Bearish_Engulfing"],
        -15,
        0
    )

    score += np.where(
        df["Bearish_Marubozu"],
        -10,
        0
    )

    df["price_action_score"] = score.clip(
        -100,
        100
    )

    # =========================================================
    # PRICE ACTION CLASSIFICATION
    # =========================================================

    df["price_action_signal"] = "NEUTRAL"

    df.loc[
        df["price_action_score"] >= 30,
        "price_action_signal"
    ] = "BULLISH"

    df.loc[
        df["price_action_score"] <= -30,
        "price_action_signal"
    ] = "BEARISH"

    return df


def get_latest_price_action_analysis(df):
    """
    Return a clean summary of the latest price action.
    """

    latest = df.iloc[-1]

    return {

        "candle_range":
            latest["candle_range"],

        "candle_body":
            latest["candle_body"],

        "upper_wick":
            latest["upper_wick"],

        "lower_wick":
            latest["lower_wick"],

        "bullish_candle":
            bool(latest["bullish_candle"]),

        "bearish_candle":
            bool(latest["bearish_candle"]),

        "body_to_range":
            latest["body_to_range"],

        "gap_pct":
            latest["gap_pct"],

        "gap_up":
            bool(latest["gap_up"]),

        "gap_down":
            bool(latest["gap_down"]),

        "large_gap_up":
            bool(latest["large_gap_up"]),

        "large_gap_down":
            bool(latest["large_gap_down"]),

        "Bar_Higher_High":
            bool(latest["Bar_Higher_High"]),

        "Bar_Higher_Low":
            bool(latest["Bar_Higher_Low"]),

        "Bar_Lower_High":
            bool(latest["Bar_Lower_High"]),

        "Bar_Lower_Low":
            bool(latest["Bar_Lower_Low"]),

        "PA_Swing_High":
            bool(latest["PA_Swing_High"]),

        "PA_Swing_Low":
            bool(latest["PA_Swing_Low"]),

        "Recent_Swing_High":
            latest["Recent_Swing_High"],

        "Recent_Swing_Low":
            latest["Recent_Swing_Low"],

        "Breakout":
            bool(latest["Breakout"]),

        "Breakdown":
            bool(latest["Breakdown"]),

        "Breakout_strength":
            latest["Breakout_strength"],

        "Breakdown_strength":
            latest["Breakdown_strength"],

        "Inside_Bar":
            bool(latest["Inside_Bar"]),

        "Outside_Bar":
            bool(latest["Outside_Bar"]),

        "Doji":
            bool(latest["Doji"]),

        "Hammer":
            bool(latest["Hammer"]),

        "Shooting_Star":
            bool(latest["Shooting_Star"]),

        "Bullish_Engulfing":
            bool(latest["Bullish_Engulfing"]),

        "Bearish_Engulfing":
            bool(latest["Bearish_Engulfing"]),

        "Bullish_Marubozu":
            bool(latest["Bullish_Marubozu"]),

        "Bearish_Marubozu":
            bool(latest["Bearish_Marubozu"]),

        "price_action_score":
            latest["price_action_score"],

        "price_action_signal":
            latest["price_action_signal"],
    }
