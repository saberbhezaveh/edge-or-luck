import sys
from pathlib import Path


# =========================================================
# PROJECT PATH
# =========================================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


# =========================================================
# IMPORTS
# =========================================================

from core.config import CONFIG
from data.multi_timeframe import MultiTimeframeDataEngine

from technical.trend import (
    calculate_trend_indicators,
    get_latest_trend_analysis
)

from technical.momentum import (
    calculate_momentum_indicators,
    get_latest_momentum_analysis
)

from technical.volatility import (
    calculate_volatility_indicators,
    get_latest_volatility_analysis
)

from technical.volume import (
    calculate_volume_indicators,
    get_latest_volume_analysis
)

from technical.price_action import (
    calculate_price_action_indicators,
    get_latest_price_action_analysis
)

from technical.vwap_support import (
    calculate_vwap_support_indicators,
    get_latest_vwap_support_analysis
)

from technical.market_structure import (
    calculate_market_structure,
    get_latest_market_structure_analysis
)


# =========================================================
# CONFIGURATION
# =========================================================

SYMBOL = CONFIG["general"]["default_symbol"]

TIMEFRAMES = list(CONFIG["data"]["timeframes"])


# =========================================================
# SAFE VALUE HELPERS
# =========================================================

def safe_float(value, default=0.0):
    """
    Safely convert numeric values to float.

    Handles:
    - numpy numeric types
    - pandas NA / NaN
    - None
    """

    try:
        if value is None:
            return default

        if hasattr(value, "item"):
            value = value.item()

        if value != value:
            return default

        return float(value)

    except (TypeError, ValueError):
        return default


# =========================================================
# GET LAST COMPLETE BAR
# =========================================================

def get_last_complete_bar(df):

    if df.empty:
        return df

    if "is_complete" not in df.columns:
        return df.iloc[-1:]

    complete = df[df["is_complete"]]

    if complete.empty:
        return df.iloc[0:0]

    return complete.iloc[-1:]


# =========================================================
# TECHNICAL ANALYSIS
# =========================================================

def analyze_timeframe(df):

    if df.empty:
        return None

    # -----------------------------------------------------
    # IMPORTANT
    #
    # Indicators are calculated on the entire historical
    # dataset.
    #
    # The final signal is taken from the latest COMPLETE
    # bar.
    #
    # This prevents the current partial bar from contaminating
    # the official signal.
    # -----------------------------------------------------

    data = df.copy()

    # -----------------------------------------------------
    # TREND
    # -----------------------------------------------------

    data = calculate_trend_indicators(data)

    # -----------------------------------------------------
    # MOMENTUM
    # -----------------------------------------------------

    data = calculate_momentum_indicators(data)

    # -----------------------------------------------------
    # VOLATILITY
    # -----------------------------------------------------

    data = calculate_volatility_indicators(data)

    # -----------------------------------------------------
    # VOLUME
    # -----------------------------------------------------

    data = calculate_volume_indicators(data)

    # -----------------------------------------------------
    # PRICE ACTION
    # -----------------------------------------------------

    data = calculate_price_action_indicators(data)

    # -----------------------------------------------------
    # VWAP / SUPPORT / RESISTANCE
    # -----------------------------------------------------

    data = calculate_vwap_support_indicators(data)

    # -----------------------------------------------------
    # MARKET STRUCTURE
    # -----------------------------------------------------

    data = calculate_market_structure(data)

    # -----------------------------------------------------
    # LAST COMPLETE BAR
    # -----------------------------------------------------

    complete_bar = get_last_complete_bar(data)

    if complete_bar.empty:
        return None

    # -----------------------------------------------------
    # ANALYSIS FUNCTIONS
    #
    # These functions read the last row.
    # Therefore we pass the complete-bar dataset.
    # -----------------------------------------------------

    trend = get_latest_trend_analysis(
        complete_bar
    )

    momentum = get_latest_momentum_analysis(
        complete_bar
    )

    volatility = get_latest_volatility_analysis(
        complete_bar
    )

    volume = get_latest_volume_analysis(
        complete_bar
    )

    price_action = get_latest_price_action_analysis(
        complete_bar
    )

    vwap_support = get_latest_vwap_support_analysis(
        complete_bar
    )

    market_structure = get_latest_market_structure_analysis(
        complete_bar
    )

    # -----------------------------------------------------
    # CURRENT / PARTIAL BAR
    # -----------------------------------------------------

    current_bar = None

    if "is_current_bar" in data.columns:

        current_rows = data[
            data["is_current_bar"]
        ]

        if not current_rows.empty:
            current_bar = current_rows.iloc[-1]

    # -----------------------------------------------------
    # RETURN
    # -----------------------------------------------------

    return {
        "data": data,

        "trend": trend,

        "momentum": momentum,

        "volatility": volatility,

        "volume": volume,

        "price_action": price_action,

        "vwap_support": vwap_support,

        "market_structure": market_structure,

        "complete_bar_timestamp":
            complete_bar.index[-1],

        "current_bar":
            current_bar
    }


