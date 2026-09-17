"""Many symbols must share Alpaca requests, keep their data separate, and fail independently."""
from functools import lru_cache

import numpy as np
import pandas as pd
import pytest

import data.multi_timeframe as mtf
from analysis.universe_scan import scan
from data.bar_cache import BarCache
from data.market_calendar import rules_calendar

SYMBOLS = [f"S{i:02d}" for i in range(50)]
END = pd.Timestamp("2026-07-01 20:00", tz="UTC")          # after the 16:00 ET close


_CALENDAR = rules_calendar()


@lru_cache(maxsize=None)
def _bars(symbol, timeframe):
    seed = int(symbol[1:]) + {"1Day": 0, "15Min": 100, "5Min": 200, "1Min": 300}[timeframe]
    rng = np.random.default_rng(seed)
    calendar = _CALENDAR
    if timeframe == "1Day":
        days = calendar.trading_days("2025-01-02", "2026-07-01")
        index = pd.DatetimeIndex([pd.Timestamp(d, tz="America/New_York") for d in days]).tz_convert("UTC")
    else:
        step = {"15Min": "15min", "5Min": "5min", "1Min": "1min"}[timeframe]
        stamps = []
        for day in calendar.trading_days("2026-05-01", "2026-07-01"):
            session = calendar.session(day)
            stamps.append(pd.date_range(session.open, session.close, freq=step, inclusive="left").tz_convert("UTC"))
        index = stamps[0].append(stamps[1:])
    base = 50 + int(symbol[1:])
    close = base * np.exp(np.cumsum(rng.normal(0.0002, 0.002, len(index))))
    open_ = np.r_[close[0], close[:-1]]
    return pd.DataFrame({"open": open_, "high": np.maximum(open_, close) * 1.001, "low": np.minimum(open_, close) * 0.999,
                         "close": close, "volume": 1000.0, "trade_count": 10.0, "vwap": close}, index=index)


class MultiSymbolClient:
    """Answers like Alpaca: one request may carry many symbols; response indexed by (symbol, timestamp)."""

    def __init__(self, corrupt=None):
        self.requests, self.corrupt = [], corrupt

    def get_stock_bars(self, request):
        symbols = request.symbol_or_symbols if isinstance(request.symbol_or_symbols, list) else [request.symbol_or_symbols]
        timeframe = str(request.timeframe.unit_value.value if hasattr(request.timeframe, "unit_value") else request.timeframe)
        name = {"Day": "1Day", "Minute": {1: "1Min", 5: "5Min", 15: "15Min"}}
        key = "1Day" if "Day" in timeframe else name["Minute"][request.timeframe.amount_value]
        self.requests.append((tuple(symbols), key))
        start, end = pd.Timestamp(request.start, tz="UTC"), pd.Timestamp(request.end, tz="UTC")
        parts = []
        for symbol in symbols:
            bars = _bars(symbol, key).copy()
            bars = bars[(bars.index >= start) & (bars.index < end)].copy()
            if symbol == self.corrupt and key == "5Min":
                bars.iloc[5, bars.columns.get_loc("high")] = 0.01
            bars["symbol"] = symbol
            parts.append(bars.rename_axis("timestamp").reset_index())
        frame = pd.concat(parts).set_index(["symbol", "timestamp"])
        return type("Bars", (), {"df": frame})()


def _engine(monkeypatch, client, cache=None):
    monkeypatch.setattr(mtf, "resolve_feed", lambda mode: (mtf.FEEDS["sip"], END.to_pydatetime()))
    engine = mtf.MultiTimeframeDataEngine.__new__(mtf.MultiTimeframeDataEngine)
    engine.client, engine.cache = client, cache
    return engine


