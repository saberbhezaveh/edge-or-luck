import os
from datetime import datetime, timedelta, timezone

from dotenv import load_dotenv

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

print("\n==============================================")
print("          AAPL TECHNICAL ANALYSIS")
print("==============================================")

print(
    f"\nClose: "
    f"${trend['close']:.2f}"
)


# =========================================================
# TREND
# =========================================================

print("\n==============================================")
print("                 TREND")
print("==============================================")

print("\n--- TREND ---")

print(
    f"Trend          : "
    f"{trend['trend']}"
)

print(
    f"Trend Strength : "
    f"{trend['trend_strength']:.0f}/100"
)

print("\n--- EMA ---")

print(
    f"EMA9   : "
    f"${trend['EMA9']:.2f}"
)

print(
    f"EMA20  : "
    f"${trend['EMA20']:.2f}"
)

print(
    f"EMA50  : "
    f"${trend['EMA50']:.2f}"
)

print(
    f"EMA100 : "
    f"${trend['EMA100']:.2f}"
)

print(
    f"EMA200 : "
    f"${trend['EMA200']:.2f}"
)

print("\n--- SMA ---")

print(
    f"SMA20  : "
    f"${trend['SMA20']:.2f}"
)

print(
    f"SMA50  : "
    f"${trend['SMA50']:.2f}"
)

print(
    f"SMA100 : "
    f"${trend['SMA100']:.2f}"
)

print(
    f"SMA200 : "
    f"${trend['SMA200']:.2f}"
)

print("\n--- EMA SLOPE ---")

print(
    f"EMA20 slope  : "
    f"{trend['EMA20_slope']:.4f}%"
)

print(
    f"EMA50 slope  : "
    f"{trend['EMA50_slope']:.4f}%"
)

print(
    f"EMA100 slope : "
    f"{trend['EMA100_slope']:.4f}%"
)

print(
    f"EMA200 slope : "
    f"{trend['EMA200_slope']:.4f}%"
)

print("\n--- PRICE vs EMA ---")

print(
    f"Price vs EMA20  : "
    f"{trend['price_vs_EMA20_pct']:.2f}%"
)

print(
    f"Price vs EMA50  : "
    f"{trend['price_vs_EMA50_pct']:.2f}%"
)

print(
    f"Price vs EMA200 : "
    f"{trend['price_vs_EMA200_pct']:.2f}%"
)

print("\n--- CROSS SIGNALS ---")

print(
    f"Golden Cross 50/200 : "
    f"{trend['GoldenCross_50_200']}"
)

print(
    f"Death Cross 50/200  : "
    f"{trend['DeathCross_50_200']}"
)


# =========================================================
# MOMENTUM
# =========================================================

print("\n==============================================")
print("              MOMENTUM ANALYSIS")
print("==============================================")

print("\n--- RSI ---")

print(
    f"RSI7  : "
    f"{momentum['RSI7']:.2f}"
)

print(
    f"RSI14 : "
    f"{momentum['RSI14']:.2f}"
)

print(
    f"RSI21 : "
    f"{momentum['RSI21']:.2f}"
)

print("\n--- MACD ---")

print(
    f"MACD           : "
    f"{momentum['MACD']:.2f}"
)

print(
    f"MACD Signal    : "
    f"{momentum['MACD_signal']:.2f}"
)

print(
    f"MACD Histogram : "
    f"{momentum['MACD_histogram']:.2f}"
)

print(
    f"MACD Cross Up   : "
    f"{momentum['MACD_cross_up']}"
)

print(
    f"MACD Cross Down : "
    f"{momentum['MACD_cross_down']}"
)

print("\n--- STOCHASTIC ---")

print(
    f"%K : "
    f"{momentum['Stoch_K']:.2f}"
)

print(
    f"%D : "
    f"{momentum['Stoch_D']:.2f}"
)

print("\n--- WILLIAMS %R ---")

print(
    f"Williams %R : "
    f"{momentum['Williams_R']:.2f}"
)

print("\n--- ROC ---")

print(
    f"ROC5  : "
    f"{momentum['ROC5']:.2f}%"
)

