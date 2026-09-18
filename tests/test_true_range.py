"""One true range, one ATR, shared by every engine that needs them."""
from unittest.mock import patch

import numpy as np
import pandas as pd
import pytest

import technical.true_range as true_range_module
from analysis.mtf_technical import analyze_timeframe
from core.config import CONFIG
from technical.momentum import calculate_momentum_indicators
from technical.true_range import (
    TRUE_RANGE,
    average_true_range,
    ensure_true_range,
    true_range,
    wilder_average,
)
from technical.volatility import calculate_volatility_indicators

MOMENTUM = CONFIG["momentum"]
VOLATILITY = CONFIG["volatility"]


def reference_true_range(df):
    """Wilder's definition, written out bar by bar."""
    values = []
    for position in range(len(df)):
        high = df["high"].iloc[position]
        low = df["low"].iloc[position]
        if position == 0:
            values.append(high - low)
            continue
        previous_close = df["close"].iloc[position - 1]
        values.append(max(high - low, abs(high - previous_close), abs(low - previous_close)))
    return pd.Series(values, index=df.index)


def reference_wilder(series, period):
    """Wilder's smoothing written as a plain loop: SMA seed, then avg += (x-avg)/n.

    Undefined until `period` observations exist; a gap afterwards holds the last
    average, which is what an unadjusted EWM does.
    """
    values = []
    seed = []
    average = None
    for value in series:
        if pd.isna(value):
            values.append(np.nan if average is None else average)
            continue
        if average is None:
            seed.append(value)
            if len(seed) < period:
                values.append(np.nan)
                continue
            average = sum(seed) / period
        else:
            average += (value - average) / period
        values.append(average)
    return pd.Series(values, index=series.index)


# ---------------------------------------------------------------- the maths

def test_true_range_matches_a_bar_by_bar_reference(five_min_bars):
    pd.testing.assert_series_equal(
        true_range(five_min_bars), reference_true_range(five_min_bars), check_names=False
    )


def test_true_range_is_the_bar_span_when_there_is_no_gap():
    frame = pd.DataFrame(
        {"open": [10.0, 10.5], "high": [11.0, 11.0], "low": [10.0, 10.2], "close": [10.5, 10.8]},
        index=pd.date_range("2026-06-01", periods=2, freq="D", tz="UTC"),
    )
    assert true_range(frame).iloc[1] == pytest.approx(0.8)      # 11.0 - 10.2, no gap


def test_true_range_uses_the_gap_when_the_bar_opens_away():
    frame = pd.DataFrame(
        {"open": [10.0, 20.0], "high": [11.0, 21.0], "low": [10.0, 20.5], "close": [10.5, 20.8]},
        index=pd.date_range("2026-06-01", periods=2, freq="D", tz="UTC"),
    )
    assert true_range(frame).iloc[1] == pytest.approx(10.5)     # 21.0 - 10.5, the gap wins


def test_wilder_average_matches_the_recurrence(five_min_bars):
    series = true_range(five_min_bars)
    pd.testing.assert_series_equal(
        wilder_average(series, 14), reference_wilder(series, 14), check_names=False
    )


def test_atr_matches_the_reference(five_min_bars):
    result = calculate_volatility_indicators(five_min_bars, timeframe="5Min")
    expected = reference_wilder(reference_true_range(five_min_bars), 14)
    pd.testing.assert_series_equal(result["ATR14"], expected, check_names=False)


# ---------------------------------------------------------------- computed once

def test_the_whole_pipeline_computes_true_range_once(five_min_bars, daily_bars):
    original = true_range_module.true_range
    calls = []

    def counted(frame):
        calls.append(len(frame))
        return original(frame)

    with patch.object(true_range_module, "true_range", counted):
        analyze_timeframe(five_min_bars, "5Min", daily=daily_bars)

    assert len(calls) == 1


def test_a_cached_column_is_reused(five_min_bars):
    df = five_min_bars.copy()
    marker = pd.Series(-1.0, index=df.index)
    df[TRUE_RANGE] = marker

    with patch.object(true_range_module, "true_range", side_effect=AssertionError("recomputed")):
        pd.testing.assert_series_equal(ensure_true_range(df), marker, check_names=False)
        # ATR is derived from the cached column, not from the bars
        assert (average_true_range(df, 14).dropna() == -1.0).all()

    df["ATR14"] = 7.0
    assert (average_true_range(df, 14) == 7.0).all()          # an existing ATR is left alone


def test_momentum_and_volatility_agree_on_atr(five_min_bars):
    """ADX divides by the same ATR the trade plan sizes stops with."""
    after_momentum = calculate_momentum_indicators(five_min_bars)
    assert TRUE_RANGE in after_momentum.columns
    assert "ATR14" in after_momentum.columns

    after_volatility = calculate_volatility_indicators(after_momentum, timeframe="5Min")
    pd.testing.assert_series_equal(
        after_momentum["ATR14"], after_volatility["ATR14"], check_names=False
    )

    standalone = calculate_volatility_indicators(five_min_bars, timeframe="5Min")
    pd.testing.assert_series_equal(
        standalone["ATR14"], after_volatility["ATR14"], check_names=False
    )


def test_each_engine_still_works_on_its_own(five_min_bars):
    momentum = calculate_momentum_indicators(five_min_bars)
    volatility = calculate_volatility_indicators(five_min_bars, timeframe="5Min")
    assert momentum["ADX"].dropna().between(0, 100).all()
    assert volatility["ATR14"].dropna().gt(0).all()


def test_the_engines_do_not_write_into_the_caller_s_frame(five_min_bars):
    before = list(five_min_bars.columns)
    calculate_momentum_indicators(five_min_bars)
    calculate_volatility_indicators(five_min_bars, timeframe="5Min")
    assert list(five_min_bars.columns) == before


# ---------------------------------------------------------------- ADX

def test_adx_matches_a_reference_implementation(five_min_bars):
    period = int(MOMENTUM["adx_period"])
    df = five_min_bars

    atr = reference_wilder(reference_true_range(df), period)
    up = df["high"] - df["high"].shift(1)
    down = df["low"].shift(1) - df["low"]
    plus = pd.Series(np.where((up > down) & (up > 0), up, 0.0), index=df.index)
    minus = pd.Series(np.where((down > up) & (down > 0), down, 0.0), index=df.index)
    plus_di = 100 * reference_wilder(plus, period) / atr.replace(0, np.nan)
    minus_di = 100 * reference_wilder(minus, period) / atr.replace(0, np.nan)
    dx = 100 * (plus_di - minus_di).abs() / (plus_di + minus_di).replace(0, np.nan)

    result = calculate_momentum_indicators(df)
    pd.testing.assert_series_equal(result["ADX"], reference_wilder(dx, period), check_names=False)
    pd.testing.assert_series_equal(result["Plus_DI"], plus_di, check_names=False)


def test_adx_period_comes_from_config(five_min_bars, monkeypatch):
    assert int(MOMENTUM["adx_period"]) == 14
    result = calculate_momentum_indicators(five_min_bars)
    assert "ATR14" in result.columns
