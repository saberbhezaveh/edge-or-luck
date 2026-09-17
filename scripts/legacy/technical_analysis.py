"""LEGACY: first single-timeframe (daily) AAPL report. Superseded by analysis/mtf_technical.py; kept for reference only."""
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import os
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv

from core.logging_setup import setup_logging

log = setup_logging("legacy.technical_analysis")

from alpaca.data.historical import StockHistoricalDataClient
from alpaca.data.requests import StockBarsRequest
from alpaca.data.timeframe import TimeFrame
from alpaca.data.enums import DataFeed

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
# LOAD ALPACA CREDENTIALS
# =========================================================

load_dotenv()

api_key = os.getenv("ALPACA_API_KEY")
secret_key = os.getenv("ALPACA_SECRET_KEY")


# =========================================================
# ALPACA CLIENT
# =========================================================

client = StockHistoricalDataClient(
    api_key,
    secret_key
)


# =========================================================
# GET MARKET DATA
# =========================================================

end = datetime.now(timezone.utc)

start = end - timedelta(days=400)

request = StockBarsRequest(
    symbol_or_symbols="AAPL",
    timeframe=TimeFrame.Day,
    start=start,
    end=end,
    feed=DataFeed.IEX
)

bars = client.get_stock_bars(request)

df = bars.df

if hasattr(df.index, "levels"):
    df = df.xs(
        "AAPL",
        level="symbol"
    )


# =========================================================
# TREND ENGINE
# =========================================================

df = calculate_trend_indicators(df)

trend = get_latest_trend_analysis(df)


# =========================================================
# MOMENTUM ENGINE
# =========================================================

df = calculate_momentum_indicators(df)

momentum = get_latest_momentum_analysis(df)


# =========================================================
# VOLATILITY ENGINE
# =========================================================

df = calculate_volatility_indicators(df)

volatility = get_latest_volatility_analysis(df)


# =========================================================
# VOLUME ENGINE
# =========================================================

df = calculate_volume_indicators(df)

volume = get_latest_volume_analysis(df)


# =========================================================
# PRICE ACTION ENGINE
# =========================================================

df = calculate_price_action_indicators(df)

price_action = get_latest_price_action_analysis(df)


# =========================================================
# VWAP / SUPPORT / RESISTANCE ENGINE
# =========================================================

df = calculate_vwap_support_indicators(df)

vwap_support = get_latest_vwap_support_analysis(df)


# =========================================================
# MARKET STRUCTURE ENGINE
# =========================================================

df = calculate_market_structure(df)

market_structure = get_latest_market_structure_analysis(df)


# =========================================================
# MAIN OUTPUT
# =========================================================

log.info("\n==============================================")
log.info("          AAPL TECHNICAL ANALYSIS")
log.info("==============================================")

log.info(
    f"\nClose: "
    f"${trend['close']:.2f}"
)


# =========================================================
# TREND
# =========================================================

log.info("\n==============================================")
log.info("                 TREND")
log.info("==============================================")

log.info("\n--- TREND ---")

log.info(
    f"Trend          : "
    f"{trend['trend']}"
)

log.info(
    f"Trend Strength : "
    f"{trend['trend_strength']:.0f}/100"
)

log.info("\n--- EMA ---")

log.info(
    f"EMA9   : "
    f"${trend['EMA9']:.2f}"
)

log.info(
    f"EMA20  : "
    f"${trend['EMA20']:.2f}"
)

log.info(
    f"EMA50  : "
    f"${trend['EMA50']:.2f}"
)

log.info(
    f"EMA100 : "
    f"${trend['EMA100']:.2f}"
)

log.info(
    f"EMA200 : "
    f"${trend['EMA200']:.2f}"
)

log.info("\n--- SMA ---")

log.info(
    f"SMA20  : "
    f"${trend['SMA20']:.2f}"
)

log.info(
    f"SMA50  : "
    f"${trend['SMA50']:.2f}"
)

log.info(
    f"SMA100 : "
    f"${trend['SMA100']:.2f}"
)

