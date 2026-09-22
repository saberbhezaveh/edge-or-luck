"""1H and 4H bars must start at the 09:30 open, not on Alpaca's clock-hour grid."""
import pandas as pd
import pytest

from data.multi_timeframe import MultiTimeframeDataEngine as Engine
from tests.conftest import load_bars


def _resample_5min_to_15min(bars):
    return Engine.aggregate_session_bars(bars, 15)


@pytest.fixture
def five():
    return load_bars("bars_5min_rth.csv")


def _window(bars, day, start, end):
    eastern = bars.tz_convert("America/New_York")
    return eastern.loc[str(day)].between_time(start, end, inclusive="left")


def test_hourly_bars_start_at_0930_and_last_bar_is_1530(five):
    hourly = Engine.aggregate_session_bars(_resample_5min_to_15min(five), 60)
    eastern = hourly.index.tz_convert("America/New_York")
    first_day = eastern.normalize() == eastern.normalize()[0]
    assert list(eastern[first_day].strftime("%H:%M")) == ["09:30", "10:30", "11:30", "12:30", "13:30", "14:30", "15:30"]


def test_hourly_ohlcv_equals_underlying_5min_bars(five):
    hourly = Engine.aggregate_session_bars(_resample_5min_to_15min(five), 60)
    day = hourly.index.tz_convert("America/New_York")[0].date()
    source = _window(five, day, "09:30", "10:30")
    first = hourly.iloc[0]
    assert first["open"] == source["open"].iloc[0]
    assert first["high"] == source["high"].max()
    assert first["low"] == source["low"].min()
    assert first["close"] == source["close"].iloc[-1]
    assert first["volume"] == pytest.approx(source["volume"].sum())
    assert first["vwap"] == pytest.approx((source["vwap"] * source["volume"]).sum() / source["volume"].sum())


def test_4h_blocks_cover_exact_session_windows(five):
    hourly = Engine.aggregate_session_bars(_resample_5min_to_15min(five), 60)
    four_hour = Engine.build_4h_from_1h(hourly)
    first, second = four_hour.iloc[0], four_hour.iloc[1]
    day = first["session_date"]
    morning = _window(five, day, "09:30", "13:30")
    afternoon = _window(five, day, "13:30", "16:00")
    assert (first["bar_start"], first["bar_end"], second["bar_start"], second["bar_end"]) == ("09:30", "13:30", "13:30", "16:00")
    assert first["open"] == morning["open"].iloc[0] and first["close"] == morning["close"].iloc[-1]
    assert first["volume"] == pytest.approx(morning["volume"].sum())
    assert second["high"] == afternoon["high"].max() and second["volume"] == pytest.approx(afternoon["volume"].sum())


def test_early_close_last_hour_is_1230_to_1300():
    index = pd.date_range("2026-11-27 09:30", "2026-11-27 12:45", freq="15min", tz="America/New_York").tz_convert("UTC")
    bars = pd.DataFrame({"open": 1.0, "high": 2.0, "low": 0.5, "close": 1.5, "volume": 10.0, "vwap": 1.2}, index=index)
    hourly = Engine.aggregate_session_bars(bars, 60)
    assert list(hourly.index.tz_convert("America/New_York").strftime("%H:%M")) == ["09:30", "10:30", "11:30", "12:30"]
    assert hourly["volume"].iloc[-1] == 20.0          # 12:30 and 12:45 only
    four_hour = Engine.build_4h_from_1h(hourly)
    assert list(four_hour["bar_end"]) == ["13:00"]


class _Client:
    def __init__(self, bars):
        self.bars, self.timeframes = bars, []

    def get_stock_bars(self, request):
        self.timeframes.append(str(request.timeframe))
        start, end = pd.Timestamp(request.start, tz="UTC"), pd.Timestamp(request.end, tz="UTC")
        frame = self.bars[(self.bars.index >= start) & (self.bars.index < end)].copy()
        frame["symbol"] = request.symbol_or_symbols
        return type("Bars", (), {"df": frame.reset_index().set_index(["symbol", "timestamp"])})()


def test_engine_never_requests_alpaca_hourly_bars(five, monkeypatch):
    import data.multi_timeframe as mtf

    fifteen = _resample_5min_to_15min(five)
    end = fifteen.index[-1] + pd.Timedelta("15min")
    monkeypatch.setattr(mtf, "resolve_feed", lambda mode: (mtf.FEEDS["sip"], end.to_pydatetime()))
    engine = Engine.__new__(Engine)
    engine.client, engine.cache = _Client(fifteen), None

    hourly = engine.fetch_bars("TEST", "1H", days=40, mode="historical")

    assert engine.client.timeframes == ["15Min"]
    assert hourly.index.tz_convert("America/New_York")[0].strftime("%H:%M") == "09:30"
    assert {"is_complete", "is_partial"} <= set(hourly.columns)


# ---------------------------------------------------------------- when a bar is complete

@pytest.mark.parametrize("timeframe,start,expected", [
    ("5Min", "2026-09-22 09:30", "2026-09-22 09:35"),
    ("1Min", "2026-09-22 15:59", "2026-09-22 16:00"),
    ("1H", "2026-09-22 15:30", "2026-09-22 16:00"),          # the last hourly block is 30 minutes
    ("1H", "2026-11-27 12:30", "2026-11-27 13:00"),          # day after Thanksgiving closes at 13:00
    ("4H", "2026-09-22 09:30", "2026-09-22 13:30"),
    ("4H", "2026-09-22 13:30", "2026-09-22 16:00"),
    ("4H", "2026-11-27 09:30", "2026-11-27 13:00"),
    ("1D", "2026-09-22 00:00", "2026-09-22 16:00"),
    ("1D", "2026-11-27 00:00", "2026-11-27 13:00"),
])
def test_bar_completed_at(timeframe, start, expected):
    from data.multi_timeframe import bar_completed_at

    zone = "America/New_York"
    index = pd.DatetimeIndex([pd.Timestamp(start, tz=zone).tz_convert("UTC")])
    assert bar_completed_at(index, timeframe)[0] == pd.Timestamp(expected, tz=zone)


def test_a_4h_bar_outside_a_session_has_no_end():
    from data.multi_timeframe import bar_completed_at

    index = pd.DatetimeIndex([pd.Timestamp("2026-09-22 04:00", tz="UTC")])
    assert pd.isna(bar_completed_at(index, "4H")[0])
