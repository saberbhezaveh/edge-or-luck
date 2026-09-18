"""Day-based levels: previous day / week and 52 weeks, read from daily sessions."""
import numpy as np
import pandas as pd
import pytest

from core.config import CONFIG
from technical.daily_levels import add_daily_levels, session_levels, session_ohlc
from technical.sessions import session_keys
from technical.vwap_support import calculate_vwap_support_indicators
from tests.conftest import frame_from_close, rth_index

LEVELS = CONFIG["levels"]
EASTERN = CONFIG["session"]["timezone"]


def intraday_frame(sessions, freq="5min", seed=11, start="2026-06-01"):
    rng = np.random.default_rng(seed)
    index = rth_index(sessions, freq, start=start)
    close = 100 * np.exp(np.cumsum(rng.normal(0.0002, 0.002, len(index))))
    return frame_from_close(index, close)


def daily_from(intraday):
    """The exact daily bars of an intraday frame, stamped at the session close."""
    daily = session_ohlc(intraday)
    daily.index = pd.DatetimeIndex(daily.index, tz="UTC") + pd.Timedelta(hours=20)
    daily["volume"] = 1.0
    return daily


def session_dates(index):
    return pd.Index(session_keys(index))


def by_session(df, column, how):
    return getattr(df[column].groupby(session_dates(df.index)), how)()


# ---------------------------------------------------------------- previous day

def test_previous_day_high_is_the_previous_session_not_the_previous_bar():
    df = intraday_frame(6)
    result = add_daily_levels(df.copy())

    dates = sorted(set(session_dates(df.index)))
    highs = by_session(df, "high", "max")
    lows = by_session(df, "low", "min")

    for previous, current in zip(dates, dates[1:]):
        mask = session_dates(df.index) == current
        assert (result.loc[mask, "Previous_Day_High"] == highs[previous]).all()
        assert (result.loc[mask, "Previous_Day_Low"] == lows[previous]).all()

    # the old implementation was simply high.shift(1)
    assert not result["Previous_Day_High"].equals(df["high"].shift(1))


def test_previous_day_levels_are_flat_inside_a_session():
    result = add_daily_levels(intraday_frame(5).copy())
    for _, group in result.groupby(session_dates(result.index)):
        assert group["Previous_Day_High"].nunique(dropna=False) == 1
        assert group["Previous_Day_Close"].nunique(dropna=False) == 1


def test_first_session_has_no_previous_day():
    result = add_daily_levels(intraday_frame(3).copy())
    first = session_dates(result.index) == sorted(set(session_dates(result.index)))[0]
    assert result.loc[first, "Previous_Day_High"].isna().all()


def test_previous_week_spans_the_configured_number_of_sessions():
    week = int(LEVELS["week_sessions"])
    df = intraday_frame(week + 4)
    result = add_daily_levels(df.copy())

    dates = sorted(set(session_dates(df.index)))
    highs = by_session(df, "high", "max")
    target = dates[week + 2]
    expected = max(highs[day] for day in dates[2 : week + 2])

    mask = session_dates(df.index) == target
    assert result.loc[mask, "Previous_Week_High"].iloc[0] == pytest.approx(expected)


def test_gap_is_measured_from_the_previous_close_to_this_open():
    df = intraday_frame(4)
    result = add_daily_levels(df.copy())
    dates = sorted(set(session_dates(df.index)))

    previous_close = by_session(df, "close", "last")[dates[1]]
    this_open = by_session(df, "open", "first")[dates[2]]
    expected = (this_open - previous_close) / previous_close * 100

    mask = session_dates(df.index) == dates[2]
    assert result.loc[mask, "gap_pct"].iloc[0] == pytest.approx(expected)


# ---------------------------------------------------------------- 52 weeks

def test_52_week_levels_need_daily_bars():
    """A month of 5-minute bars cannot hold a year, so the column stays empty."""
    result = add_daily_levels(intraday_frame(20).copy())
    assert result["52W_High"].isna().all()
    assert result["52W_Low"].isna().all()


def test_52_week_high_is_the_yearly_extreme_of_daily_sessions(daily_bars):
    year = int(LEVELS["year_sessions"])
    levels = session_levels(daily_bars)
    sessions = session_ohlc(daily_bars)

    position = len(sessions) - 1
    window = sessions["high"].iloc[position - year : position]
    assert levels["Prior_52W_High"].iloc[position] == pytest.approx(window.max())

    window_low = sessions["low"].iloc[position - year : position]
    assert levels["Prior_52W_Low"].iloc[position] == pytest.approx(window_low.min())