log.info(
    f"SMA200 : "
    f"${trend['SMA200']:.2f}"
)

log.info("\n--- EMA SLOPE ---")

log.info(
    f"EMA20 slope  : "
    f"{trend['EMA20_slope']:.4f}%"
)

log.info(
    f"EMA50 slope  : "
    f"{trend['EMA50_slope']:.4f}%"
)

log.info(
    f"EMA100 slope : "
    f"{trend['EMA100_slope']:.4f}%"
)

log.info(
    f"EMA200 slope : "
    f"{trend['EMA200_slope']:.4f}%"
)

log.info("\n--- PRICE vs EMA ---")

log.info(
    f"Price vs EMA20  : "
    f"{trend['price_vs_EMA20_pct']:.2f}%"
)

log.info(
    f"Price vs EMA50  : "
    f"{trend['price_vs_EMA50_pct']:.2f}%"
)

log.info(
    f"Price vs EMA200 : "
    f"{trend['price_vs_EMA200_pct']:.2f}%"
)

log.info("\n--- CROSS SIGNALS ---")

log.info(
    f"Golden Cross 50/200 : "
    f"{trend['GoldenCross_50_200']}"
)

log.info(
    f"Death Cross 50/200  : "
    f"{trend['DeathCross_50_200']}"
)


# =========================================================
# MOMENTUM
# =========================================================

log.info("\n==============================================")
log.info("              MOMENTUM ANALYSIS")
log.info("==============================================")

log.info("\n--- RSI ---")

log.info(
    f"RSI7  : "
    f"{momentum['RSI7']:.2f}"
)

log.info(
    f"RSI14 : "
    f"{momentum['RSI14']:.2f}"
)

log.info(
    f"RSI21 : "
    f"{momentum['RSI21']:.2f}"
)

log.info("\n--- MACD ---")

log.info(
    f"MACD           : "
    f"{momentum['MACD']:.2f}"
)

log.info(
    f"MACD Signal    : "
    f"{momentum['MACD_signal']:.2f}"
)

log.info(
    f"MACD Histogram : "
    f"{momentum['MACD_histogram']:.2f}"
)

log.info(
    f"MACD Cross Up   : "
    f"{momentum['MACD_cross_up']}"
)

log.info(
    f"MACD Cross Down : "
    f"{momentum['MACD_cross_down']}"
)

log.info("\n--- STOCHASTIC ---")

log.info(
    f"%K : "
    f"{momentum['Stoch_K']:.2f}"
)

log.info(
    f"%D : "
    f"{momentum['Stoch_D']:.2f}"
)

log.info("\n--- WILLIAMS %R ---")

log.info(
    f"Williams %R : "
    f"{momentum['Williams_R']:.2f}"
)

log.info("\n--- ROC ---")

log.info(
    f"ROC5  : "
    f"{momentum['ROC5']:.2f}%"
)

log.info(
    f"ROC10 : "
    f"{momentum['ROC10']:.2f}%"
)

log.info(
    f"ROC20 : "
    f"{momentum['ROC20']:.2f}%"
)

log.info("\n--- ADX / DIRECTIONAL MOVEMENT ---")

log.info(
    f"ADX     : "
    f"{momentum['ADX']:.2f}"
)

log.info(
    f"+DI     : "
    f"{momentum['Plus_DI']:.2f}"
)

log.info(
    f"-DI     : "
    f"{momentum['Minus_DI']:.2f}"
)

log.info("\n--- MOMENTUM SCORE ---")

log.info(
    f"Momentum Score : "
    f"{momentum['momentum_score']:.0f}/100"
)

log.info(
    f"Momentum       : "
    f"{momentum['momentum']}"
)


# =========================================================
# VOLATILITY
# =========================================================

log.info("\n==============================================")
log.info("             VOLATILITY ANALYSIS")
log.info("==============================================")

log.info("\n--- ATR ---")

log.info(
    f"ATR7  : "
    f"${volatility['ATR7']:.2f}"
)

log.info(
    f"ATR14 : "
    f"${volatility['ATR14']:.2f}"
)