# =========================================================
# PRINT TIMEFRAME ANALYSIS
# =========================================================

def print_timeframe_analysis(
    timeframe,
    result
):

    print("-" * 70)
    print(timeframe)

    if result is None:

        print("NO COMPLETE BAR AVAILABLE")

        return

    trend = result["trend"]
    momentum = result["momentum"]
    volatility = result["volatility"]
    volume = result["volume"]
    price_action = result["price_action"]
    vwap = result["vwap_support"]
    structure = result["market_structure"]

    # -----------------------------------------------------
    # BAR INFORMATION
    # -----------------------------------------------------

    print(
        f"Signal Bar       : "
        f"{result['complete_bar_timestamp']}"
    )

    print()

    # -----------------------------------------------------
    # PRICE
    # -----------------------------------------------------

    print(
        f"Close             : "
        f"${safe_float(trend['close']):.2f}"
    )

    print()

    # -----------------------------------------------------
    # TREND
    # -----------------------------------------------------

    print("TREND")

    print(
        f"Trend             : "
        f"{trend['trend']}"
    )

    print(
        f"Trend Strength    : "
        f"{safe_float(trend['trend_strength']):.0f}/100"
    )

    print(
        f"EMA20 Slope       : "
        f"{safe_float(trend['EMA20_slope']):.4f}%"
    )

    print(
        f"EMA50 Slope       : "
        f"{safe_float(trend['EMA50_slope']):.4f}%"
    )

    print()

    # -----------------------------------------------------
    # MOMENTUM
    # -----------------------------------------------------

    print("MOMENTUM")

    print(
        f"Momentum          : "
        f"{momentum['momentum']}"
    )

    print(
        f"Momentum Score    : "
        f"{safe_float(momentum['momentum_score']):.0f}/100"
    )

    print(
        f"RSI14             : "
        f"{safe_float(momentum['RSI14']):.2f}"
    )

    print(
        f"MACD              : "
        f"{safe_float(momentum['MACD']):.4f}"
    )

    print(
        f"MACD Signal       : "
        f"{safe_float(momentum['MACD_signal']):.4f}"
    )

    print(
        f"MACD Histogram    : "
        f"{safe_float(momentum['MACD_histogram']):.4f}"
    )

    print(
        f"ADX               : "
        f"{safe_float(momentum['ADX']):.2f}"
    )

    print(
        f"+DI               : "
        f"{safe_float(momentum['Plus_DI']):.2f}"
    )

    print(
        f"-DI               : "
        f"{safe_float(momentum['Minus_DI']):.2f}"
    )

    print()

    # -----------------------------------------------------
    # VOLATILITY
    # -----------------------------------------------------

    print("VOLATILITY")

    print(
        f"Volatility Regime : "
        f"{volatility['volatility_regime']}"
    )

    print(
        f"ATR14             : "
        f"${safe_float(volatility['ATR14']):.2f}"
    )

    print(
        f"ATR14 %           : "
        f"{safe_float(volatility['ATR14_pct']):.2f}%"
    )

    print(
        f"HV20              : "
        f"{safe_float(volatility['HistoricalVolatility20']):.2f}%"
    )

    print(
        f"BB Width          : "
        f"{safe_float(volatility['BB_width']):.2f}%"
    )

    print(
        f"BB %B             : "
        f"{safe_float(volatility['BB_percent_b']):.2f}"
    )

    print()

    # -----------------------------------------------------
    # VOLUME
    # -----------------------------------------------------

    print("VOLUME")

    print(
        f"Volume Signal      : "
        f"{volume['volume_signal']}"
    )

    print(
        f"Volume Score       : "
        f"{safe_float(volume['volume_score']):.0f}/100"
    )

    print(
        f"RVOL               : "
        f"{safe_float(volume['RVOL']):.2f}x"
    )

    print(
        f"MFI14              : "
        f"{safe_float(volume['MFI14']):.2f}"
    )

    print(
        f"OBV Bullish        : "
        f"{volume['OBV_bullish']}"
    )

    print(
        f"A/D Bullish        : "
        f"{volume['AD_bullish']}"
    )

    print()

    # -----------------------------------------------------
    # PRICE ACTION
    # -----------------------------------------------------

    print("PRICE ACTION")

    print(
        f"Price Action       : "
        f"{price_action['price_action_signal']}"
    )

    print(
        f"Price Action Score : "
        f"{safe_float(price_action['price_action_score']):.0f}/100"
    )

    print(
        f"Gap                : "
        f"{safe_float(price_action['gap_pct']):.2f}%"
    )

    print(
        f"Breakout           : "
        f"{price_action['Breakout']}"
    )

    print(
        f"Breakdown          : "
        f"{price_action['Breakdown']}"
    )

    print(
        f"Higher High       : "
        f"{price_action['Higher_High']}"
    )

    print(
        f"Higher Low        : "
        f"{price_action['Higher_Low']}"
    )

    print(
        f"Lower High        : "
        f"{price_action['Lower_High']}"
    )

    print(
        f"Lower Low         : "
        f"{price_action['Lower_Low']}"
    )

    print()

    # -----------------------------------------------------
    # VWAP / LEVELS
    # -----------------------------------------------------

    print("VWAP / LEVELS")

    print(
        f"VWAP Signal        : "
        f"{vwap['vwap_level_signal']}"
    )

    print(
        f"VWAP Score         : "
        f"{safe_float(vwap['vwap_level_score']):.0f}/100"
    )

    print(
        f"VWAP               : "
        f"${safe_float(vwap['VWAP']):.2f}"
    )

    print(
        f"Price vs VWAP      : "
        f"{safe_float(vwap['price_vs_VWAP_pct']):.2f}%"
    )

    print(
        f"VWAP Trend         : "
        f"{vwap['VWAP_trend']}"
    )

    print(
        f"Resistance 20      : "
        f"${safe_float(vwap['Resistance_20']):.2f}"
    )

    print(
        f"Support 20         : "
        f"${safe_float(vwap['Support_20']):.2f}"
    )

    print(
        f"Resistance 50      : "
        f"${safe_float(vwap['Resistance_50']):.2f}"
    )

    print(
        f"Support 50         : "
        f"${safe_float(vwap['Support_50']):.2f}"
    )

    print()

    # -----------------------------------------------------
    # MARKET STRUCTURE
    # -----------------------------------------------------

    print("MARKET STRUCTURE")

    print(
        f"Structure Trend    : "
        f"{structure['Structure_Trend']}"
    )

    print(
        f"Structure Signal   : "
        f"{structure['Structure_Signal']}"
    )

    print(
        f"Structure Score    : "
        f"{safe_float(structure['Structure_Score']):.0f}/100"
    )

    print(
        f"Bullish BOS        : "
        f"{structure['Bullish_BOS']}"
    )

    print(
        f"Bearish BOS        : "
        f"{structure['Bearish_BOS']}"
    )

    print(
        f"Bullish CHoCH      : "
        f"{structure['Bullish_CHoCH']}"
    )

    print(
        f"Bearish CHoCH      : "
        f"{structure['Bearish_CHoCH']}"
    )

    print(
        f"Last Swing High    : "
        f"${safe_float(structure['Last_Swing_High']):.2f}"
    )

    print(
        f"Last Swing Low     : "
        f"${safe_float(structure['Last_Swing_Low']):.2f}"
    )

    print()

    # -----------------------------------------------------
    # CURRENT BAR
    # -----------------------------------------------------

    current_bar = result["current_bar"]

    if current_bar is not None:

        print("CURRENT BAR")

        print(
            f"Current Close      : "
            f"${safe_float(current_bar['close']):.2f}"
        )

        print(
            f"Partial            : "
            f"{current_bar['is_partial']}"
        )

        print(
            f"Complete           : "
            f"{current_bar['is_complete']}"
        )

        print()


