import numpy as np
import pandas as pd
import pytest

from analysis.mtf_technical import analyze_timeframe
from technical.market_structure import calculate_market_structure
from technical.price_action import calculate_price_action_indicators
from tests.conftest import load_bars


@pytest.fixture
def five():
    return load_bars("bars_5min_rth.csv")


def test_no_column_depends_on_future_bars(five):
    full = calculate_price_action_indicators(five)
    new_columns = [c for c in full.columns if c not in five.columns]
    for cut in (50, 333, 1200):
        part = calculate_price_action_indicators(five.iloc[:cut])
        for column in new_columns:
            pd.testing.assert_series_equal(full[column].iloc[:cut], part[column], check_names=False,
                                           check_dtype=False, obj=column)


def test_swing_is_recorded_on_the_confirmation_bar():
    index = pd.date_range("2026-06-01", periods=5, freq="D", tz="UTC")
    highs = [10.0, 12.0, 11.0, 11.5, 11.0]
    bars = pd.DataFrame({"open": 10.0, "high": highs, "low": [h - 2 for h in highs],
                         "close": [h - 1 for h in highs], "volume": 1.0}, index=index)
    result = calculate_price_action_indicators(bars)
    assert list(result.index[result["PA_Swing_High"]]) == [index[2], index[4]]   # peaks at 1 and 3, known one bar later
    assert result["Recent_Swing_High"].iloc[2] == 12.0 and np.isnan(result["Recent_Swing_High"].iloc[1])


def test_price_action_and_market_structure_columns_do_not_collide(five):
    price_action = calculate_price_action_indicators(five)
    structure = calculate_market_structure(five)
    shared = (set(price_action.columns) & set(structure.columns)) - set(five.columns)
    assert shared == set()


def test_full_timeframe_analysis_keeps_both_engines_values(five):
    result = analyze_timeframe(five)
    data = result["data"]
    expected = calculate_market_structure(five)["Higher_High"]
    pd.testing.assert_series_equal(data["Higher_High"], expected, check_names=False)
    assert "Bar_Higher_High" in result["price_action"] and "PA_Swing_High" in result["price_action"]
