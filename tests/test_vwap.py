"""Session VWAP must restart at every open and use only bars already printed."""
import numpy as np
import pandas as pd
import pytest

from technical.vwap_support import calculate_vwap_support_indicators, session_vwap
from tests.conftest import load_bars


@pytest.fixture
def five():
    return load_bars("bars_5min_rth.csv")


def _eastern_days(index):
    return index.tz_convert("America/New_York").date


def test_first_bar_of_each_session_equals_its_own_vwap(five):
    vwap = session_vwap(five)
    days = _eastern_days(five.index)
    first = ~pd.Series(days).duplicated().to_numpy()
    np.testing.assert_allclose(vwap[first], five["vwap"][first])


def test_matches_manual_cumulative_sum_per_day(five):
    vwap = session_vwap(five)
    days = _eastern_days(five.index)
    for day in sorted(set(days))[:3] + sorted(set(days))[-2:]:
        part = five[days == day]
        expected = (part["vwap"] * part["volume"]).cumsum() / part["volume"].cumsum()
        np.testing.assert_allclose(vwap[days == day], expected)


def test_one_session_does_not_leak_into_the_next(five):
    days = _eastern_days(five.index)
    last_day = sorted(set(days))[-1]
    alone = session_vwap(five[days == last_day])
    together = session_vwap(five)[days == last_day]
    np.testing.assert_allclose(together, alone)


def test_final_value_equals_whole_day_volume_weighted_price(five):
    days = _eastern_days(five.index)
    day = sorted(set(days))[4]
    part = five[days == day]
    daily_vwap = (part["vwap"] * part["volume"]).sum() / part["volume"].sum()
    assert session_vwap(five)[days == day].iloc[-1] == pytest.approx(daily_vwap)


def test_no_look_ahead(five):
    full = calculate_vwap_support_indicators(five)
    cut = 700
    partial = calculate_vwap_support_indicators(five.iloc[:cut])
    for column in ("VWAP", "price_vs_VWAP_pct", "above_VWAP", "VWAP_slope"):
        pd.testing.assert_series_equal(full[column].iloc[:cut], partial[column], check_names=False)


def test_typical_price_fallback_and_zero_volume():
    index = pd.date_range("2026-06-01 13:30", periods=3, freq="5min", tz="UTC")
    bars = pd.DataFrame({"high": [11.0, 12.0, 13.0], "low": [9.0, 10.0, 11.0], "close": [10.0, 11.0, 12.0],
                         "volume": [0.0, 100.0, 300.0]}, index=index)
    vwap = session_vwap(bars)
    assert np.isnan(vwap.iloc[0])                         # no volume yet: undefined, not zero
    assert vwap.iloc[1] == pytest.approx(11.0)
    assert vwap.iloc[2] == pytest.approx((11.0 * 100 + 12.0 * 300) / 400)


def test_slope_is_undefined_for_the_first_five_bars_of_a_session(five):
    result = calculate_vwap_support_indicators(five)
    days = pd.Series(_eastern_days(five.index), index=five.index)
    position = days.groupby(days).cumcount()
    assert result.loc[position < 5, "VWAP_slope"].isna().all()
    assert result.loc[position < 5, "VWAP_trend"].eq("FLAT").all()
    assert result.loc[position >= 5, "VWAP_slope"].notna().all()
