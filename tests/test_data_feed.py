from datetime import datetime, timedelta, timezone

import pandas as pd
import pytest
from alpaca.data.enums import DataFeed

import data.multi_timeframe as mtf
from data.multi_timeframe import MultiTimeframeDataEngine, resolve_feed

NOW = datetime(2026, 9, 17, 15, 0, tzinfo=timezone.utc)


def _with_data_config(monkeypatch, **changes):
    settings = dict(mtf.DATA_CONFIG)
    settings.update(changes)
    monkeypatch.setattr(mtf, "DATA_CONFIG", settings)


def test_default_live_is_iex_now():
    feed, end = resolve_feed("live", NOW)
    assert feed == DataFeed.IEX and end == NOW


def test_default_historical_is_sip_delayed_on_basic_plan():
    feed, end = resolve_feed("historical", NOW)
    assert feed == DataFeed.SIP
    assert end == NOW - timedelta(minutes=16)


def test_live_sip_requires_paid_plan(monkeypatch):
    _with_data_config(monkeypatch, live_feed="sip", subscription="basic")
    with pytest.raises(ValueError, match="Algo Trader Plus"):
        resolve_feed("live", NOW)


def test_paid_plan_gets_realtime_sip(monkeypatch):
    _with_data_config(monkeypatch, live_feed="sip", subscription="algo_trader_plus")
    assert resolve_feed("live", NOW) == (DataFeed.SIP, NOW)
    assert resolve_feed("historical", NOW) == (DataFeed.SIP, NOW)


def test_unknown_mode_or_feed_is_rejected(monkeypatch):
    with pytest.raises(ValueError):
        resolve_feed("realtime", NOW)
    _with_data_config(monkeypatch, historical_feed="nasdaq")
    with pytest.raises(ValueError, match="Unsupported feed"):
        resolve_feed("historical", NOW)


class _CapturingClient:
    def __init__(self):
        self.requests = []

    def get_stock_bars(self, request):
        self.requests.append(request)
        return type("Bars", (), {"df": pd.DataFrame()})()


@pytest.mark.parametrize(("mode", "expected_feed"), [("live", DataFeed.IEX), ("historical", DataFeed.SIP)])
def test_fetch_bars_sends_the_resolved_feed(mode, expected_feed):
    engine = MultiTimeframeDataEngine.__new__(MultiTimeframeDataEngine)
    engine.client = _CapturingClient()
    engine.fetch_bars("AAPL", "5Min", days=2, mode=mode)
    request = engine.client.requests[0]
    assert request.feed == expected_feed
    end = request.end if request.end.tzinfo else request.end.replace(tzinfo=timezone.utc)
    age = datetime.now(timezone.utc) - end
    assert (age >= timedelta(minutes=16)) == (mode == "historical")


def test_get_all_timeframes_passes_mode_to_every_request():
    engine = MultiTimeframeDataEngine.__new__(MultiTimeframeDataEngine)
    engine.client = _CapturingClient()
    engine.get_all_timeframes("AAPL", mode="historical")
    assert len(engine.client.requests) == 4                    # 1D, 15Min (also feeds 1H and 4H), 5Min, 1Min
    assert {request.feed for request in engine.client.requests} == {DataFeed.SIP}


@pytest.mark.parametrize(("mode", "expected"), [("live", "split"), ("historical", "all")])
def test_requests_ask_for_adjusted_prices(mode, expected):
    engine = MultiTimeframeDataEngine.__new__(MultiTimeframeDataEngine)
    engine.client = _CapturingClient()
    engine.fetch_bars("NVDA", "1D", days=30, mode=mode)
    assert engine.client.requests[0].adjustment.value == expected


def test_unknown_adjustment_is_rejected(monkeypatch):
    _with_data_config(monkeypatch, historical_adjustment="spinoff-ish")
    with pytest.raises(ValueError, match="Unsupported adjustment"):
        mtf.resolve_adjustment("historical")
