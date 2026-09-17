import numpy as np
import pandas as pd
import pytest

from technical.market_structure import calculate_market_structure, get_latest_market_structure_analysis
from tests.conftest import load_bars


def _bars(highs, lows=None, closes=None):
    highs = np.asarray(highs, dtype=float)
    lows = highs - 2 if lows is None else np.asarray(lows, dtype=float)
    closes = (highs + lows) / 2 if closes is None else np.asarray(closes, dtype=float)
    index = pd.date_range("2026-06-01", periods=len(highs), freq="D", tz="UTC")
    return pd.DataFrame({"open": closes, "high": highs, "low": lows, "close": closes, "volume": 100.0}, index=index)


def test_swing_is_confirmed_k_bars_later_with_its_level():
    #          0   1   2   3   4   5   6
    bars = _bars([10, 11, 15, 12, 11, 12, 13])
    result = calculate_market_structure(bars, swing_window=2)
    assert list(result.index[result["Swing_High"]]) == [bars.index[4]]        # peak at bar 2, known at bar 4
    assert result.loc[bars.index[4], "Swing_High_Price"] == 15
    assert result["Last_Swing_High"].iloc[:4].isna().all()
    assert (result["Last_Swing_High"].iloc[4:] == 15).all()


def test_no_look_ahead_on_real_like_data():
    bars = load_bars("bars_5min_rth.csv")
    full = calculate_market_structure(bars)
    for cut in (150, 600, 1111):
        part = calculate_market_structure(bars.iloc[:cut])
        for column in ("Swing_High", "Swing_Low", "Last_Swing_High", "Last_Swing_Low", "Higher_High", "Lower_Low",
                       "Structure_Trend", "Bullish_BOS", "Bearish_BOS", "CHoCH", "Structure_Score"):
            pd.testing.assert_series_equal(full[column].iloc[:cut], part[column], check_names=False, check_dtype=False)


def test_uptrend_gives_bullish_structure_and_positive_score_on_last_bar():
    highs, lows = [], []
    for i in range(12):                       # zig-zag that steps up: every swing higher than the last
        base = 100 + i * 3
        highs += [base + 4, base + 6, base + 3, base + 2]
        lows += [base + 1, base + 3, base, base - 1]
    result = calculate_market_structure(_bars(highs, lows))
    latest = get_latest_market_structure_analysis(result)
    assert latest["Structure_Trend"] == "BULLISH"
    assert latest["Structure_Score"] > 0                   # the old engine was 0 here unless an event fired
    assert result["Higher_High"].sum() >= 5 and result["Lower_Low"].sum() == 0


def test_downtrend_is_mirror_image():
    up_highs, up_lows = [], []
    for i in range(12):
        base = 100 + i * 3
        up_highs += [base + 4, base + 6, base + 3, base + 2]
        up_lows += [base + 1, base + 3, base, base - 1]
    highs = [400 - low for low in up_lows]                 # reflect prices: highs become lows
    lows = [400 - high for high in up_highs]
    latest = get_latest_market_structure_analysis(calculate_market_structure(_bars(highs, lows)))
    assert latest["Structure_Trend"] == "BEARISH" and latest["Structure_Score"] < 0


def test_break_of_structure_and_change_of_character():
    # downtrend swings, then a close above the last confirmed swing high
    highs = [20, 22, 19, 18, 17, 19, 16, 15, 14, 16, 13, 12, 12, 14, 25]
    lows = [h - 2 for h in highs]
    closes = [h - 1 for h in highs]
    result = calculate_market_structure(_bars(highs, lows, closes), swing_window=1)
    assert result["Structure_Trend"].iloc[-2] == "BEARISH"
    assert bool(result["Bullish_BOS"].iloc[-1]) and bool(result["Bullish_CHoCH"].iloc[-1])


def test_score_is_rarely_zero_on_real_like_data():
    result = calculate_market_structure(load_bars("bars_5min_rth.csv"))
    assert (result["Structure_Score"] != 0).mean() > 0.5


def test_speed(benchmark=None):
    import time
    bars = pd.concat([load_bars("bars_5min_rth.csv")] * 10, ignore_index=False)
    bars.index = pd.date_range("2020-01-01", periods=len(bars), freq="5min", tz="UTC")
    started = time.perf_counter()
    calculate_market_structure(bars)
    assert time.perf_counter() - started < 0.5              # 15,600 bars
