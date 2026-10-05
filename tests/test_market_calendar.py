"""Market calendar rules against NYSE's published schedule (nyse.com, 2025-2028)."""
from datetime import date, time

import pandas as pd
import pytest

from data.multi_timeframe import completed_bars
from data.market_calendar import nyse_early_closes, nyse_holidays, rules_calendar
from data.multi_timeframe import MultiTimeframeDataEngine as Engine

PUBLISHED_HOLIDAYS = {
    2025: ["01-01", "01-09", "01-20", "02-17", "04-18", "05-26", "06-19", "07-04", "09-01", "11-27", "12-25"],
    2026: ["01-01", "01-19", "02-16", "04-03", "05-25", "06-19", "07-03", "09-07", "11-26", "12-25"],
    2027: ["01-01", "01-18", "02-15", "03-26", "05-31", "06-18", "07-05", "09-06", "11-25", "12-24"],
    2028: ["01-17", "02-21", "04-14", "05-29", "06-19", "07-04", "09-04", "11-23", "12-25"],
}
PUBLISHED_EARLY_CLOSES = {
    2025: ["07-03", "11-28", "12-24"],
    2026: ["11-27", "12-24"],
    2027: ["11-26"],
    2028: ["07-03", "11-24"],
}


@pytest.mark.parametrize("year", sorted(PUBLISHED_HOLIDAYS))
def test_holidays_match_nyse(year):
    assert sorted(d.strftime("%m-%d") for d in nyse_holidays(year)) == PUBLISHED_HOLIDAYS[year]


@pytest.mark.parametrize("year", sorted(PUBLISHED_EARLY_CLOSES))
def test_early_closes_match_nyse(year):
    assert sorted(d.strftime("%m-%d") for d in nyse_early_closes(year)) == PUBLISHED_EARLY_CLOSES[year]


def _kept(usable):
    """How many bars were complete; `completed_bars` says None, not an empty frame."""
    return 0 if usable is None else len(usable)


def test_sessions_and_navigation():
    calendar = rules_calendar()
    assert not calendar.is_trading_day("2026-11-26")                    # Thanksgiving
    friday = calendar.session("2026-11-27")
    assert friday.is_early_close and friday.close.time() == time(13, 0)
    assert calendar.session("2026-11-30").close.time() == time(16, 0)
    assert calendar.next_trading_day("2026-12-24") == date(2026, 12, 28)  # skips Christmas + weekend
    assert calendar.previous_trading_day("2026-01-02") == date(2025, 12, 31)
    assert calendar.is_open(pd.Timestamp("2026-11-27 12:59", tz="America/New_York"))
    assert not calendar.is_open(pd.Timestamp("2026-11-27 13:00", tz="America/New_York"))
    assert not calendar.is_open(pd.Timestamp("2026-11-30 09:29", tz="America/New_York"))


def _hourly_day(day, hours=("09:30", "10:30", "11:30", "12:30", "13:30", "14:30", "15:30")):
    index = pd.DatetimeIndex([pd.Timestamp(f"{day} {h}", tz="America/New_York") for h in hours]).tz_convert("UTC")
    return pd.DataFrame({"open": 1.0, "high": 2.0, "low": 0.5, "close": 1.5, "volume": 10.0, "vwap": 1.2}, index=index)


@pytest.mark.parametrize("day", ["2026-11-27", "2026-12-24"])
def test_early_close_day_drops_bars_after_13_00(day):
    kept = Engine.filter_regular_session(_hourly_day(day))
    eastern = kept.index.tz_convert("America/New_York")
    assert list(eastern.strftime("%H:%M")) == ["09:30", "10:30", "11:30", "12:30"]


def test_holiday_bars_are_dropped():
    assert Engine.filter_regular_session(_hourly_day("2026-12-25")).empty


@pytest.mark.parametrize("day", ["2026-11-27", "2026-12-24"])
def test_early_close_day_has_one_4h_block_ending_13_00(day):
    four_hour = Engine.build_4h_from_1h(Engine.filter_regular_session(_hourly_day(day)))
    assert len(four_hour) == 1
    assert four_hour.iloc[0]["bar_start"] == "09:30"
    assert four_hour.iloc[0]["bar_end"] == "13:00"
    end = Engine.get_4h_bar_end(pd.Timestamp(f"{day} 09:30", tz="America/New_York").to_pydatetime())
    assert pd.Timestamp(end).tz_convert("America/New_York").strftime("%H:%M") == "13:00"