print(
    f"ROC10 : "
    f"{momentum['ROC10']:.2f}%"
)

print(
    f"ROC20 : "
    f"{momentum['ROC20']:.2f}%"
)

print("\n--- ADX / DIRECTIONAL MOVEMENT ---")

print(
    f"ADX     : "
    f"{momentum['ADX']:.2f}"
)

print(
    f"+DI     : "
    f"{momentum['Plus_DI']:.2f}"
)

print(
    f"-DI     : "
    f"{momentum['Minus_DI']:.2f}"
)

print("\n--- MOMENTUM SCORE ---")

print(
    f"Momentum Score : "
    f"{momentum['momentum_score']:.0f}/100"
)

print(
    f"Momentum       : "
    f"{momentum['momentum']}"
)


# =========================================================
# VOLATILITY
# =========================================================

print("\n==============================================")
print("             VOLATILITY ANALYSIS")
print("==============================================")

print("\n--- ATR ---")

print(
    f"ATR7  : "
    f"${volatility['ATR7']:.2f}"
)

print(
    f"ATR14 : "
    f"${volatility['ATR14']:.2f}"
)

print(
    f"ATR21 : "
    f"${volatility['ATR21']:.2f}"
)

print("\n--- ATR % ---")

print(
    f"ATR7 %  : "
    f"{volatility['ATR7_pct']:.2f}%"
)

print(
    f"ATR14 % : "
    f"{volatility['ATR14_pct']:.2f}%"
)

print(
    f"ATR21 % : "
    f"{volatility['ATR21_pct']:.2f}%"
)

print("\n--- BOLLINGER BANDS ---")

print(
    f"Middle : "
    f"${volatility['BB_middle']:.2f}"
)

print(
    f"Upper  : "
    f"${volatility['BB_upper']:.2f}"
)

print(
    f"Lower  : "
    f"${volatility['BB_lower']:.2f}"
)

print(
    f"BB Width : "
    f"{volatility['BB_width']:.2f}%"
)

print(
    f"BB %B    : "
    f"{volatility['BB_percent_b']:.2f}"
)

print("\n--- HISTORICAL VOLATILITY ---")

print(
    f"HV10 : "
    f"{volatility['HistoricalVolatility10']:.2f}%"
)

print(
    f"HV20 : "
    f"{volatility['HistoricalVolatility20']:.2f}%"
)

print(
    f"HV30 : "
    f"{volatility['HistoricalVolatility30']:.2f}%"
)

print("\n--- VOLATILITY REGIME ---")

print(
    f"Volatility Percentile : "
    f"{volatility['volatility_percentile']:.2f}"
)

print(
    f"Volatility Regime     : "
    f"{volatility['volatility_regime']}"
)

print(
    f"Volatility Rising     : "
    f"{volatility['volatility_rising']}"
)

print(
    f"Volatility Score      : "
    f"{volatility['volatility_score']:.0f}/100"
)


# =========================================================
# VOLUME
# =========================================================

print("\n==============================================")
print("                VOLUME ANALYSIS")
print("==============================================")

print("\n--- VOLUME ---")

print(
    f"Volume       : "
    f"{volume['volume']:,.0f}"
)

print(
    f"Volume SMA10 : "
    f"{volume['Volume_SMA10']:,.0f}"
)

print(
    f"Volume SMA20 : "
    f"{volume['Volume_SMA20']:,.0f}"
)

print(
    f"Volume SMA50 : "
    f"{volume['Volume_SMA50']:,.0f}"
)

print("\n--- RELATIVE VOLUME ---")

print(
    f"RVOL         : "
    f"{volume['RVOL']:.2f}x"
)

print(
    f"Volume Spike : "
    f"{volume['Volume_Spike']}"
)

print(
    f"Volume High  : "
    f"{volume['Volume_High']}"
)

print(
    f"Volume Low   : "
    f"{volume['Volume_Low']}"
)

print("\n--- OBV ---")

print(
    f"OBV          : "
    f"{volume['OBV']:,.0f}"
)

print(
    f"OBV SMA20    : "
    f"{volume['OBV_SMA20']:,.0f}"
)