log.info(
    f"ATR21 : "
    f"${volatility['ATR21']:.2f}"
)

log.info("\n--- ATR % ---")

log.info(
    f"ATR7 %  : "
    f"{volatility['ATR7_pct']:.2f}%"
)

log.info(
    f"ATR14 % : "
    f"{volatility['ATR14_pct']:.2f}%"
)

log.info(
    f"ATR21 % : "
    f"{volatility['ATR21_pct']:.2f}%"
)

log.info("\n--- BOLLINGER BANDS ---")

log.info(
    f"Middle : "
    f"${volatility['BB_middle']:.2f}"
)

log.info(
    f"Upper  : "
    f"${volatility['BB_upper']:.2f}"
)

log.info(
    f"Lower  : "
    f"${volatility['BB_lower']:.2f}"
)

log.info(
    f"BB Width : "
    f"{volatility['BB_width']:.2f}%"
)

log.info(
    f"BB %B    : "
    f"{volatility['BB_percent_b']:.2f}"
)

log.info("\n--- HISTORICAL VOLATILITY ---")

log.info(
    f"HV10 : "
    f"{volatility['HistoricalVolatility10']:.2f}%"
)

log.info(
    f"HV20 : "
    f"{volatility['HistoricalVolatility20']:.2f}%"
)

log.info(
    f"HV30 : "
    f"{volatility['HistoricalVolatility30']:.2f}%"
)

log.info("\n--- VOLATILITY REGIME ---")

log.info(
    f"Volatility Percentile : "
    f"{volatility['volatility_percentile']:.2f}"
)

log.info(
    f"Volatility Regime     : "
    f"{volatility['volatility_regime']}"
)

log.info(
    f"Volatility Rising     : "
    f"{volatility['volatility_rising']}"
)

log.info(
    f"Volatility Score      : "
    f"{volatility['volatility_score']:.0f}/100"
)


# =========================================================
# VOLUME
# =========================================================

log.info("\n==============================================")
log.info("                VOLUME ANALYSIS")
log.info("==============================================")

log.info("\n--- VOLUME ---")

log.info(
    f"Volume       : "
    f"{volume['volume']:,.0f}"
)

log.info(
    f"Volume SMA10 : "
    f"{volume['Volume_SMA10']:,.0f}"
)

log.info(
    f"Volume SMA20 : "
    f"{volume['Volume_SMA20']:,.0f}"
)

log.info(
    f"Volume SMA50 : "
    f"{volume['Volume_SMA50']:,.0f}"
)

log.info("\n--- RELATIVE VOLUME ---")

log.info(
    f"RVOL         : "
    f"{volume['RVOL']:.2f}x"
)

log.info(
    f"Volume Spike : "
    f"{volume['Volume_Spike']}"
)

log.info(
    f"Volume High  : "
    f"{volume['Volume_High']}"
)

log.info(
    f"Volume Low   : "
    f"{volume['Volume_Low']}"
)

log.info("\n--- OBV ---")

log.info(
    f"OBV          : "
    f"{volume['OBV']:,.0f}"
)

log.info(
    f"OBV SMA20    : "
    f"{volume['OBV_SMA20']:,.0f}"
)

log.info(
    f"OBV Bullish  : "
    f"{volume['OBV_bullish']}"
)

log.info(
    f"OBV Slope    : "
    f"{volume['OBV_slope']:.2f}%"
)

log.info("\n--- MONEY FLOW INDEX ---")

log.info(
    f"MFI14          : "
    f"{volume['MFI14']:.2f}"
)

log.info(
    f"MFI Overbought : "
    f"{volume['MFI_overbought']}"
)

log.info(
    f"MFI Oversold   : "
    f"{volume['MFI_oversold']}"
)

log.info("\n--- ACCUMULATION / DISTRIBUTION ---")

log.info(
    f"AD Line      : "
    f"{volume['AD_Line']:,.0f}"
)

log.info(
    f"AD Bullish   : "
    f"{volume['AD_bullish']}"
)

log.info(
    f"AD Slope     : "
    f"{volume['AD_slope']:,.0f}"
)