# =========================================================
# MAIN
# =========================================================

def main():

    print("=" * 70)
    print("MULTI-TIMEFRAME TECHNICAL ANALYZER")
    print("=" * 70)

    print()

    print(f"Symbol: {SYMBOL}")

    print(f"Feed  : {CONFIG['data']['feed'].upper()}")

    print(
        "Session: Regular Trading Hours "
        "(09:30-16:00 ET)"
    )

    print()

    # -----------------------------------------------------
    # DATA ENGINE
    # -----------------------------------------------------

    engine = MultiTimeframeDataEngine()

    print(
        "Loading multi-timeframe market data..."
    )

    print()

    data = engine.get_all_timeframes(
        symbol=SYMBOL,

        # Daily history
        daily_days=CONFIG["data"]["lookback_days"]["1D"],

        # 1H history
        hourly_days=CONFIG["data"]["lookback_days"]["1H"],

        # Intraday history
        fifteen_min_days=CONFIG["data"]["lookback_days"]["15Min"],
        five_min_days=CONFIG["data"]["lookback_days"]["5Min"],
        one_min_days=CONFIG["data"]["lookback_days"]["1Min"]
    )

    # -----------------------------------------------------
    # ANALYZE EACH TIMEFRAME
    # -----------------------------------------------------

    results = {}

    for timeframe in TIMEFRAMES:

        df = data.get(timeframe)

        if df is None or df.empty:

            print("-" * 70)
            print(timeframe)
            print("NO DATA")

            continue

        result = analyze_timeframe(df)

        results[timeframe] = result

        print_timeframe_analysis(
            timeframe,
            result
        )

    # -----------------------------------------------------
    # FINAL SUMMARY
    # -----------------------------------------------------

    print()

    print("=" * 70)
    print("MULTI-TIMEFRAME SUMMARY")
    print("=" * 70)

    print()

    for timeframe in TIMEFRAMES:

        result = results.get(timeframe)

        if result is None:
            continue

        trend = result["trend"]
        momentum = result["momentum"]
        volatility = result["volatility"]
        volume = result["volume"]
        price_action = result["price_action"]
        vwap = result["vwap_support"]
        structure = result["market_structure"]

        print(
            f"{timeframe:6} | "
            f"Trend={trend['trend']:8} | "
            f"Momentum={momentum['momentum']:8} | "
            f"Vol={volatility['volatility_regime']:8} | "
            f"Volume={volume['volume_signal']:8} | "
            f"PA={price_action['price_action_signal']:8} | "
            f"VWAP={vwap['vwap_level_signal']:8} | "
            f"Structure={structure['Structure_Trend']:8}"
        )

    print()

    print("=" * 70)
    print(
        "MULTI-TIMEFRAME TECHNICAL ANALYSIS COMPLETE"
    )
    print("=" * 70)


# =========================================================
# ENTRY POINT
# =========================================================

if __name__ == "__main__":
    main()
