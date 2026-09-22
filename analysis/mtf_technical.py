import logging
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

log = logging.getLogger("analysis.mtf_technical")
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

def analyze_timeframe(df, timeframe=None, daily=None):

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

    data = calculate_volatility_indicators(data, timeframe=timeframe)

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

    data = calculate_vwap_support_indicators(data, daily=daily)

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


def analyze_timeframes(data, timeframes=None):
    """Analyse every available timeframe of one symbol.

    Each frame is analysed with its own timeframe name and with the symbol's
    daily bars, which the day-based levels (previous day, 52 weeks) and the
    volatility annualisation need. Every caller goes through here so no entry
    point can quietly skip them again.
    """
    daily = data.get("1D")
    results = {}
    for timeframe in timeframes or TIMEFRAMES:
        frame = data.get(timeframe)
        if frame is None or frame.empty:
            continue
        results[timeframe] = analyze_timeframe(frame, timeframe, daily=daily)
    return results


# =========================================================
# PRINT TIMEFRAME ANALYSIS
# =========================================================

def print_timeframe_analysis(
    timeframe,
    result
):

    log.info("-" * 70)
    log.info(timeframe)

    if result is None:

        log.info("NO COMPLETE BAR AVAILABLE")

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

    log.info(
        f"Signal Bar       : "
        f"{result['complete_bar_timestamp']}"
    )

    log.info("")

    # -----------------------------------------------------
    # PRICE
    # -----------------------------------------------------

    log.info(
        f"Close             : "
        f"${safe_float(trend['close']):.2f}"
    )

    log.info("")

    # -----------------------------------------------------
    # TREND
    # -----------------------------------------------------

    log.info("TREND")

    log.info(
        f"Trend             : "
        f"{trend['trend']}"
    )

    log.info(
        f"Trend Strength    : "
        f"{safe_float(trend['trend_strength']):.0f}/100"
    )

    log.info(
        f"EMA20 Slope       : "
        f"{safe_float(trend['EMA20_slope']):.4f}%"
    )

    log.info(
        f"EMA50 Slope       : "
        f"{safe_float(trend['EMA50_slope']):.4f}%"
    )

    log.info("")

    # -----------------------------------------------------
    # MOMENTUM
    # -----------------------------------------------------

    log.info("MOMENTUM")

    log.info(
        f"Momentum          : "
        f"{momentum['momentum']}"
    )

    log.info(
        f"Momentum Score    : "
        f"{safe_float(momentum['momentum_score']):.0f}/100"
    )

    log.info(
        f"RSI14             : "
        f"{safe_float(momentum['RSI14']):.2f}"
    )

    log.info(
        f"MACD              : "
        f"{safe_float(momentum['MACD']):.4f}"
    )

    log.info(
        f"MACD Signal       : "
        f"{safe_float(momentum['MACD_signal']):.4f}"
    )

    log.info(
        f"MACD Histogram    : "
        f"{safe_float(momentum['MACD_histogram']):.4f}"
    )

    log.info(
        f"ADX               : "
        f"{safe_float(momentum['ADX']):.2f}"
    )

    log.info(
        f"+DI               : "
        f"{safe_float(momentum['Plus_DI']):.2f}"
    )

    log.info(
        f"-DI               : "
        f"{safe_float(momentum['Minus_DI']):.2f}"
    )

    log.info("")

    # -----------------------------------------------------
    # VOLATILITY
    # -----------------------------------------------------

    log.info("VOLATILITY")

    log.info(
        f"Volatility Regime : "
        f"{volatility['volatility_regime']}"
    )

    log.info(
        f"ATR14             : "
        f"${safe_float(volatility['ATR14']):.2f}"
    )

    log.info(
        f"ATR14 %           : "
        f"{safe_float(volatility['ATR14_pct']):.2f}%"
    )

    log.info(
        f"HV20              : "
        f"{safe_float(volatility['HistoricalVolatility20']):.2f}%"
    )

    log.info(
        f"BB Width          : "
        f"{safe_float(volatility['BB_width']):.2f}%"
    )

    log.info(
        f"BB %B             : "
        f"{safe_float(volatility['BB_percent_b']):.2f}"
    )

    log.info("")

    # -----------------------------------------------------
    # VOLUME
    # -----------------------------------------------------

    log.info("VOLUME")

    log.info(
        f"Volume Signal      : "
        f"{volume['volume_signal']}"
    )

    log.info(
        f"Volume Score       : "
        f"{safe_float(volume['volume_score']):.0f}/100"
    )

    log.info(
        f"RVOL (this bar)    : "
        f"{safe_float(volume['RVOL']):.2f}x"
    )

    log.info(
        f"RVOL (session)     : "
        f"{safe_float(volume['RVOL_day']):.2f}x"
    )

    log.info(
        f"MFI14              : "
        f"{safe_float(volume['MFI14']):.2f}"
    )

    log.info(
        f"OBV Bullish        : "
        f"{volume['OBV_bullish']}"
    )

    log.info(
        f"A/D Bullish        : "
        f"{volume['AD_bullish']}"
    )

    log.info("")

    # -----------------------------------------------------
    # PRICE ACTION
    # -----------------------------------------------------

    log.info("PRICE ACTION")

    log.info(
        f"Price Action       : "
        f"{price_action['price_action_signal']}"
    )

    log.info(
        f"Price Action Score : "
        f"{safe_float(price_action['price_action_score']):.0f}/100"
    )

    log.info(
        f"Gap                : "
        f"{safe_float(price_action['gap_pct']):.2f}%"
    )

    log.info(
        f"Breakout           : "
        f"{price_action['Breakout']}"
    )

    log.info(
        f"Breakdown          : "
        f"{price_action['Breakdown']}"
    )

    log.info(
        f"Bar Higher High   : "
        f"{price_action['Bar_Higher_High']}"
    )

    log.info(
        f"Bar Higher Low    : "
        f"{price_action['Bar_Higher_Low']}"
    )

    log.info(
        f"Bar Lower High    : "
        f"{price_action['Bar_Lower_High']}"
    )

    log.info(
        f"Bar Lower Low     : "
        f"{price_action['Bar_Lower_Low']}"
    )

    log.info("")

    # -----------------------------------------------------
    # VWAP / LEVELS
    # -----------------------------------------------------

    log.info("VWAP / LEVELS")

    log.info(
        f"VWAP Signal        : "
        f"{vwap['vwap_level_signal']}"
    )

    log.info(
        f"VWAP Score         : "
        f"{safe_float(vwap['vwap_level_score']):.0f}/100"
    )

    log.info(
        f"VWAP               : "
        f"${safe_float(vwap['VWAP']):.2f}"
    )

    log.info(
        f"Price vs VWAP      : "
        f"{safe_float(vwap['price_vs_VWAP_pct']):.2f}%"
    )

    log.info(
        f"VWAP Trend         : "
        f"{vwap['VWAP_trend']}"
    )

    log.info(
        f"Resistance 20      : "
        f"${safe_float(vwap['Resistance_20']):.2f}"
    )

    log.info(
        f"Support 20         : "
        f"${safe_float(vwap['Support_20']):.2f}"
    )

    log.info(
        f"Resistance 50      : "
        f"${safe_float(vwap['Resistance_50']):.2f}"
    )

    log.info(
        f"Support 50         : "
        f"${safe_float(vwap['Support_50']):.2f}"
    )

    log.info("")

    # -----------------------------------------------------
    # MARKET STRUCTURE
    # -----------------------------------------------------

    log.info("MARKET STRUCTURE")

    log.info(
        f"Structure Trend    : "
        f"{structure['Structure_Trend']}"
    )

    log.info(
        f"Structure Signal   : "
        f"{structure['Structure_Signal']}"
    )

    log.info(
        f"Structure Score    : "
        f"{safe_float(structure['Structure_Score']):.0f}/100"
    )

    log.info(
        f"Bullish BOS        : "
        f"{structure['Bullish_BOS']}"
    )

    log.info(
        f"Bearish BOS        : "
        f"{structure['Bearish_BOS']}"
    )

    log.info(
        f"Bullish CHoCH      : "
        f"{structure['Bullish_CHoCH']}"
    )

    log.info(
        f"Bearish CHoCH      : "
        f"{structure['Bearish_CHoCH']}"
    )

    log.info(
        f"Last Swing High    : "
        f"${safe_float(structure['Last_Swing_High']):.2f}"
    )

    log.info(
        f"Last Swing Low     : "
        f"${safe_float(structure['Last_Swing_Low']):.2f}"
    )

    log.info("")

    # -----------------------------------------------------
    # CURRENT BAR
    # -----------------------------------------------------

    current_bar = result["current_bar"]

    if current_bar is not None:

        log.info("CURRENT BAR")

        log.info(
            f"Current Close      : "
            f"${safe_float(current_bar['close']):.2f}"
        )

        log.info(
            f"Partial            : "
            f"{current_bar['is_partial']}"
        )

        log.info(
            f"Complete           : "
            f"{current_bar['is_complete']}"
        )

        log.info("")