log.info("\n--- VOLUME TREND ---")

log.info(
    f"Volume Trend : "
    f"{volume['Volume_trend']}"
)

log.info("\n--- VOLUME SCORE ---")

log.info(
    f"Volume Score : "
    f"{volume['volume_score']:.0f}/100"
)

log.info(
    f"Volume Signal: "
    f"{volume['volume_signal']}"
)


# =========================================================
# PRICE ACTION
# =========================================================

log.info("\n==============================================")
log.info("             PRICE ACTION")
log.info("==============================================")

log.info("\n--- CANDLE ---")

log.info(
    f"Candle Range : "
    f"${price_action['candle_range']:.2f}"
)

log.info(
    f"Candle Body  : "
    f"${price_action['candle_body']:.2f}"
)

log.info(
    f"Upper Wick   : "
    f"${price_action['upper_wick']:.2f}"
)

log.info(
    f"Lower Wick   : "
    f"${price_action['lower_wick']:.2f}"
)

log.info(
    f"Bullish Candle : "
    f"{price_action['bullish_candle']}"
)

log.info(
    f"Bearish Candle : "
    f"{price_action['bearish_candle']}"
)

log.info("\n--- GAP ---")

log.info(
    f"Gap %          : "
    f"{price_action['gap_pct']:.2f}%"
)

log.info(
    f"Gap Up         : "
    f"{price_action['gap_up']}"
)

log.info(
    f"Gap Down       : "
    f"{price_action['gap_down']}"
)

log.info(
    f"Large Gap Up   : "
    f"{price_action['large_gap_up']}"
)

log.info(
    f"Large Gap Down : "
    f"{price_action['large_gap_down']}"
)

log.info("\n--- PRICE ACTION MARKET STRUCTURE ---")

log.info(
    f"Higher High : "
    f"{price_action['Bar_Higher_High']}"
)

log.info(
    f"Higher Low  : "
    f"{price_action['Bar_Higher_Low']}"
)

log.info(
    f"Lower High  : "
    f"{price_action['Bar_Lower_High']}"
)

log.info(
    f"Lower Low   : "
    f"{price_action['Bar_Lower_Low']}"
)

log.info(
    f"Swing High  : "
    f"{price_action['PA_Swing_High']}"
)

log.info(
    f"Swing Low   : "
    f"{price_action['PA_Swing_Low']}"
)

log.info("\n--- KEY LEVELS ---")

log.info(
    f"Recent Swing High : "
    f"${price_action['Recent_Swing_High']:.2f}"
)

log.info(
    f"Recent Swing Low  : "
    f"${price_action['Recent_Swing_Low']:.2f}"
)

log.info("\n--- BREAKOUT / BREAKDOWN ---")

log.info(
    f"Breakout : "
    f"{price_action['Breakout']}"
)

log.info(
    f"Breakout Strength : "
    f"{price_action['Breakout_strength']:.2f}%"
)

log.info(
    f"Breakdown : "
    f"{price_action['Breakdown']}"
)

log.info(
    f"Breakdown Strength : "
    f"{price_action['Breakdown_strength']:.2f}%"
)

log.info("\n--- CANDLESTICK PATTERNS ---")

log.info(
    f"Inside Bar       : "
    f"{price_action['Inside_Bar']}"
)

log.info(
    f"Outside Bar      : "
    f"{price_action['Outside_Bar']}"
)

log.info(
    f"Doji             : "
    f"{price_action['Doji']}"
)

log.info(
    f"Hammer           : "
    f"{price_action['Hammer']}"
)

log.info(
    f"Shooting Star    : "
    f"{price_action['Shooting_Star']}"
)

log.info(
    f"Bullish Engulfing: "
    f"{price_action['Bullish_Engulfing']}"
)

log.info(
    f"Bearish Engulfing: "
    f"{price_action['Bearish_Engulfing']}"
)

log.info(
    f"Bullish Marubozu : "
    f"{price_action['Bullish_Marubozu']}"
)

log.info(
    f"Bearish Marubozu : "
    f"{price_action['Bearish_Marubozu']}"
)