def test_fifty_symbols_use_one_request_per_timeframe(monkeypatch):
    client = MultiSymbolClient()
    engine = _engine(monkeypatch, client)
    data, errors = engine.get_all_timeframes_many(SYMBOLS, daily_days=400, hourly_days=40, fifteen_min_days=20,
                                                  five_min_days=20, one_min_days=5, mode="historical")
    assert not errors
    assert len(client.requests) == 4                                  # 1D, 15Min, 5Min, 1Min for all 50
    assert all(len(symbols) == 50 for symbols, _ in client.requests)
    assert set(data) == set(SYMBOLS)
    for tf in ("1D", "4H", "1H", "15Min", "5Min", "1Min"):
        assert not data["S07"][tf].empty


def test_batched_data_equals_single_symbol_data(monkeypatch):
    batched = _engine(monkeypatch, MultiSymbolClient()).fetch_bars_many(SYMBOLS[:10], "5Min", 20, "historical")[0]
    for symbol in ("S00", "S09"):
        single = _engine(monkeypatch, MultiSymbolClient()).fetch_bars(symbol, "5Min", 20, "historical")
        pd.testing.assert_frame_equal(batched[symbol], single, check_freq=False)
        assert batched[symbol]["close"].iloc[0] != batched["S01"]["close"].iloc[0] or symbol == "S01"


def test_batch_size_splits_requests(monkeypatch):
    client = MultiSymbolClient()
    engine = _engine(monkeypatch, client)
    monkeypatch.setattr(mtf, "CONFIG", {**mtf.CONFIG, "requests": {"batch_size": 20, "requests_per_minute": 180}})
    engine.fetch_bars_many(SYMBOLS, "1D", 400, "historical")
    assert [len(symbols) for symbols, _ in client.requests] == [20, 20, 10]


def test_one_corrupt_symbol_does_not_stop_the_others(monkeypatch):
    client = MultiSymbolClient(corrupt="S13")
    data, errors = _engine(monkeypatch, client).get_all_timeframes_many(
        SYMBOLS, daily_days=400, hourly_days=40, fifteen_min_days=20, five_min_days=20, one_min_days=5, mode="historical")
    assert set(errors) == {"S13"}
    assert len(data) == 49


def test_cached_second_run_makes_no_requests(monkeypatch, tmp_path):
    cache = BarCache(root=tmp_path, clock=lambda: (END + pd.Timedelta("1h")).to_pydatetime())
    client = MultiSymbolClient()
    engine = _engine(monkeypatch, client, cache)
    engine.fetch_bars_many(SYMBOLS, "5Min", 20, "historical")
    first = len(client.requests)
    engine.fetch_bars_many(SYMBOLS, "5Min", 20, "historical")
    assert first == 1 and len(client.requests) == 1


def test_scan_of_fifty_symbols(monkeypatch):
    import analysis.universe_scan as universe_scan

    client = MultiSymbolClient(corrupt="S20")
    engine = _engine(monkeypatch, client)
    original = engine.get_all_timeframes_many
    monkeypatch.setattr(engine, "get_all_timeframes_many", lambda symbols, mode: original(
        symbols, daily_days=400, hourly_days=40, fifteen_min_days=20, five_min_days=20, one_min_days=5, mode=mode))
    rows, seconds, requests = scan(engine, SYMBOLS, mode="historical")
    assert len(rows) == 50 and requests == 4
    assert [row["action"] for row in rows if row["symbol"] == "S20"] == ["DATA ERROR"]
    assert all(row["action"] in {"LONG", "SHORT", "WAIT"} for row in rows if row["symbol"] != "S20")
    assert seconds < 60


@pytest.mark.throttle
def test_throttle_spaces_requests(monkeypatch):
    sleeps = []
    monkeypatch.setattr(mtf.time_module, "sleep", sleeps.append)
    engine = mtf.MultiTimeframeDataEngine.__new__(mtf.MultiTimeframeDataEngine)
    engine._throttle()
    engine._throttle()
    assert len(sleeps) == 1 and 0 < sleeps[0] <= 60 / mtf.CONFIG["requests"]["requests_per_minute"]
