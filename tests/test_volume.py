"""Relative volume against the time of day, plus the rest of the volume engine."""
import numpy as np
import pandas as pd
import pytest

from core.config import CONFIG
from technical.sessions import session_keys
from technical.volume import calculate_volume_indicators, money_flow_index
from technical.volume_profile import (
    ALL_DAY,
    cumulative_volume_baseline,
    relative_volume,
    session_slots,
    volume_baseline,
)
from tests.conftest import frame_from_close, rth_index

VOLUME = CONFIG["volume"]
EASTERN = CONFIG["session"]["timezone"]

# A J-shaped session: loud open, quiet midday, very loud close.
PROFILE = np.array([3.4, 1.9, 1.4, 1.1, 0.9, 0.8, 1.1, 1.6, 4.1, 8.6])


def shaped_frame(sessions, day_factors=None, freq="5min"):
    """Volume = (day factor) x (time-of-day profile), so RVOL has a known answer."""
    index = rth_index(sessions, freq, start="2025-01-02")
    per_session = len(index) // sessions
    profile = np.resize(PROFILE, per_session)
    factors = np.ones(sessions) if day_factors is None else np.asarray(day_factors, dtype=float)

    df = frame_from_close(index, 100 + np.arange(len(index)) * 0.01)
    df["volume"] = (np.repeat(factors, per_session) * np.tile(profile, sessions)) * 1_000_000
    return df, per_session


def slot_of(index):
    return pd.Index(index.tz_convert(EASTERN).time)


# ---------------------------------------------------------------- slots

def test_intraday_slots_are_the_session_clock_times():
    index = rth_index(3, "1h")
    slots = session_slots(index)
    assert set(slots) == set(index.tz_convert(EASTERN).time)
    assert len(set(slots)) == 7                      # 09:30 .. 15:30


def test_a_frame_with_one_bar_per_session_has_a_single_slot(daily_bars):
    assert set(session_slots(daily_bars.index)) == {ALL_DAY}


def test_daily_bars_are_not_split_by_daylight_saving():
    """Alpaca stamps daily bars at 04:00 UTC in summer and 05:00 in winter."""
    summer = pd.date_range("2025-06-02", periods=10, freq="B", tz="UTC") + pd.Timedelta(hours=4)
    winter = pd.date_range("2025-12-01", periods=10, freq="B", tz="UTC") + pd.Timedelta(hours=5)
    index = summer.append(winter)
    assert len(set(index.time)) == 2

    assert set(session_slots(index)) == {ALL_DAY}


# ---------------------------------------------------------------- the baseline

def test_baseline_is_the_median_of_the_same_slot_in_previous_sessions():
    rng = np.random.default_rng(2)
    df, per_session = shaped_frame(12, day_factors=rng.uniform(0.5, 2.0, 12))
    baseline = volume_baseline(df, sessions=20, min_sessions=3)

    sessions = sorted(set(session_keys(df.index)))
    target_session, target_slot = sessions[8], slot_of(df.index)[3]

    same_slot = df["volume"][slot_of(df.index) == target_slot]
    earlier = same_slot[pd.Index(session_keys(same_slot.index)) < target_session]
    expected = earlier.median()

    mask = (pd.Index(session_keys(df.index)) == target_session) & (slot_of(df.index) == target_slot)
    assert baseline[mask].iloc[0] == pytest.approx(expected)


def test_the_current_session_is_not_in_its_own_baseline():
    df, per_session = shaped_frame(10)
    before = volume_baseline(df, sessions=20, min_sessions=3)

    loud = df.copy()
    loud.iloc[-per_session:, loud.columns.get_loc("volume")] *= 50      # today goes wild
    after = volume_baseline(loud, sessions=20, min_sessions=3)

    pd.testing.assert_series_equal(before, after, check_names=False)


def test_no_baseline_before_enough_sessions():
    df, _ = shaped_frame(4)
    assert volume_baseline(df, sessions=20, min_sessions=5).isna().all()


def test_daily_baseline_is_a_plain_rolling_median(daily_bars):
    sessions = int(VOLUME["rvol_sessions"])
    minimum = int(VOLUME["rvol_min_sessions"])
    expected = daily_bars["volume"].shift(1).rolling(sessions, min_periods=minimum).median()
    pd.testing.assert_series_equal(
        volume_baseline(daily_bars), expected, check_names=False, check_freq=False
    )


# ---------------------------------------------------------------- the point of the fix