log.info("\n--- PRICE ACTION SCORE ---")

log.info(
    f"Price Action Score : "
    f"{price_action['price_action_score']:.0f}/100"
)

log.info(
    f"Price Action Signal: "
    f"{price_action['price_action_signal']}"
)


# =========================================================
# VWAP / SUPPORT / RESISTANCE
# =========================================================

log.info("\n==============================================")
log.info("       VWAP / SUPPORT / RESISTANCE")
log.info("==============================================")

log.info("\n--- VWAP ---")

log.info(
    f"VWAP : "
    f"${vwap_support['VWAP']:.2f}"
)

log.info(
    f"Price vs VWAP : "
    f"{vwap_support['price_vs_VWAP_pct']:.2f}%"
)

log.info(
    f"Above VWAP : "
    f"{vwap_support['above_VWAP']}"
)

log.info(
    f"Below VWAP : "
    f"{vwap_support['below_VWAP']}"
)

log.info(
    f"VWAP Slope : "
    f"{vwap_support['VWAP_slope']:.4f}%"
)

log.info(
    f"VWAP Trend : "
    f"{vwap_support['VWAP_trend']}"
)

log.info(
    f"VWAP20 : "
    f"${vwap_support['VWAP20']:.2f}"
)

log.info(
    f"VWAP50 : "
    f"${vwap_support['VWAP50']:.2f}"
)

log.info("\n--- PREVIOUS DAY ---")

log.info(
    f"Previous Day High : "
    f"${vwap_support['Previous_Day_High']:.2f}"
)

log.info(
    f"Previous Day Low  : "
    f"${vwap_support['Previous_Day_Low']:.2f}"
)

log.info(
    f"Distance to Day High : "
    f"{vwap_support['distance_to_previous_day_high_pct']:.2f}%"
)

log.info(
    f"Distance to Day Low : "
    f"{vwap_support['distance_to_previous_day_low_pct']:.2f}%"
)

log.info("\n--- PREVIOUS WEEK ---")

log.info(
    f"Previous Week High : "
    f"${vwap_support['Previous_Week_High']:.2f}"
)

log.info(
    f"Previous Week Low : "
    f"${vwap_support['Previous_Week_Low']:.2f}"
)

log.info("\n--- 20 PERIOD LEVELS ---")

log.info(
    f"Resistance 20 : "
    f"${vwap_support['Resistance_20']:.2f}"
)

log.info(
    f"Support 20 : "
    f"${vwap_support['Support_20']:.2f}"
)

log.info(
    f"Distance to Resistance 20 : "
    f"{vwap_support['distance_to_resistance20_pct']:.2f}%"
)

log.info(
    f"Distance to Support 20 : "
    f"{vwap_support['distance_to_support20_pct']:.2f}%"
)

log.info(
    f"Near Resistance 20 : "
    f"{vwap_support['near_resistance20']}"
)

log.info(
    f"Near Support 20 : "
    f"{vwap_support['near_support20']}"
)

log.info("\n--- 50 PERIOD LEVELS ---")

log.info(
    f"Resistance 50 : "
    f"${vwap_support['Resistance_50']:.2f}"
)

log.info(
    f"Support 50 : "
    f"${vwap_support['Support_50']:.2f}"
)

log.info(
    f"Distance to Resistance 50 : "
    f"{vwap_support['distance_to_resistance50_pct']:.2f}%"
)

log.info(
    f"Distance to Support 50 : "
    f"{vwap_support['distance_to_support50_pct']:.2f}%"
)

log.info(
    f"Near Resistance 50 : "
    f"{vwap_support['near_resistance50']}"
)

log.info(
    f"Near Support 50 : "
    f"{vwap_support['near_support50']}"
)

log.info("\n--- 52 WEEK LEVELS ---")

log.info(
    f"52W High : "
    f"${vwap_support['52W_High']:.2f}"
)

log.info(
    f"52W Low : "
    f"${vwap_support['52W_Low']:.2f}"
)

log.info(
    f"Distance to 52W High : "
    f"{vwap_support['distance_to_52W_high_pct']:.2f}%"
)