# =========================================================
# MAIN
# =========================================================

def main():

    log.info("=" * 70)
    log.info("MULTI-TIMEFRAME TECHNICAL ANALYZER")
    log.info("=" * 70)

    log.info("")

    log.info(f"Symbol: {SYMBOL}")

    log.info(f"Feed  : {CONFIG['data']['live_feed'].upper()} (live)")

    log.info(
        "Session: Regular Trading Hours "
        "(09:30-16:00 ET)"
    )

    log.info("")

    # -----------------------------------------------------
    # DATA ENGINE
    # -----------------------------------------------------

    engine = MultiTimeframeDataEngine()

    log.info(
        "Loading multi-timeframe market data..."
    )

    log.info("")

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

            log.info("-" * 70)
            log.info(timeframe)
            log.info("NO DATA")

            continue

        result = analyze_timeframe(df, timeframe, daily=data.get("1D"))

        results[timeframe] = result

        print_timeframe_analysis(
            timeframe,
            result
        )

    # -----------------------------------------------------
    # FINAL SUMMARY
    # -----------------------------------------------------

    log.info("")

    log.info("=" * 70)
    log.info("MULTI-TIMEFRAME SUMMARY")
    log.info("=" * 70)

    log.info("")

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

        log.info(
            f"{timeframe:6} | "
            f"Trend={trend['trend']:8} | "
            f"Momentum={momentum['momentum']:8} | "
            f"Vol={volatility['volatility_regime']:8} | "
            f"Volume={volume['volume_signal']:8} | "
            f"PA={price_action['price_action_signal']:8} | "
            f"VWAP={vwap['vwap_level_signal']:8} | "
            f"Structure={structure['Structure_Trend']:8}"
        )

    log.info("")

    log.info("=" * 70)
    log.info(
        "MULTI-TIMEFRAME TECHNICAL ANALYSIS COMPLETE"
    )
    log.info("=" * 70)


# =========================================================
# ENTRY POINT
# =========================================================

if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "mtf_technical")
