import pandas as pd
import pytest

import data.history as history
from data.bar_cache import BarCache, CacheKey
from tests.conftest import load_bars

NOW = pd.Timestamp("2026-09-17 12:00", tz="UTC")


class FlakyEngine:
    def __init__(self, failures=None):
        self.failures = dict(failures or {})
        self.calls = []

    def fetch_bars(self, symbol, timeframe, days, mode):
        self.calls.append((symbol, timeframe, days, mode))
        if self.failures.get(symbol, 0) > 0:
            self.failures[symbol] -= 1
            raise ConnectionError("429 rate limit")
        return pd.DataFrame({"close": [1.0, 2.0]})


def test_download_retries_then_succeeds_and_uses_historical_mode():
    engine, waits = FlakyEngine({"AAPL": 2}), []
    status = history.download_history(engine, ["AAPL", "SPY"], ["1D", "5Min"], sleep=waits.append)
    assert list(status["status"]) == ["ok"] * 4
    assert len(waits) == 2
    assert {mode for *_, mode in engine.calls} == {"historical"}
    daily_days = next(days for symbol, tf, days, _ in engine.calls if tf == "1D")
    assert daily_days >= 10 * 365


def test_download_gives_up_on_one_series_and_continues():
    engine = FlakyEngine({"BAD": 99})
    status = history.download_history(engine, ["BAD", "SPY"], ["1D"], sleep=lambda _: None)
    assert list(status["status"]) == ["failed", "ok"]
    assert (engine.calls.count(("BAD", "1D", engine.calls[0][2], "historical"))
            == history.HISTORY["max_attempts"])


def test_intraday_report_finds_missing_and_partial_sessions(tmp_path):
    bars = load_bars("bars_5min_rth.csv")
    days = sorted(set(bars.index.tz_convert("America/New_York").date))
    eastern = bars.index.tz_convert("America/New_York")
    missing_day, partial_day = days[3], days[7]
    keep = (eastern.date != missing_day) & ~((eastern.date == partial_day) & (eastern.hour >= 12))
    cache = BarCache(root=tmp_path)
    key = CacheKey("TEST", "5Min", "sip", "all")
    cache.save(key, bars[keep], bars.index[0], NOW)

    report = history.coverage_report(cache, ["TEST", "NONE"], ["5Min"], "sip", "all", now=NOW)
    test_row = report[report["symbol"] == "TEST"].iloc[0]
    assert test_row["sessions_expected"] == len(days)
    assert test_row["sessions_missing"] == 1
    assert test_row["first_missing"] == str(missing_day)
    assert test_row["sessions_partial"] == 1
    assert test_row["first_rth_bar_et"] == "09:30"
    assert report[report["symbol"] == "NONE"].iloc[0]["first_missing"] == "NOT DOWNLOADED"


def test_daily_report_finds_a_missing_session():
    from data.market_calendar import rules_calendar

    days = rules_calendar().trading_days("2025-01-02", "2025-12-31")
    index = pd.DatetimeIndex([pd.Timestamp(day, tz="America/New_York") for day in days]).tz_convert("UTC")  # like Alpaca
    bars = pd.DataFrame({"close": 1.0}, index=index)
    row = history.series_coverage(bars.drop(index[100]), "1D", "TEST", now=NOW)
    assert row["sessions_expected"] == len(days) == 250
    assert row["sessions_missing"] == 1
    assert row["first_missing"] == str(days[100])


def test_expected_bars_per_session_follow_the_clock_grid():
    from data.market_calendar import rules_calendar

    normal = rules_calendar().session("2026-11-30")
    early = rules_calendar().session("2026-11-27")
    assert history._expected_bars(normal, "5Min") == 78
    assert history._expected_bars(normal, "1H") == 6            # 10:00 ... 15:00 on the top-of-hour grid
    assert history._expected_bars(early, "1Min") == 210