log.info(
    f"Distance to 52W Low : "
    f"{vwap_support['distance_to_52W_low_pct']:.2f}%"
)

log.info("\n--- BREAK LEVELS ---")

log.info(
    f"Break Above Resistance 20 : "
    f"{vwap_support['break_above_resistance20']}"
)

log.info(
    f"Break Below Support 20 : "
    f"{vwap_support['break_below_support20']}"
)

log.info(
    f"Break Above Resistance 50 : "
    f"{vwap_support['break_above_resistance50']}"
)

log.info(
    f"Break Below Support 50 : "
    f"{vwap_support['break_below_support50']}"
)

log.info("\n--- VWAP / LEVEL SCORE ---")

log.info(
    f"VWAP / Level Score : "
    f"{vwap_support['vwap_level_score']:.0f}/100"
)

log.info(
    f"VWAP / Level Signal : "
    f"{vwap_support['vwap_level_signal']}"
)


# =========================================================
# MARKET STRUCTURE
# =========================================================

log.info("\n==============================================")
log.info("             MARKET STRUCTURE")
log.info("==============================================")

log.info("\n--- SWING POINTS ---")

log.info(
    f"Swing High : "
    f"{market_structure['Swing_High']}"
)

log.info(
    f"Swing Low  : "
    f"{market_structure['Swing_Low']}"
)

log.info("\n--- STRUCTURE EVENTS ---")

log.info(
    f"Higher High : "
    f"{market_structure['Higher_High']}"
)

log.info(
    f"Higher Low  : "
    f"{market_structure['Higher_Low']}"
)

log.info(
    f"Lower High  : "
    f"{market_structure['Lower_High']}"
)

log.info(
    f"Lower Low   : "
    f"{market_structure['Lower_Low']}"
)

log.info("\n--- SWING LEVELS ---")

log.info(
    f"Last Swing High : "
    f"${market_structure['Last_Swing_High']:.2f}"
)

log.info(
    f"Last Swing Low  : "
    f"${market_structure['Last_Swing_Low']:.2f}"
)

log.info(
    f"Previous Swing High : "
    f"${market_structure['Previous_Swing_High']:.2f}"
)

log.info(
    f"Previous Swing Low  : "
    f"${market_structure['Previous_Swing_Low']:.2f}"
)

log.info("\n--- BOS ---")

log.info(
    f"Bullish BOS : "
    f"{market_structure['Bullish_BOS']}"
)

log.info(
    f"Bearish BOS : "
    f"{market_structure['Bearish_BOS']}"
)

log.info(
    f"BOS         : "
    f"{market_structure['BOS']}"
)

log.info("\n--- CHoCH ---")

log.info(
    f"Bullish CHoCH : "
    f"{market_structure['Bullish_CHoCH']}"
)

log.info(
    f"Bearish CHoCH : "
    f"{market_structure['Bearish_CHoCH']}"
)

log.info(
    f"CHoCH         : "
    f"{market_structure['CHoCH']}"
)

log.info("\n--- STRUCTURE TREND ---")

log.info(
    f"Structure Trend : "
    f"{market_structure['Structure_Trend']}"
)

log.info("\n--- DISTANCE TO SWING LEVELS ---")

log.info(
    f"Distance to Swing High : "
    f"{market_structure['Distance_to_Swing_High_pct']:.2f}%"
)

log.info(
    f"Distance to Swing Low : "
    f"{market_structure['Distance_to_Swing_Low_pct']:.2f}%"
)

log.info("\n--- STRUCTURE SCORE ---")

log.info(
    f"Structure Score    : "
    f"{market_structure['Structure_Score']:.0f}/100"
)

log.info(
    f"Structure Strength : "
    f"{market_structure['Structure_Strength']:.0f}/100"
)

log.info(
    f"Structure Signal   : "
    f"{market_structure['Structure_Signal']}"
)


# =========================================================
# COMPLETE
# =========================================================

log.info("\n==============================================")
log.info("              ANALYSIS COMPLETE")
log.info("==============================================\n")
