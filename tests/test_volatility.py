"""Volatility engine: timeframe-aware annualisation, overnight handling, regime."""
import numpy as np
import pandas as pd
import pytest

from core.config import CONFIG
from technical.volatility import (
    annualization_factor,
    bar_returns,
    bars_per_year,
    calculate_volatility_indicators,
    infer_timeframe,
    percentile_lookback,
)

from tests.conftest import frame_from_close, rth_index

VOLATILITY = CONFIG["volatility"]


# ---------------------------------------------------------------- helpers

def alternating_close(n, step, start=100.0):
    """Prices whose log returns alternate +step / -step exactly."""
    returns = np.where(np.arange(n - 1) % 2 == 0, step, -step)
    return start * np.exp(np.r_[0.0, np.cumsum(returns)])


# ---------------------------------------------------------------- annualisation

def test_bars_per_year_matches_the_trading_calendar():
    # 6.5h RTH: 390 one-minute bars, 78 five-minute, 26 fifteen-minute,
    # 7 session-anchored hours, 2 four-hour blocks, 1 day.
    assert bars_per_year("1D") == 252
    assert bars_per_year("5Min") == 78 * 252
    assert bars_per_year("1Min") == 390 * 252
    assert bars_per_year("1H") == 7 * 252
    assert bars_per_year("4H") == 2 * 252


def test_annualization_factor_is_not_sqrt_252_for_intraday():
    assert annualization_factor("1D") == pytest.approx(np.sqrt(252))
    assert annualization_factor("5Min") == pytest.approx(np.sqrt(252) * np.sqrt(78))
    # the old code was wrong by this much on 5-minute bars
    assert annualization_factor("5Min") / annualization_factor("1D") == pytest.approx(np.sqrt(78))


def test_unknown_timeframe_is_refused():
    with pytest.raises(ValueError, match="unknown timeframe"):
        bars_per_year("3Min")
    with pytest.raises(ValueError, match="unknown timeframe"):
        calculate_volatility_indicators(frame_from_close(rth_index(2, "5min"), 100.0), timeframe="3Min")


# ---------------------------------------------------------------- timeframe detection

@pytest.mark.parametrize("freq,expected", [("5min", "5Min"), ("15min", "15Min"), ("1h", "1H")])
def test_infer_timeframe_from_intraday_index(freq, expected):
    assert infer_timeframe(rth_index(5, freq)) == expected


def test_infer_timeframe_daily(daily_bars):
    assert infer_timeframe(daily_bars.index) == "1D"


def test_infer_timeframe_on_the_committed_fixtures(hourly_bars, five_min_bars):
    assert infer_timeframe(hourly_bars.index) == "1H"
    assert infer_timeframe(five_min_bars.index) == "5Min"


def test_explicit_timeframe_wins_over_the_index():
    index = rth_index(3, "5min")
    df = frame_from_close(index, alternating_close(len(index), 0.001))
    result = calculate_volatility_indicators(df, timeframe="15Min")
    assert result["HV_timeframe"].iloc[-1] == "15Min"
    assert result["HV_bars_per_year"].iloc[-1] == bars_per_year("15Min")


# ---------------------------------------------------------------- the number itself

def test_historical_volatility_equals_the_hand_computed_value():
    """One session of 5-minute bars whose log returns alternate +/- 0.001.

    Over any 20-bar window the sample standard deviation (ddof=1) is
    0.001 * sqrt(20/19), so HV20 is that times sqrt(78 * 252), in percent.
    """
    index = rth_index(1, "5min")
    assert len(index) == 78
    df = frame_from_close(index, alternating_close(len(index), 0.001))

    result = calculate_volatility_indicators(df, timeframe="5Min")

    expected = 0.001 * np.sqrt(20 / 19) * np.sqrt(78 * 252) * 100
    assert result["HistoricalVolatility20"].iloc[-1] == pytest.approx(expected, rel=1e-9)
    assert result["HistoricalVolatility20"].iloc[:20].isna().all()