print(
    f"OBV Bullish  : "
    f"{volume['OBV_bullish']}"
)

print(
    f"OBV Slope    : "
    f"{volume['OBV_slope']:.2f}%"
)

print("\n--- MONEY FLOW INDEX ---")

print(
    f"MFI14          : "
    f"{volume['MFI14']:.2f}"
)

print(
    f"MFI Overbought : "
    f"{volume['MFI_overbought']}"
)

print(
    f"MFI Oversold   : "
    f"{volume['MFI_oversold']}"
)

print("\n--- ACCUMULATION / DISTRIBUTION ---")

print(
    f"AD Line      : "
    f"{volume['AD_Line']:,.0f}"
)

print(
    f"AD Bullish   : "
    f"{volume['AD_bullish']}"
)

print(
    f"AD Slope     : "
    f"{volume['AD_slope']:,.0f}"
)

print("\n--- VOLUME TREND ---")

print(
    f"Volume Trend : "
    f"{volume['Volume_trend']}"
)

print("\n--- VOLUME SCORE ---")

print(
    f"Volume Score : "
    f"{volume['volume_score']:.0f}/100"
)

print(
    f"Volume Signal: "
    f"{volume['volume_signal']}"
)


# =========================================================
# PRICE ACTION
# =========================================================

print("\n==============================================")
print("             PRICE ACTION")
print("==============================================")

print("\n--- CANDLE ---")

print(
    f"Candle Range : "
    f"${price_action['candle_range']:.2f}"
)

print(
    f"Candle Body  : "
    f"${price_action['candle_body']:.2f}"
)

print(
    f"Upper Wick   : "
    f"${price_action['upper_wick']:.2f}"
)

print(
    f"Lower Wick   : "
    f"${price_action['lower_wick']:.2f}"
)

print(
    f"Bullish Candle : "
    f"{price_action['bullish_candle']}"
)

print(
    f"Bearish Candle : "
    f"{price_action['bearish_candle']}"
)

print("\n--- GAP ---")

print(
    f"Gap %          : "
    f"{price_action['gap_pct']:.2f}%"
)

print(
    f"Gap Up         : "
    f"{price_action['gap_up']}"
)

print(
    f"Gap Down       : "
    f"{price_action['gap_down']}"
)

print(
    f"Large Gap Up   : "
    f"{price_action['large_gap_up']}"
)

print(
    f"Large Gap Down : "
    f"{price_action['large_gap_down']}"
)

print("\n--- PRICE ACTION MARKET STRUCTURE ---")

print(
    f"Higher High : "
    f"{price_action['Higher_High']}"
)

print(
    f"Higher Low  : "
    f"{price_action['Higher_Low']}"
)

print(
    f"Lower High  : "
    f"{price_action['Lower_High']}"
)

print(
    f"Lower Low   : "
    f"{price_action['Lower_Low']}"
)

print(
    f"Swing High  : "
    f"{price_action['Swing_High']}"
)

print(
    f"Swing Low   : "
    f"{price_action['Swing_Low']}"
)

print("\n--- KEY LEVELS ---")

print(
    f"Recent Swing High : "
    f"${price_action['Recent_Swing_High']:.2f}"
)

print(
    f"Recent Swing Low  : "
    f"${price_action['Recent_Swing_Low']:.2f}"
)

print("\n--- BREAKOUT / BREAKDOWN ---")

print(
    f"Breakout : "
    f"{price_action['Breakout']}"
)

print(
    f"Breakout Strength : "
    f"{price_action['Breakout_strength']:.2f}%"
)

print(
    f"Breakdown : "
    f"{price_action['Breakdown']}"
)

print(
    f"Breakdown Strength : "
    f"{price_action['Breakdown_strength']:.2f}%"
)

print("\n--- CANDLESTICK PATTERNS ---")

print(
    f"Inside Bar       : "
    f"{price_action['Inside_Bar']}"
)

print(
    f"Outside Bar      : "
    f"{price_action['Outside_Bar']}"
)

print(
    f"Doji             : "
    f"{price_action['Doji']}"
)

print(
    f"Hammer           : "
    f"{price_action['Hammer']}"
)

