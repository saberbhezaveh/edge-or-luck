import pandas as pd
import pytest

from data.multi_timeframe import MultiTimeframeDataEngine as Engine


def test_rth_filter_drops_extended_hours(hourly_bars):
    extra = pd.DataFrame(
        {column: [1.0, 1.0] for column in hourly_bars.columns},
        index=pd.to_datetime(["2026-06-01 12:00", "2026-06-01 21:00"], utc=True),  # 08:00 and 17:00 ET
    )
    combined = pd.concat([hourly_bars, extra]).sort_index()
    filtered = Engine.filter_regular_session(combined)
    assert len(filtered) == len(hourly_bars)
    eastern = filtered.index.tz_convert("America/New_York")
    assert eastern.time.min().strftime("%H:%M") >= "09:30"
    assert eastern.time.max().strftime("%H:%M") < "16:00"


def test_4h_bars_use_two_rth_blocks(hourly_bars):
    four_hour = Engine.build_4h_from_1h(hourly_bars)
    days = hourly_bars.index.tz_convert("America/New_York").normalize().nunique()
    assert len(four_hour) == 2 * days
    assert set(four_hour["bar_start"]) == {"09:30", "13:30"}
    assert set(four_hour["bar_end"]) == {"13:30", "16:00"}


def test_4h_bar_aggregates_ohlcv_and_weights_vwap(hourly_bars):
    four_hour = Engine.build_4h_from_1h(hourly_bars)
    first = four_hour.iloc[0]
    eastern = hourly_bars.tz_convert("America/New_York")
    source = eastern.loc[str(first["session_date"])].between_time("09:30", "13:29:59")

    assert first["open"] == source["open"].iloc[0]
    assert first["high"] == source["high"].max()
    assert first["low"] == source["low"].min()
    assert first["close"] == source["close"].iloc[-1]
    assert first["volume"] == source["volume"].sum()
    expected_vwap = (source["vwap"] * source["volume"]).sum() / source["volume"].sum()
    assert first["vwap"] == pytest.approx(expected_vwap)


@pytest.mark.parametrize(
    ("utc_time", "expected_end_et"),
    [("2026-06-01 13:30", "13:30"), ("2026-06-01 17:29", "13:30"),
     ("2026-06-01 17:30", "16:00"), ("2026-06-01 19:59", "16:00")],
)
def test_4h_bar_end(utc_time, expected_end_et):
    end = Engine.get_4h_bar_end(pd.Timestamp(utc_time, tz="UTC").to_pydatetime())
    assert pd.Timestamp(end).tz_convert("America/New_York").strftime("%H:%M") == expected_end_et


def test_4h_bar_end_outside_rth_is_none():
    assert Engine.get_4h_bar_end(pd.Timestamp("2026-06-01 22:00", tz="UTC").to_pydatetime()) is None


def test_historical_bars_are_marked_complete(five_min_bars):
    marked = Engine.add_bar_status(five_min_bars, "5Min")
    assert marked["is_complete"].all()
    assert not marked["is_partial"].any()
