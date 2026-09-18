"""Every momentum indicator against an independent implementation of its definition."""
import numpy as np
import pandas as pd
import pytest

from core.config import CONFIG
from technical.momentum import (
    calculate_momentum_indicators,
    directional_movement,
    moving_average_convergence_divergence,
    relative_strength_index,
    stochastic,
    williams_percent_r,
)
from tests.conftest import frame_from_close, rth_index

MOMENTUM = CONFIG["momentum"]

# Wilder's own worked RSI example, as reproduced by StockCharts.
WILDER_CLOSES = [
    44.3389, 44.0902, 44.1497, 43.6124, 44.3278, 44.8264, 45.0955, 45.4245, 45.8433, 46.0826,
    45.8931, 46.0328, 45.6140, 46.2820, 46.2820, 46.0033, 46.0328, 46.4116, 46.2222, 45.6439,
    46.2122, 46.2521, 45.7137, 46.4515, 45.7874, 45.3548, 44.0288, 44.1783, 44.2181, 44.5672,
    43.4205, 42.6628, 43.1314,
]
WILDER_RSI14 = [
    70.53, 66.32, 66.55, 69.41, 66.36, 57.97, 62.93, 63.26, 56.06, 62.38,
    54.71, 50.42, 39.99, 41.46, 41.87, 45.46, 37.30, 33.08, 37.77,
]


# ---------------------------------------------------------------- references

def reference_rsi(closes, period):
    """RSI straight from the definition: Wilder-smoothed average gain / average loss."""
    gains, losses = [], []
    for previous, current in zip(closes, closes[1:]):
        change = current - previous
        gains.append(max(change, 0.0))
        losses.append(max(-change, 0.0))

    out = [np.nan] * len(closes)
    average_gain = sum(gains[:period]) / period
    average_loss = sum(losses[:period]) / period
    for position in range(period, len(closes)):
        if position > period:
            average_gain += (gains[position - 1] - average_gain) / period
            average_loss += (losses[position - 1] - average_loss) / period
        if average_loss == 0:
            out[position] = 50.0 if average_gain == 0 else 100.0
        else:
            out[position] = 100 - 100 / (1 + average_gain / average_loss)
    return pd.Series(out)


def reference_ema(values, span):
    """Unadjusted EMA: alpha = 2 / (span + 1), seeded from the first value."""
    alpha = 2 / (span + 1)
    out, average = [], None
    for value in values:
        average = value if average is None else alpha * value + (1 - alpha) * average
        out.append(average)
    return np.array(out)


# ---------------------------------------------------------------- RSI

def test_rsi_reproduces_wilders_published_example():
    rsi = relative_strength_index(pd.Series(WILDER_CLOSES), 14)
    assert int(rsi.notna().idxmax()) == 14              # 14 changes need 15 closes
    computed = rsi.dropna().to_numpy()
    assert np.max(np.abs(computed - np.array(WILDER_RSI14))) < 0.05


def test_rsi_matches_the_definition_on_real_shaped_bars(five_min_bars):
    closes = five_min_bars["close"].tolist()
    expected = reference_rsi(closes, 14)
    computed = relative_strength_index(five_min_bars["close"], 14).reset_index(drop=True)
    pd.testing.assert_series_equal(computed, expected, check_names=False, rtol=1e-9)


def test_rsi_is_100_in_an_unbroken_uptrend():
    """The old code divided by a zero average loss and returned NaN here, which
    the momentum score then read as 'RSI not above 50' -- a bearish vote."""
    rising = pd.Series(100 + np.arange(40) * 0.5)
    assert relative_strength_index(rising, 14).iloc[-1] == 100.0


def test_rsi_is_zero_in_an_unbroken_downtrend():
    falling = pd.Series(100 - np.arange(40) * 0.5)
    assert relative_strength_index(falling, 14).iloc[-1] == 0.0


def test_rsi_is_50_on_a_flat_tape():
    flat = pd.Series([100.0] * 40)
    assert relative_strength_index(flat, 14).iloc[-1] == 50.0


def test_rsi_stays_in_range(five_min_bars):
    for period in MOMENTUM["rsi_periods"]:
        values = relative_strength_index(five_min_bars["close"], int(period)).dropna()
        assert values.between(0, 100).all()


def test_rsi_is_undefined_before_its_window_fills():
    closes = pd.Series(np.linspace(100, 110, 30))
    rsi = relative_strength_index(closes, 14)
    assert rsi.iloc[:14].isna().all()
    assert rsi.iloc[14:].notna().all()