print(
    f"Shooting Star    : "
    f"{price_action['Shooting_Star']}"
)

print(
    f"Bullish Engulfing: "
    f"{price_action['Bullish_Engulfing']}"
)

print(
    f"Bearish Engulfing: "
    f"{price_action['Bearish_Engulfing']}"
)

print(
    f"Bullish Marubozu : "
    f"{price_action['Bullish_Marubozu']}"
)

print(
    f"Bearish Marubozu : "
    f"{price_action['Bearish_Marubozu']}"
)

print("\n--- PRICE ACTION SCORE ---")

print(
    f"Price Action Score : "
    f"{price_action['price_action_score']:.0f}/100"
)

print(
    f"Price Action Signal: "
    f"{price_action['price_action_signal']}"
)


# =========================================================
# VWAP / SUPPORT / RESISTANCE
# =========================================================

print("\n==============================================")
print("       VWAP / SUPPORT / RESISTANCE")
print("==============================================")

print("\n--- VWAP ---")

print(
    f"VWAP : "
    f"${vwap_support['VWAP']:.2f}"
)

print(
    f"Price vs VWAP : "
    f"{vwap_support['price_vs_VWAP_pct']:.2f}%"
)

print(
    f"Above VWAP : "
    f"{vwap_support['above_VWAP']}"
)

print(
    f"Below VWAP : "
    f"{vwap_support['below_VWAP']}"
)

print(
    f"VWAP Slope : "
    f"{vwap_support['VWAP_slope']:.4f}%"
)

print(
    f"VWAP Trend : "
    f"{vwap_support['VWAP_trend']}"
)

print(
    f"VWAP20 : "
    f"${vwap_support['VWAP20']:.2f}"
)

print(
    f"VWAP50 : "
    f"${vwap_support['VWAP50']:.2f}"
)

print("\n--- PREVIOUS DAY ---")

print(
    f"Previous Day High : "
    f"${vwap_support['Previous_Day_High']:.2f}"
)

print(
    f"Previous Day Low  : "
    f"${vwap_support['Previous_Day_Low']:.2f}"
)

print(
    f"Distance to Day High : "
    f"{vwap_support['distance_to_previous_day_high_pct']:.2f}%"
)

print(
    f"Distance to Day Low : "
    f"{vwap_support['distance_to_previous_day_low_pct']:.2f}%"
)

print("\n--- PREVIOUS WEEK ---")

print(
    f"Previous Week High : "
    f"${vwap_support['Previous_Week_High']:.2f}"
)

print(
    f"Previous Week Low : "
    f"${vwap_support['Previous_Week_Low']:.2f}"
)

print("\n--- 20 PERIOD LEVELS ---")

print(
    f"Resistance 20 : "
    f"${vwap_support['Resistance_20']:.2f}"
)

print(
    f"Support 20 : "
    f"${vwap_support['Support_20']:.2f}"
)

print(
    f"Distance to Resistance 20 : "
    f"{vwap_support['distance_to_resistance20_pct']:.2f}%"
)

print(
    f"Distance to Support 20 : "
    f"{vwap_support['distance_to_support20_pct']:.2f}%"
)

print(
    f"Near Resistance 20 : "
    f"{vwap_support['near_resistance20']}"
)

print(
    f"Near Support 20 : "
    f"{vwap_support['near_support20']}"
)

print("\n--- 50 PERIOD LEVELS ---")

print(
    f"Resistance 50 : "
    f"${vwap_support['Resistance_50']:.2f}"
)

print(
    f"Support 50 : "
    f"${vwap_support['Support_50']:.2f}"
)

print(
    f"Distance to Resistance 50 : "
    f"{vwap_support['distance_to_resistance50_pct']:.2f}%"
)

print(
    f"Distance to Support 50 : "
    f"{vwap_support['distance_to_support50_pct']:.2f}%"
)

print(
    f"Near Resistance 50 : "
    f"{vwap_support['near_resistance50']}"
)

print(
    f"Near Support 50 : "
    f"{vwap_support['near_support50']}"
)

print("\n--- 52 WEEK LEVELS ---")