def test_4h_bar_end_after_early_close_is_none():
    moment = pd.Timestamp("2026-11-27 13:30", tz="America/New_York").to_pydatetime()
    assert Engine.get_4h_bar_end(moment) is None


def test_normal_day_keeps_both_4h_blocks():
    four_hour = Engine.build_4h_from_1h(Engine.filter_regular_session(_hourly_day("2026-11-30")))
    assert list(four_hour["bar_end"]) == ["13:30", "16:00"]


def test_backtest_sees_early_close_4h_block_at_13_00():
    four_hour = Engine.build_4h_from_1h(Engine.filter_regular_session(_hourly_day("2026-11-27")))
    at_close = pd.Timestamp("2026-11-27 13:00", tz="America/New_York").tz_convert("UTC")
    assert _kept(completed_bars(four_hour, at_close, "4H")) == 1
    assert _kept(completed_bars(four_hour, at_close - pd.Timedelta("1min"), "4H")) == 0


def test_backtest_last_hourly_bar_of_early_close_completes_at_13_00():
    hourly = Engine.filter_regular_session(_hourly_day("2026-11-27"))
    at_close = pd.Timestamp("2026-11-27 13:00", tz="America/New_York").tz_convert("UTC")
    assert _kept(completed_bars(hourly, at_close, "1H")) == 4


def test_daily_bar_status_uses_session_close(monkeypatch):
    import data.multi_timeframe as mtf

    class FrozenDatetime(mtf.datetime):
        now_value = None

        @classmethod
        def now(cls, tz=None):
            return cls.now_value.astimezone(tz)

    daily = pd.DataFrame({"close": [1.0]}, index=pd.DatetimeIndex([pd.Timestamp("2026-11-27 05:00", tz="UTC")]))
    monkeypatch.setattr(mtf, "datetime", FrozenDatetime)

    FrozenDatetime.now_value = pd.Timestamp("2026-11-27 13:30", tz="America/New_York").to_pydatetime()
    assert bool(Engine.add_bar_status(daily, "1D")["is_complete"].iloc[0])          # closed at 13:00

    FrozenDatetime.now_value = pd.Timestamp("2026-11-27 12:30", tz="America/New_York").to_pydatetime()
    assert bool(Engine.add_bar_status(daily, "1D")["is_partial"].iloc[0])


# ---------------------------------------------------------------- trading minutes

ET_ZONE = "America/New_York"


@pytest.mark.parametrize("start,minutes,intraday,expected", [
    ("2026-09-22 10:00", 120, False, "2026-09-22 12:00"),     # inside a session
    ("2026-09-22 15:00", 120, False, "2026-09-23 10:30"),     # carries over the night
    ("2026-09-22 15:00", 120, True, "2026-09-22 16:00"),      # intraday: stops at the close
    ("2026-09-22 20:00", 120, True, "2026-09-23 11:30"),      # after hours: starts at the next open
    ("2026-09-25 15:30", 60, False, "2026-09-28 10:00"),      # Friday -> Monday
    ("2026-11-26 10:00", 60, False, "2026-11-27 10:30"),      # Thanksgiving is skipped
    ("2026-11-27 12:30", 60, False, "2026-11-30 10:00"),      # early close at 13:00
    ("2026-11-27 12:30", 60, True, "2026-11-27 13:00"),       # early close, intraday
])
def test_add_trading_minutes(start, minutes, intraday, expected):
    from data.market_calendar import rules_calendar

    got = rules_calendar().add_trading_minutes(pd.Timestamp(start, tz=ET_ZONE), minutes, end_at_session_close=intraday)
    assert got == pd.Timestamp(expected, tz=ET_ZONE)
    assert str(got.tz) == "UTC"


def test_add_trading_minutes_refuses_a_naive_time():
    from data.market_calendar import rules_calendar

    with pytest.raises(ValueError, match="timezone-aware"):
        rules_calendar().add_trading_minutes(pd.Timestamp("2026-09-22 10:00"), 60)
