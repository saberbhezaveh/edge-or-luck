"""Moving averages against references, and a trend score that can argue both ways."""
import numpy as np
import pandas as pd
import pytest

from core.config import CONFIG
from technical.trend import (
    EMA_PERIODS,
    SMA_PERIODS,
    calculate_trend_indicators,
    exponential_moving_average,
    simple_moving_average,
)
from tests.conftest import frame_from_close, rth_index

TREND = CONFIG["trend"]
SLOWEST = max(EMA_PERIODS + SMA_PERIODS)


def reference_ema(values, span):
    """Unadjusted EMA written out: alpha = 2 / (span + 1)."""
    alpha = 2 / (span + 1)
    out, average = [], None
    for value in values:
        average = value if average is None else alpha * value + (1 - alpha) * average
        out.append(average)
    return np.array(out)


def reference_sma(values, period):
    return np.array([
        np.nan if position + 1 < period else float(np.mean(values[position + 1 - period : position + 1]))
        for position in range(len(values))
    ])


def long_frame(closes):
    index = pd.date_range("2024-01-01", periods=len(closes), freq="D", tz="UTC")
    return frame_from_close(index, closes)


# ---------------------------------------------------------------- the averages

@pytest.mark.parametrize("period", EMA_PERIODS)
def test_ema_matches_the_recurrence(five_min_bars, period):
    computed = exponential_moving_average(five_min_bars["close"], period)
    expected = reference_ema(five_min_bars["close"].to_numpy(), period)
    assert computed.iloc[: period - 1].isna().all()
    assert np.max(np.abs(computed.to_numpy()[period - 1 :] - expected[period - 1 :])) < 1e-10


@pytest.mark.parametrize("period", SMA_PERIODS)
def test_sma_matches_a_plain_window_average(five_min_bars, period):
    computed = simple_moving_average(five_min_bars["close"], period)
    expected = reference_sma(five_min_bars["close"].to_numpy(), period)
    np.testing.assert_allclose(computed.to_numpy(), expected, rtol=1e-12)


def test_a_slow_average_is_undefined_on_a_short_frame():
    """EMA200 used to report a value on the third bar, and the trend
    classification that reads it was then built on nothing."""
    short = long_frame(100 + np.arange(30) * 0.1)
    result = calculate_trend_indicators(short)
    assert result["EMA200"].isna().all()
    assert result["SMA200"].isna().all()
    assert (result["trend"] == "NEUTRAL").all()
    assert result["trend_strength"].isna().all()


# ---------------------------------------------------------------- the score

def test_a_clean_uptrend_scores_plus_100():
    result = calculate_trend_indicators(long_frame(100 * np.exp(np.arange(400) * 0.002)))
    assert result["trend"].iloc[-1] == "BULLISH"
    assert result["trend_strength"].iloc[-1] == 100.0


def test_a_clean_downtrend_scores_minus_100():
    """The old score ran 0..100, so this case scored 0: the trend engine could
    never argue for a short, at any strength."""
    result = calculate_trend_indicators(long_frame(100 * np.exp(-np.arange(400) * 0.002)))
    assert result["trend"].iloc[-1] == "BEARISH"
    assert result["trend_strength"].iloc[-1] == -100.0


def test_the_score_is_symmetric_under_reflection():
    rising = 100 * np.exp(np.cumsum(np.random.default_rng(3).normal(0.0005, 0.004, 500)))
    mirrored = 2 * rising[0] - rising            # every move flipped, prices stay positive

    up = calculate_trend_indicators(long_frame(rising))["trend_strength"]
    down = calculate_trend_indicators(long_frame(mirrored))["trend_strength"]

    defined = up.notna() & down.notna()
    pd.testing.assert_series_equal(up[defined], -down[defined], check_names=False)


def test_the_score_stays_inside_the_scale(five_min_bars):
    result = calculate_trend_indicators(five_min_bars)
    assert result["trend_strength"].dropna().between(-100, 100).all()


def test_the_score_is_built_from_the_configured_points(five_min_bars):
    points = TREND["strength_points"]
    total = (
        int(points["close_above_ema"])
        + int(points["ema_stack"]) * len(TREND["stack"])
        + int(points["slope"]) * len(TREND["slope_periods"])
    )
    assert total == 100

    result = calculate_trend_indicators(five_min_bars)
    step = 2 * min(int(points["close_above_ema"]), int(points["ema_stack"]), int(points["slope"]))
    remainders = result["trend_strength"].dropna() % step
    assert (remainders == 0).all()


# ---------------------------------------------------------------- crosses

def test_a_golden_cross_fires_once_at_the_turn():
    fast, slow = int(TREND["fast_cross"][0]), int(TREND["fast_cross"][1])
    down = 100 * np.exp(-np.arange(300) * 0.003)
    up = down[-1] * np.exp(np.arange(300) * 0.003)
    result = calculate_trend_indicators(long_frame(np.r_[down, up]))

    golden = result[f"GoldenCross_{fast}_{slow}"]
    death = result[f"DeathCross_{fast}_{slow}"]
    assert golden.sum() == 1
    assert not (golden & death).any()

    turn = int(np.flatnonzero(golden.to_numpy())[0])
    assert not result[f"EMA{fast}_above_EMA{slow}"].iloc[turn - 1]
    assert result[f"EMA{fast}_above_EMA{slow}"].iloc[turn]


def test_no_cross_is_reported_while_the_averages_are_undefined():
    fast, slow = int(TREND["slow_cross"][0]), int(TREND["slow_cross"][1])
    result = calculate_trend_indicators(long_frame(100 + np.arange(400) * 0.05))
    undefined = result[f"EMA{slow}"].isna()
    assert not result.loc[undefined, f"EMA{fast}_cross_EMA{slow}"].any()


# ---------------------------------------------------------------- no look-ahead

def test_no_look_ahead(five_min_bars):
    full = calculate_trend_indicators(five_min_bars)
    cut = len(five_min_bars) - 60
    partial = calculate_trend_indicators(five_min_bars.iloc[:cut])
    for column in ["EMA20", "SMA50", "EMA20_slope", "trend", "trend_strength",
                   "price_vs_EMA20_pct", "EMA20_above_EMA50"]:
        pd.testing.assert_series_equal(
            full[column].iloc[:cut], partial[column], check_names=False, check_freq=False
        )