def test_same_process_gives_the_same_annual_volatility_on_5min_and_daily():
    """The whole point of the fix: HV is comparable across timeframes."""
    rng = np.random.default_rng(7)
    sessions, per_session = 120, 78
    index = rth_index(sessions, "5min")
    per_bar = 0.25 / np.sqrt(78 * 252)                       # 25% annualised, by construction
    close = 100 * np.exp(np.cumsum(rng.normal(0.0, per_bar, len(index))))

    intraday = calculate_volatility_indicators(frame_from_close(index, close), timeframe="5Min")

    daily_close = pd.Series(close, index=index).groupby(pd.Index(index.date)).last()
    daily_index = pd.DatetimeIndex(daily_close.index, tz="UTC") + pd.Timedelta(hours=20)
    daily = calculate_volatility_indicators(
        frame_from_close(daily_index, daily_close.to_numpy()), timeframe="1D"
    )

    hv_intraday = intraday["HistoricalVolatility30"].dropna().mean()
    hv_daily = daily["HistoricalVolatility30"].dropna().mean()

    assert hv_intraday == pytest.approx(25.0, abs=4.0)
    assert hv_daily == pytest.approx(25.0, abs=8.0)          # far fewer observations
    assert abs(hv_intraday - hv_daily) / hv_daily < 0.35


def test_old_sqrt_252_scaling_would_have_been_far_too_low():
    index = rth_index(10, "5min")
    df = frame_from_close(index, alternating_close(len(index), 0.001))
    result = calculate_volatility_indicators(df, timeframe="5Min")
    old_style = bar_returns(df, "5Min").rolling(20).std().iloc[-1] * np.sqrt(252) * 100
    assert result["HistoricalVolatility20"].iloc[-1] > old_style * 8


# ---------------------------------------------------------------- overnight gap

def test_overnight_return_is_excluded_intraday():
    index = rth_index(4, "5min")
    assert VOLATILITY["exclude_overnight_return"] is True
    returns = bar_returns(frame_from_close(index, alternating_close(len(index), 0.001)), "5Min")
    session_opens = pd.Index(index.tz_convert(CONFIG["session"]["timezone"]).time)
    first_bars = returns[session_opens == session_opens[0]]
    assert first_bars.isna().all()
    assert returns.notna().sum() == len(index) - 4          # one dropped per session


def test_a_huge_overnight_gap_does_not_move_intraday_volatility():
    index = rth_index(4, "5min")
    close = alternating_close(len(index), 0.001)
    clean = calculate_volatility_indicators(frame_from_close(index, close), timeframe="5Min")

    gapped = close.copy()
    third_session_start = 2 * 78
    gapped[third_session_start:] *= 1.12                    # +12% gap overnight
    shocked = calculate_volatility_indicators(frame_from_close(index, gapped), timeframe="5Min")

    pd.testing.assert_series_equal(
        clean["HistoricalVolatility20"], shocked["HistoricalVolatility20"], check_names=False
    )


def test_daily_bars_keep_every_return():
    index = rth_index(30, "1D")
    df = frame_from_close(index, alternating_close(len(index), 0.01))
    assert bar_returns(df, "1D").notna().sum() == len(index) - 1


# ---------------------------------------------------------------- percentile / regime

def test_percentile_lookback_is_sessions_capped_by_bars():
    assert percentile_lookback("1D") == VOLATILITY["percentile_sessions"]
    assert percentile_lookback("4H") == VOLATILITY["percentile_sessions"] * 2
    assert percentile_lookback("1Min") == VOLATILITY["percentile_max_bars"]
    assert percentile_lookback("5Min") == VOLATILITY["percentile_max_bars"]


def test_regime_follows_the_configured_thresholds(five_min_bars):
    result = calculate_volatility_indicators(five_min_bars, timeframe="5Min")
    thresholds = VOLATILITY["regime_thresholds"]
    percentile = result["volatility_percentile"]
    regime = result["volatility_regime"]

    assert set(regime.unique()) <= {"UNKNOWN", "LOW", "NORMAL", "HIGH", "EXTREME"}
    assert (regime[percentile.isna()] == "UNKNOWN").all()
    assert (percentile[regime == "LOW"] < thresholds["low"]).all()
    assert (percentile[regime == "EXTREME"] > thresholds["extreme"]).all()
    assert percentile.dropna().between(0, 100).all()


