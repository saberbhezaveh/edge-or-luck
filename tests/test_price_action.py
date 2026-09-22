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


# ---------------------------------------------------------------- candle patterns

def candles(rows):
    """A frame of hand-built candles: (open, high, low, close) per bar."""
    index = pd.date_range("2026-06-01 13:30", periods=len(rows), freq="5min", tz="UTC")
    frame = pd.DataFrame(rows, columns=["open", "high", "low", "close"], index=index, dtype=float)
    frame["volume"] = 1_000_000.0
    frame.index.name = "timestamp"
    return frame


FLAT = (100.0, 100.4, 99.6, 100.0)


def test_candle_geometry_is_measured_the_way_it_is_drawn():
    df = candles([FLAT, (100.0, 101.0, 99.0, 100.6)])
    result = calculate_price_action_indicators(df)
    bar = result.iloc[1]

    assert bar["candle_range"] == pytest.approx(2.0)          # high - low
    assert bar["candle_body"] == pytest.approx(0.6)           # close - open
    assert bar["upper_wick"] == pytest.approx(0.4)            # high - max(open, close)
    assert bar["lower_wick"] == pytest.approx(1.0)            # min(open, close) - low
    assert bar["body_to_range"] == pytest.approx(0.3)


def test_a_doji_is_a_candle_with_almost_no_body():
    df = candles([FLAT, (100.0, 100.5, 99.5, 100.0), (100.0, 100.5, 99.5, 100.45)])
    result = calculate_price_action_indicators(df)
    assert bool(result["Doji"].iloc[1])
    assert not bool(result["Doji"].iloc[2])


def test_a_hammer_has_a_long_lower_wick_and_almost_no_upper_one():
    hammer = (100.0, 100.3, 99.0, 100.2)
    inverted = (100.0, 101.3, 99.9, 100.2)
    result = calculate_price_action_indicators(candles([FLAT, hammer, inverted]))
    assert bool(result["Hammer"].iloc[1])
    assert not bool(result["Hammer"].iloc[2])
    assert bool(result["Shooting_Star"].iloc[2])
    assert not bool(result["Shooting_Star"].iloc[1])


def test_bullish_engulfing_needs_a_down_bar_swallowed_by_an_up_bar():
    down = (101.0, 101.1, 99.9, 100.0)
    engulfing = (99.9, 101.2, 99.8, 101.1)
    too_small = (100.2, 101.0, 100.1, 100.9)
    result = calculate_price_action_indicators(candles([FLAT, down, engulfing, down, too_small]))
    assert bool(result["Bullish_Engulfing"].iloc[2])
    assert not bool(result["Bullish_Engulfing"].iloc[4])


def test_bearish_engulfing_is_the_mirror_image():
    up = (100.0, 101.1, 99.9, 101.0)
    engulfing = (101.1, 101.2, 99.8, 99.9)
    result = calculate_price_action_indicators(candles([FLAT, up, engulfing]))
    assert bool(result["Bearish_Engulfing"].iloc[2])
    assert not bool(result["Bullish_Engulfing"].iloc[2])


def test_a_marubozu_has_no_wicks_to_speak_of():
    marubozu = (100.0, 101.02, 99.98, 101.0)
    wicked = (100.0, 101.5, 99.5, 101.0)
    result = calculate_price_action_indicators(candles([FLAT, marubozu, wicked]))
    assert bool(result["Bullish_Marubozu"].iloc[1])
    assert not bool(result["Bullish_Marubozu"].iloc[2])


def test_patterns_never_look_at_the_next_bar():
    df = candles([FLAT, (101.0, 101.1, 99.9, 100.0), (99.9, 101.2, 99.8, 101.1), FLAT])
    full = calculate_price_action_indicators(df)
    partial = calculate_price_action_indicators(df.iloc[:3])
    for column in ["Doji", "Hammer", "Shooting_Star", "Bullish_Engulfing", "Bearish_Engulfing"]:
        pd.testing.assert_series_equal(
            full[column].iloc[:3], partial[column], check_names=False, check_freq=False
        )



# ---------------------------------------------------------------- gaps

def test_a_gap_is_the_session_open_against_the_previous_session_close(five_min_bars):
    from technical.sessions import session_keys

    result = calculate_price_action_indicators(five_min_bars)
    sessions = pd.Index(session_keys(five_min_bars.index))
    dates = sorted(set(sessions))

    previous_close = five_min_bars["close"][sessions == dates[1]].iloc[-1]
    this_open = five_min_bars["open"][sessions == dates[2]].iloc[0]
    expected = (this_open - previous_close) / previous_close * 100

    today = result[sessions == dates[2]]
    assert today["gap_pct"].to_numpy() == pytest.approx(np.full(len(today), expected))   # whole session
    assert today["gap_pct"].nunique() == 1
    assert result[sessions == dates[0]]["gap_pct"].isna().all()     # nothing before the first session


def test_bars_inside_a_session_do_not_gap():
    """Bar to bar, the next 5-minute open is just the next print, not a gap."""
    index = pd.date_range("2026-06-01 13:30", periods=78, freq="5min", tz="UTC")
    close = 100 + np.arange(78) * 0.3
    df = pd.DataFrame({"open": close - 0.25, "high": close + 0.1, "low": close - 0.4,
                       "close": close, "volume": 1.0}, index=index)
    result = calculate_price_action_indicators(df)
    assert result["gap_pct"].isna().all()                           # single session: no previous close
    assert not result["large_gap_up"].any()


def test_gap_flags_agree_with_gap_pct(five_min_bars):
    result = calculate_price_action_indicators(five_min_bars)
    known = result["gap_pct"].notna()
    assert (result.loc[known, "gap_up"] == (result.loc[known, "gap_pct"] > 0)).all()
    assert (result.loc[known, "large_gap_up"] == (result.loc[known, "gap_pct"] >= 1.0)).all()