def test_52_week_high_includes_today_but_only_up_to_the_current_bar():
    year = int(LEVELS["year_sessions"])
    intraday = intraday_frame(year + 20, freq="1h", seed=3, start="2025-01-02")
    daily = daily_from(intraday)

    dates = sorted(set(session_dates(intraday.index)))
    today = np.asarray(session_dates(intraday.index) == dates[-1])
    positions = np.flatnonzero(today)
    spike = positions[len(positions) // 2]
    intraday.iloc[spike, intraday.columns.get_loc("high")] = 10_000.0

    result = add_daily_levels(intraday.copy(), daily=daily)

    assert result["52W_High"].iloc[spike] == 10_000.0
    assert result["52W_High"].iloc[spike - 1] < 10_000.0        # invisible before it prints
    assert (result["52W_High"].to_numpy()[positions[positions >= spike]] == 10_000.0).all()


def test_52_week_level_is_the_same_on_every_timeframe():
    """The point of the fix: one number, whatever chart you are looking at."""
    year = int(LEVELS["year_sessions"])
    intraday = intraday_frame(year + 30, freq="1h", seed=21, start="2025-01-02")
    daily = daily_from(intraday)

    on_intraday = add_daily_levels(intraday.copy(), daily=daily)
    on_daily = add_daily_levels(daily.copy(), daily=daily)

    last_session = sorted(set(session_dates(intraday.index)))[-1]
    intraday_close = on_intraday.iloc[-1]
    daily_row = on_daily[session_dates(on_daily.index) == last_session].iloc[-1]

    for column in ["Previous_Day_High", "Previous_Day_Low", "Previous_Day_Close",
                   "Previous_Week_High", "Previous_Week_Low", "52W_High", "52W_Low"]:
        assert np.isfinite(intraday_close[column]), column
        assert intraday_close[column] == pytest.approx(daily_row[column]), column


# ---------------------------------------------------------------- no look-ahead

def test_levels_do_not_change_when_later_bars_are_removed():
    df = intraday_frame(int(LEVELS["year_sessions"]) + 10, freq="1h", seed=6, start="2025-01-02")
    daily = daily_from(df)

    full = add_daily_levels(df.copy(), daily=daily)
    cut = len(df) - 50
    partial = add_daily_levels(df.iloc[:cut].copy(), daily=daily)

    for column in ["Previous_Day_High", "Previous_Day_Low", "Previous_Day_Close",
                   "Previous_Week_High", "Previous_Week_Low", "Day_High", "Day_Low",
                   "52W_High", "52W_Low", "gap_pct"]:
        pd.testing.assert_series_equal(
            full[column].iloc[:cut], partial[column], check_names=False, check_freq=False
        )


def test_a_daily_frame_holding_future_sessions_changes_nothing():
    """Backtests feed complete daily history; today's own daily bar is never read."""
    df = intraday_frame(40, freq="1h", seed=8, start="2025-01-02")
    daily = daily_from(df)

    honest = add_daily_levels(df.copy(), daily=daily)

    future = daily.copy()
    future.loc[future.index[-1], ["high", "close"]] = 10_000.0     # today, still forming
    extra = future.iloc[[-1]].copy()
    extra.index = extra.index + pd.Timedelta(days=7)               # a session that has not happened
    extra[["high", "low", "close", "open"]] = 99_999.0
    polluted = add_daily_levels(df.copy(), daily=pd.concat([future, extra]))

    for column in ["Previous_Day_High", "Previous_Day_Low", "Previous_Day_Close",
                   "Previous_Week_High", "Previous_Week_Low", "52W_High", "52W_Low"]:
        pd.testing.assert_series_equal(honest[column], polluted[column], check_names=False)


def test_running_session_extremes_never_see_the_future():
    df = intraday_frame(3)
    result = add_daily_levels(df.copy())
    for _, group in result.groupby(session_dates(result.index)):
        expected_high = group["high"].expanding().max()
        expected_low = group["low"].expanding().min()
        pd.testing.assert_series_equal(group["Day_High"], expected_high, check_names=False)
        pd.testing.assert_series_equal(group["Day_Low"], expected_low, check_names=False)


# ---------------------------------------------------------------- wiring

def test_the_vwap_engine_uses_the_daily_levels(five_min_bars, daily_bars):
    result = calculate_vwap_support_indicators(five_min_bars, daily=daily_bars)

    for column in ["Previous_Day_High", "Previous_Day_Low", "Previous_Day_Close",
                   "Previous_Week_High", "Previous_Week_Low", "52W_High", "52W_Low",
                   "Day_High", "Day_Low", "gap_pct"]:
        assert column in result.columns

    for period in LEVELS["rolling_periods"]:
        period = int(period)
        assert f"Resistance_{period}" in result.columns
        assert f"near_support{period}" in result.columns
        assert f"distance_to_resistance{period}_pct" in result.columns


def test_rolling_support_resistance_still_uses_this_timeframe(five_min_bars):
    result = calculate_vwap_support_indicators(five_min_bars)
    expected = five_min_bars["high"].rolling(20).max().shift(1)
    pd.testing.assert_series_equal(result["Resistance_20"], expected, check_names=False)


def test_proximity_threshold_comes_from_config(five_min_bars):
    result = calculate_vwap_support_indicators(five_min_bars)
    near = float(LEVELS["near_level_pct"])
    flagged = result["near_resistance20"]
    distance = result["distance_to_resistance20_pct"]
    assert (distance[flagged].abs() <= near).all()
    assert (distance[~flagged].dropna().abs() > near).all()