def test_rvol_no_longer_measures_the_clock():
    """Same shape every day: RVOL must be flat across the session, and 1.0."""
    df, per_session = shaped_frame(15)
    result = relative_volume(df)

    settled = result["RVOL"].iloc[5 * per_session :]
    assert settled.notna().all()
    assert settled.max() == pytest.approx(1.0)
    assert settled.min() == pytest.approx(1.0)

    # the old flat average, for contrast
    old = df["volume"] / df["volume"].rolling(20).mean()
    by_slot = old.groupby(slot_of(df.index)).median().dropna()
    assert by_slot.max() / by_slot.min() > 4


def test_rvol_reports_the_day_not_the_slot():
    factors = np.r_[np.ones(10), 3.0]                 # eleventh session is 3x busier
    df, per_session = shaped_frame(11, day_factors=factors)
    result = relative_volume(df)

    last_day = result["RVOL"].iloc[-per_session:]
    assert last_day.min() == pytest.approx(3.0)
    assert last_day.max() == pytest.approx(3.0)


def test_session_to_date_rvol():
    factors = np.r_[np.ones(10), 2.0]
    df, per_session = shaped_frame(11, day_factors=factors)
    result = relative_volume(df)

    traded = df["volume"].iloc[-per_session:].cumsum()
    assert result["Volume_session_to_date"].iloc[-per_session:].to_numpy() == pytest.approx(traded.to_numpy())
    assert result["RVOL_day"].iloc[-1] == pytest.approx(2.0)
    assert result["RVOL_day"].iloc[-per_session] == pytest.approx(2.0)   # true from the first bar


def test_cumulative_baseline_grows_through_the_session():
    df, per_session = shaped_frame(12)
    baseline = cumulative_volume_baseline(df, sessions=20, min_sessions=3)
    last_day = baseline.iloc[-per_session:]
    assert (last_day.diff().dropna() > 0).all()


# ---------------------------------------------------------------- no look-ahead

def test_baselines_do_not_change_when_later_bars_are_removed():
    rng = np.random.default_rng(5)
    df, per_session = shaped_frame(14, day_factors=rng.uniform(0.6, 1.8, 14))
    full = calculate_volume_indicators(df)
    cut = len(df) - per_session - 3
    partial = calculate_volume_indicators(df.iloc[:cut])

    for column in ["Volume_baseline", "RVOL", "RVOL_day", "Volume_session_baseline",
                   "Volume_Spike", "Volume_High", "Volume_Low"]:
        pd.testing.assert_series_equal(
            full[column].iloc[:cut], partial[column], check_names=False, check_freq=False
        )


# ---------------------------------------------------------------- the rest of the engine

def test_spike_flags_come_from_config():
    rng = np.random.default_rng(9)
    df, _ = shaped_frame(15, day_factors=rng.uniform(0.2, 4.0, 15))
    result = calculate_volume_indicators(df)
    rvol = result["RVOL"]

    assert (result["Volume_Spike"] == (rvol >= float(VOLUME["spike_rvol"]))).all()
    assert (result["Volume_High"] == (rvol >= float(VOLUME["high_rvol"]))).all()
    assert (result["Volume_Low"] == (rvol <= float(VOLUME["low_rvol"]))).all()


def test_money_flow_index_stays_in_range_and_pins_at_the_ends(five_min_bars):
    period = int(VOLUME["mfi_period"])
    mfi = money_flow_index(five_min_bars, period).dropna()
    assert mfi.between(0, 100).all()

    rising = frame_from_close(rth_index(2, "5min"), 100 + np.arange(156) * 0.1)
    rising["volume"] = 1_000.0
    only_up = money_flow_index(rising, period).dropna()
    assert (only_up == 100.0).all()                 # never NaN: nothing sold is MFI 100


def test_obv_slope_survives_a_sign_change():
    """OBV starts at zero and crosses it; the old pct_change blew up there."""
    index = rth_index(3, "5min")
    close = 100 + np.r_[np.arange(60) * 0.05, -np.arange(len(index) - 60) * 0.05]
    df = frame_from_close(index, close)
    df["volume"] = 1_000_000.0

    result = calculate_volume_indicators(df)
    slope = result["OBV_slope"].dropna()
    assert np.isfinite(slope).all()
    assert slope.abs().max() <= 1.000001            # net volume can never exceed volume traded


def test_volume_score_stays_inside_the_scale(five_min_bars):
    result = calculate_volume_indicators(five_min_bars)
    assert result["volume_score"].between(-100, 100).all()
    assert set(result["volume_signal"].unique()) <= {"BULLISH", "BEARISH", "NEUTRAL"}