def test_score_stays_inside_the_scale(five_min_bars):
    result = calculate_volatility_indicators(five_min_bars, timeframe="5Min")
    assert result["volatility_score"].between(-100, 100).all()


# ---------------------------------------------------------------- no look-ahead

def test_no_look_ahead(five_min_bars):
    """Values at bar t must not change when later bars are removed."""
    full = calculate_volatility_indicators(five_min_bars, timeframe="5Min")
    cut = len(five_min_bars) - 40
    partial = calculate_volatility_indicators(five_min_bars.iloc[:cut], timeframe="5Min")

    columns = [
        "ATR14", "BB_middle", "BB_width", "BB_percent_b",
        "HistoricalVolatility10", "HistoricalVolatility20", "HistoricalVolatility30",
        "volatility_percentile", "volatility_regime", "volatility_rising", "volatility_score",
    ]
    for column in columns:
        pd.testing.assert_series_equal(
            full[column].iloc[:cut], partial[column], check_names=False, check_freq=False
        )


# ---------------------------------------------------------------- Bollinger Bands

def reference_bollinger(closes, period, deviations):
    """Bollinger's definition: the population standard deviation of the window."""
    middle, upper, lower = [], [], []
    for position in range(len(closes)):
        if position + 1 < period:
            middle.append(np.nan); upper.append(np.nan); lower.append(np.nan)
            continue
        window = np.asarray(closes[position + 1 - period : position + 1], dtype=float)
        mean = window.mean()
        spread = np.sqrt(((window - mean) ** 2).mean())        # ddof = 0
        middle.append(mean)
        upper.append(mean + deviations * spread)
        lower.append(mean - deviations * spread)
    return np.array(middle), np.array(upper), np.array(lower)


def test_bollinger_bands_match_the_definition(five_min_bars):
    period = int(VOLATILITY["bb_period"])
    deviations = float(VOLATILITY["bb_std"])
    result = calculate_volatility_indicators(five_min_bars, timeframe="5Min")

    middle, upper, lower = reference_bollinger(five_min_bars["close"].tolist(), period, deviations)
    np.testing.assert_allclose(result["BB_middle"].to_numpy(), middle, rtol=1e-12)
    np.testing.assert_allclose(result["BB_upper"].to_numpy(), upper, rtol=1e-12)
    np.testing.assert_allclose(result["BB_lower"].to_numpy(), lower, rtol=1e-12)


def test_bollinger_uses_the_population_deviation_not_the_sample_one(five_min_bars):
    """pandas defaults to ddof=1, which made the bands ~2.6% too wide at 20 periods."""
    period = int(VOLATILITY["bb_period"])
    result = calculate_volatility_indicators(five_min_bars, timeframe="5Min")

    sample = five_min_bars["close"].rolling(period).std(ddof=1)
    population = five_min_bars["close"].rolling(period).std(ddof=0)
    width = (result["BB_upper"] - result["BB_middle"]) / float(VOLATILITY["bb_std"])

    pd.testing.assert_series_equal(width, population, check_names=False)
    assert not np.allclose(width.dropna(), sample.dropna())
    assert (sample / population).dropna().round(6).eq(round(np.sqrt(period / (period - 1)), 6)).all()


def test_percent_b_is_zero_at_the_lower_band_and_one_at_the_upper(five_min_bars):
    result = calculate_volatility_indicators(five_min_bars, timeframe="5Min")
    at_lower = (result["close"] - result["BB_lower"]) / (result["BB_upper"] - result["BB_lower"])
    pd.testing.assert_series_equal(result["BB_percent_b"], at_lower, check_names=False)


def test_band_width_is_the_span_as_a_share_of_the_middle(five_min_bars):
    result = calculate_volatility_indicators(five_min_bars, timeframe="5Min")
    expected = (result["BB_upper"] - result["BB_lower"]) / result["BB_middle"] * 100
    pd.testing.assert_series_equal(result["BB_width"], expected, check_names=False)
