"""The bar cache must save API calls without ever changing the data."""
from datetime import timedelta

import pandas as pd
import pytest

from data.bar_cache import BarCache, CacheKey
from data.multi_timeframe import MultiTimeframeDataEngine
from tests.conftest import load_bars

KEY = CacheKey("TEST", "5Min", "sip", "all")


class FakeMarket:
    """Serves fixture bars as if it were Alpaca, recording every download."""

    def __init__(self, bars):
        self.bars = bars
        self.calls = []

    def download(self, start, end):
        self.calls.append((pd.Timestamp(start), pd.Timestamp(end)))
        return self.bars[(self.bars.index >= start) & (self.bars.index < end)].copy()


class Clock:
    def __init__(self, now):
        self.now = pd.Timestamp(now)

    def __call__(self):
        return self.now.to_pydatetime()


@pytest.fixture
def bars():
    return load_bars("bars_5min_rth.csv")


def _cache(tmp_path, clock):
    return BarCache(root=tmp_path, refresh_after_seconds=60, price_tolerance=5e-5, clock=clock)


def test_second_request_makes_no_api_call(tmp_path, bars):
    end = bars.index[-1] + pd.Timedelta("5min")
    clock, market = Clock(end + pd.Timedelta("2h")), FakeMarket(bars)
    cache = _cache(tmp_path, clock)

    first = cache.get(KEY, bars.index[0], end, market.download)
    second = cache.get(KEY, bars.index[0], end, market.download)

    assert len(market.calls) == 1
    pd.testing.assert_frame_equal(first, second, check_freq=False)
    pd.testing.assert_frame_equal(second, bars, check_freq=False)


def test_later_request_downloads_only_the_new_tail(tmp_path, bars):
    split = bars.index[800]
    clock, market = Clock(split), FakeMarket(bars)
    cache = _cache(tmp_path, clock)
    cache.get(KEY, bars.index[0], split, market.download)

    end = bars.index[-1] + pd.Timedelta("5min")
    clock.now = end + pd.Timedelta("1h")
    result = cache.get(KEY, bars.index[0], end, market.download)

    tail_start, _ = market.calls[1]
    assert len(market.calls) == 2
    assert tail_start == split - pd.Timedelta("30min")          # newest cached bar minus a 5-bar overlap
    pd.testing.assert_frame_equal(result, bars, check_freq=False)


def test_restated_history_triggers_full_redownload(tmp_path, bars):
    split = bars.index[800]
    clock, market = Clock(split), FakeMarket(bars)
    cache = _cache(tmp_path, clock)
    cache.get(KEY, bars.index[0], split, market.download)

    adjusted = bars.copy()
    adjusted[["open", "high", "low", "close", "vwap"]] *= 0.5     # e.g. a 2-for-1 split restated all history
    market.bars = adjusted
    end = bars.index[-1] + pd.Timedelta("5min")
    clock.now = end + pd.Timedelta("1h")
    result = cache.get(KEY, bars.index[0], end, market.download)

    assert len(market.calls) == 3                                 # first run, overlap check, full re-download
    pd.testing.assert_frame_equal(result, adjusted, check_freq=False)
    pd.testing.assert_frame_equal(cache.load(KEY)[0], adjusted, check_freq=False)


def test_earlier_start_backfills_only_the_missing_part(tmp_path, bars):
    middle = bars.index[500]
    end = bars.index[-1] + pd.Timedelta("5min")
    clock, market = Clock(end + pd.Timedelta("1h")), FakeMarket(bars)
    cache = _cache(tmp_path, clock)
    cache.get(KEY, middle, end, market.download)

    result = cache.get(KEY, bars.index[0], end, market.download)

    assert market.calls[1] == (bars.index[0], middle)
    pd.testing.assert_frame_equal(result, bars, check_freq=False)


def test_forming_bar_is_returned_but_never_stored(tmp_path, bars):
    last = bars.index[-1]
    clock, market = Clock(last + pd.Timedelta("2min")), FakeMarket(bars)   # last 5Min bar still forming
    cache = _cache(tmp_path, clock)

    result = cache.get(KEY, bars.index[0], clock.now, market.download)
    stored, meta = cache.load(KEY)

    assert result.index[-1] == last
    assert stored.index[-1] == bars.index[-2]


def test_unreadable_cache_is_ignored_and_rebuilt(tmp_path, bars):
    end = bars.index[-1] + pd.Timedelta("5min")
    clock, market = Clock(end + pd.Timedelta("1h")), FakeMarket(bars)
    cache = _cache(tmp_path, clock)
    cache.get(KEY, bars.index[0], end, market.download)
    data_path, _ = cache._paths(KEY)
    data_path.write_bytes(b"not parquet")

    result = cache.get(KEY, bars.index[0], end, market.download)

    assert len(market.calls) == 2
    pd.testing.assert_frame_equal(result, bars, check_freq=False)


def test_keys_do_not_mix_feeds_or_adjustments(tmp_path, bars):
    end = bars.index[-1] + pd.Timedelta("5min")
    clock, market = Clock(end + pd.Timedelta("1h")), FakeMarket(bars)
    cache = _cache(tmp_path, clock)
    cache.get(KEY, bars.index[0], end, market.download)
    cache.get(KEY._replace(feed="iex"), bars.index[0], end, market.download)
    cache.get(KEY._replace(adjustment="split"), bars.index[0], end, market.download)
    assert len(market.calls) == 3


class _AlpacaLikeClient:
    def __init__(self, bars):
        self.bars, self.calls = bars, 0

    def get_stock_bars(self, request):
        self.calls += 1
        start, end = pd.Timestamp(request.start, tz="UTC"), pd.Timestamp(request.end, tz="UTC")
        frame = self.bars[(self.bars.index >= start) & (self.bars.index < end)].copy()
        frame["symbol"] = request.symbol_or_symbols
        frame = frame.reset_index().set_index(["symbol", "timestamp"])
        return type("Bars", (), {"df": frame})()


def test_engine_second_run_uses_cache_and_returns_same_bars(tmp_path, bars, monkeypatch):
    import data.multi_timeframe as mtf

    end = bars.index[-1] + pd.Timedelta("5min")
    monkeypatch.setattr(mtf, "resolve_feed", lambda mode: (mtf.FEEDS["sip"], end.to_pydatetime()))
    days = (end - bars.index[0]).days + 1

    def engine(cache):
        instance = MultiTimeframeDataEngine.__new__(MultiTimeframeDataEngine)
        instance.client, instance.cache = _AlpacaLikeClient(bars), cache
        return instance

    uncached = engine(None).fetch_bars("TEST", "5Min", days=days, mode="historical")
    cached_engine = engine(BarCache(root=tmp_path, clock=lambda: (end + timedelta(hours=1)).to_pydatetime()))
    first = cached_engine.fetch_bars("TEST", "5Min", days=days, mode="historical")
    second = cached_engine.fetch_bars("TEST", "5Min", days=days, mode="historical")

    assert cached_engine.client.calls == 1
    pd.testing.assert_frame_equal(first, uncached, check_freq=False)
    pd.testing.assert_frame_equal(second, uncached, check_freq=False)