# ---------------------------------------------------------------- MACD

def test_macd_matches_an_ema_reference(five_min_bars):
    closes = five_min_bars["close"].to_numpy()
    expected = reference_ema(closes, 12) - reference_ema(closes, 26)
    macd, signal, histogram = moving_average_convergence_divergence(
        five_min_bars["close"], 12, 26, 9
    )
    assert np.max(np.abs(macd.to_numpy() - expected)) < 1e-10
    assert np.max(np.abs(signal.to_numpy() - reference_ema(expected, 9))) < 1e-10
    pd.testing.assert_series_equal(histogram, macd - signal, check_names=False)


def test_macd_crosses_fire_exactly_on_the_flip(five_min_bars):
    result = calculate_momentum_indicators(five_min_bars)
    above = result["MACD"] > result["MACD_signal"]
    expected_up = above & ~above.shift(1, fill_value=False)
    pd.testing.assert_series_equal(result["MACD_cross_up"], expected_up, check_names=False)
    assert not (result["MACD_cross_up"] & result["MACD_cross_down"]).any()


# ---------------------------------------------------------------- stochastic / Williams

def test_stochastic_is_where_the_close_sits_in_the_range():
    index = rth_index(2, "5min")
    close = pd.Series(np.r_[np.linspace(100, 120, 78), np.linspace(120, 100, len(index) - 78)])
    df = frame_from_close(index, close)
    percent_k, percent_d = stochastic(df, 14, 3)

    lowest = df["low"].rolling(14).min()
    highest = df["high"].rolling(14).max()
    expected = (df["close"] - lowest) / (highest - lowest) * 100
    pd.testing.assert_series_equal(percent_k, expected, check_names=False)
    pd.testing.assert_series_equal(percent_d, percent_k.rolling(3).mean(), check_names=False)
    assert percent_k.dropna().between(0, 100).all()


def test_williams_r_is_the_stochastic_shifted_to_minus_100_to_zero(five_min_bars):
    percent_k, _ = stochastic(five_min_bars, 14, 3)
    williams = williams_percent_r(five_min_bars, 14)
    pd.testing.assert_series_equal(williams, percent_k - 100, check_names=False)
    assert williams.dropna().between(-100, 0).all()


# ---------------------------------------------------------------- ROC

def test_rate_of_change_is_the_percentage_move_over_n_bars(five_min_bars):
    result = calculate_momentum_indicators(five_min_bars)
    for period in MOMENTUM["roc_periods"]:
        period = int(period)
        closes = five_min_bars["close"]
        expected = (closes / closes.shift(period) - 1) * 100
        pd.testing.assert_series_equal(result[f"ROC{period}"], expected, check_names=False)


# ---------------------------------------------------------------- ADX

def test_directional_indicators_stay_in_range(five_min_bars):
    plus_di, minus_di, adx = directional_movement(five_min_bars.copy(), 14)
    assert plus_di.dropna().between(0, 100).all()
    assert minus_di.dropna().between(0, 100).all()
    assert adx.dropna().between(0, 100).all()


def test_adx_is_high_in_a_clean_trend_and_low_in_a_chop():
    index = rth_index(3, "5min")
    trending = frame_from_close(index, 100 + np.arange(len(index)) * 0.05)
    chopping = frame_from_close(index, 100 + np.tile([0.0, 0.5], len(index) // 2)[: len(index)])

    _, _, trending_adx = directional_movement(trending, 14)
    _, _, chopping_adx = directional_movement(chopping, 14)
    assert trending_adx.iloc[-1] > 50
    assert chopping_adx.iloc[-1] < 30


# ---------------------------------------------------------------- score

def test_momentum_score_stays_inside_the_scale(five_min_bars):
    result = calculate_momentum_indicators(five_min_bars)
    assert result["momentum_score"].between(-100, 100).all()
    assert set(result["momentum"].unique()) <= {"BULLISH", "BEARISH", "NEUTRAL"}


def test_momentum_score_adds_up_to_the_configured_points():
    points = MOMENTUM["score_points"]
    assert sum(abs(int(value)) for value in points.values()) == 100


def test_the_classification_uses_the_configured_threshold(five_min_bars):
    result = calculate_momentum_indicators(five_min_bars)
    threshold = float(MOMENTUM["signal_threshold"])
    assert (result.loc[result["momentum"] == "BULLISH", "momentum_score"] >= threshold).all()
    assert (result.loc[result["momentum"] == "BEARISH", "momentum_score"] <= -threshold).all()