print(
    f"52W High : "
    f"${vwap_support['52W_High']:.2f}"
)

print(
    f"52W Low : "
    f"${vwap_support['52W_Low']:.2f}"
)

print(
    f"Distance to 52W High : "
    f"{vwap_support['distance_to_52W_high_pct']:.2f}%"
)

print(
    f"Distance to 52W Low : "
    f"{vwap_support['distance_to_52W_low_pct']:.2f}%"
)

print("\n--- BREAK LEVELS ---")

print(
    f"Break Above Resistance 20 : "
    f"{vwap_support['break_above_resistance20']}"
)

print(
    f"Break Below Support 20 : "
    f"{vwap_support['break_below_support20']}"
)

print(
    f"Break Above Resistance 50 : "
    f"{vwap_support['break_above_resistance50']}"
)

print(
    f"Break Below Support 50 : "
    f"{vwap_support['break_below_support50']}"
)

print("\n--- VWAP / LEVEL SCORE ---")

print(
    f"VWAP / Level Score : "
    f"{vwap_support['vwap_level_score']:.0f}/100"
)

print(
    f"VWAP / Level Signal : "
    f"{vwap_support['vwap_level_signal']}"
)


# =========================================================
# MARKET STRUCTURE
# =========================================================

print("\n==============================================")
print("             MARKET STRUCTURE")
print("==============================================")

print("\n--- SWING POINTS ---")

print(
    f"Swing High : "
    f"{market_structure['Swing_High']}"
)

print(
    f"Swing Low  : "
    f"{market_structure['Swing_Low']}"
)

print("\n--- STRUCTURE EVENTS ---")

print(
    f"Higher High : "
    f"{market_structure['Higher_High']}"
)

print(
    f"Higher Low  : "
    f"{market_structure['Higher_Low']}"
)

print(
    f"Lower High  : "
    f"{market_structure['Lower_High']}"
)

print(
    f"Lower Low   : "
    f"{market_structure['Lower_Low']}"
)

print("\n--- SWING LEVELS ---")

print(
    f"Last Swing High : "
    f"${market_structure['Last_Swing_High']:.2f}"
)

print(
    f"Last Swing Low  : "
    f"${market_structure['Last_Swing_Low']:.2f}"
)

print(
    f"Previous Swing High : "
    f"${market_structure['Previous_Swing_High']:.2f}"
)

print(
    f"Previous Swing Low  : "
    f"${market_structure['Previous_Swing_Low']:.2f}"
)

print("\n--- BOS ---")

print(
    f"Bullish BOS : "
    f"{market_structure['Bullish_BOS']}"
)

print(
    f"Bearish BOS : "
    f"{market_structure['Bearish_BOS']}"
)

print(
    f"BOS         : "
    f"{market_structure['BOS']}"
)

print("\n--- CHoCH ---")

print(
    f"Bullish CHoCH : "
    f"{market_structure['Bullish_CHoCH']}"
)

print(
    f"Bearish CHoCH : "
    f"{market_structure['Bearish_CHoCH']}"
)

print(
    f"CHoCH         : "
    f"{market_structure['CHoCH']}"
)

print("\n--- STRUCTURE TREND ---")

print(
    f"Structure Trend : "
    f"{market_structure['Structure_Trend']}"
)

print("\n--- DISTANCE TO SWING LEVELS ---")

print(
    f"Distance to Swing High : "
    f"{market_structure['Distance_to_Swing_High_pct']:.2f}%"
)

print(
    f"Distance to Swing Low : "
    f"{market_structure['Distance_to_Swing_Low_pct']:.2f}%"
)

print("\n--- STRUCTURE SCORE ---")

print(
    f"Structure Score    : "
    f"{market_structure['Structure_Score']:.0f}/100"
)

print(
    f"Structure Strength : "
    f"{market_structure['Structure_Strength']:.0f}/100"
)

print(
    f"Structure Signal   : "
    f"{market_structure['Structure_Signal']}"
)


# =========================================================
# COMPLETE
# =========================================================

print("\n==============================================")
print("              ANALYSIS COMPLETE")
print("==============================================\n")
