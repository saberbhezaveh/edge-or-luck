import asyncio
import json
import logging
import threading
from types import SimpleNamespace

import pandas as pd
import pytest

import data.stream as stream_module
from data.stream import SDK_LOGGER, MarketStream

OPEN = pd.Timestamp("2026-06-01 13:30", tz="UTC")          # 09:30 ET


class Clock:
    def __init__(self, now):
        self.now = pd.Timestamp(now)

    def __call__(self):
        return self.now.to_pydatetime()


def bar(symbol, minute, price=100.0):
    return SimpleNamespace(symbol=symbol, timestamp=(OPEN + pd.Timedelta(minutes=minute)).to_pydatetime(), open=price,
                           high=price + 1, low=price - 1, close=price + 0.5, volume=1000.0, trade_count=10.0, vwap=price)


class FakeAlpacaStream:
    """Plays a scripted session through the handlers, like StockDataStream.run would."""

    def __init__(self, script, block=False):
        self.script, self.block = script, block
        self.handlers = {}
        self.subscribed = {}
        self.stopped = threading.Event()

    def _sub(self, kind, handler, *symbols):
        self.handlers[kind] = handler
        self.subscribed[kind] = symbols

    subscribe_bars = lambda self, h, *s: self._sub("bars", h, *s)
    subscribe_quotes = lambda self, h, *s: self._sub("quotes", h, *s)
    subscribe_trades = lambda self, h, *s: self._sub("trades", h, *s)

    def run(self):
        sdk = logging.getLogger(SDK_LOGGER)
        for kind, payload in self.script:
            if kind == "log":
                sdk.log(payload[0], payload[1])
            else:
                asyncio.run(self.handlers[kind](payload))
        if self.block:
            self.stopped.wait(5)

    def stop(self):
        self.stopped.set()


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setattr(stream_module, "STREAM", {**stream_module.STREAM, "dir": str(tmp_path),
                                                  "status_every_seconds": 3600, "flush_every_seconds": 3600})
    return tmp_path


def test_symbol_limit_and_live_sip_are_rejected():
    with pytest.raises(ValueError, match="plan limit"):
        MarketStream([f"S{i}" for i in range(31)], stream_factory=lambda: None, quote_symbols=[])
    # 30 bar symbols fit alone, but not with quotes and trades on top (counted per channel)
    MarketStream([f"S{i}" for i in range(30)], stream_factory=lambda: None, quote_symbols=[])
    with pytest.raises(ValueError, match="32 subscriptions"):
        MarketStream([f"S{i}" for i in range(30)], stream_factory=lambda: None, quote_symbols=["S0"])
    default = MarketStream([f"S{i}" for i in range(24)], stream_factory=lambda: None)
    assert default.quote_symbols == []                 # quote symbols must also be streamed for bars
    with pytest.raises(ValueError, match="Algo Trader Plus"):
        MarketStream(["AAPL"], feed_name="sip", stream_factory=lambda: None)


def test_session_is_recorded_with_reconnects_and_coverage(store):
    script = [("log", (logging.INFO, "connecting to wss://stream.data.alpaca.markets/v2/iex"))]
    script += [("bars", bar("AAPL", m)) for m in range(0, 30)]
    script += [("bars", bar("MSFT", m)) for m in range(0, 30, 2)]          # MSFT: every other minute
    script += [("log", (logging.WARNING, "data websocket error, restarting connection: timeout")),
               ("log", (logging.INFO, "connecting to wss://stream.data.alpaca.markets/v2/iex"))]
    script += [("quotes", SimpleNamespace(symbol="AAPL", bid_price=99.9, ask_price=100.1, bid_size=3, ask_size=4,
                                          timestamp=OPEN.to_pydatetime())),
               ("trades", SimpleNamespace(symbol="AAPL", price=100.0, size=5, timestamp=OPEN.to_pydatetime()))]
    clock = Clock(OPEN + pd.Timedelta("30min"))
    fake = FakeAlpacaStream(script)
    stream = MarketStream(["aapl", "MSFT"], stream_factory=lambda: fake, clock=clock, quote_symbols=["AAPL"])

    report = stream.run()
    stream_started = pd.Timestamp(stream.started_at)

    assert fake.subscribed["bars"] == ("AAPL", "MSFT")
    assert fake.subscribed["quotes"] == ("AAPL",) and fake.subscribed["trades"] == ("AAPL",)
    assert stream.connect_attempts == 2 and len(stream.disconnects) == 1
    assert stream.counts == {"bars": 45, "quotes": 1, "trades": 1}
    assert stream.quotes["AAPL"].spread == pytest.approx(0.2)
    assert stream.quotes["AAPL"].spread_bps == pytest.approx(20.0)
    assert len(stream.latest_bars("AAPL")) == 30

    saved = pd.read_parquet(store / "2026-06-01" / "bars_iex.parquet")
    assert len(saved) == 45
    health = json.loads((store / "2026-06-01" / "health.json").read_text())
    assert health["connect_attempts"] == 2 and len(health["disconnects"]) == 1
    assert stream_started == clock.now
    # started 30 minutes after the open, so nothing is expected yet -> coverage None; check with an earlier start
    stream.started_at = OPEN
    report = stream.health_report()
    assert report["symbols"]["AAPL"] == {"expected_minutes": 30, "bars": 30, "coverage": 1.0}
    assert report["symbols"]["MSFT"]["coverage"] == 0.5


def test_flush_appends_without_duplicates(store):
    clock = Clock(OPEN + pd.Timedelta("10min"))
    stream = MarketStream(["AAPL"], stream_factory=lambda: None, clock=clock)
    for minute in range(5):
        asyncio.run(stream.on_bar(bar("AAPL", minute)))
    assert stream.flush() == 5
    for minute in range(3, 8):                                           # overlaps minutes 3 and 4
        asyncio.run(stream.on_bar(bar("AAPL", minute, price=101)))
    stream.flush()
    saved = pd.read_parquet(store / "2026-06-01" / "bars_iex.parquet")
    assert len(saved) == 8
    assert saved.set_index("timestamp").loc[OPEN + pd.Timedelta("3min"), "open"] == 101


def test_stale_symbols_only_during_the_session(store):
    clock = Clock(OPEN + pd.Timedelta("20min"))
    stream = MarketStream(["AAPL", "COST"], stream_factory=lambda: None, clock=clock)
    asyncio.run(stream.on_bar(bar("AAPL", 19)))
    asyncio.run(stream.on_bar(bar("COST", 5)))
    assert stream.stale_symbols() == ["COST"]
    assert stream.stale_symbols(now=pd.Timestamp("2026-06-01 21:00", tz="UTC")) == []      # after the close


def test_run_stops_at_the_requested_time(store):
    clock = Clock(OPEN)
    fake = FakeAlpacaStream([("bars", bar("AAPL", 0))], block=True)
    stream = MarketStream(["AAPL"], stream_factory=lambda: fake, clock=clock)
    threading.Timer(0.3, lambda: setattr(clock, "now", OPEN + pd.Timedelta("2h"))).start()
    stream.run(until=OPEN + pd.Timedelta("1h"))
    assert fake.stopped.is_set()
    assert (store / "2026-06-01" / "health.json").exists()


def test_fatal_server_error_stops_instead_of_reconnecting_forever(store):
    script = [("log", (logging.INFO, "connecting to wss://stream.data.alpaca.markets/v2/iex")),
              ("log", (logging.ERROR, "error: symbol limit exceeded (405)"))]
    fake = FakeAlpacaStream(script, block=True)
    stream = MarketStream(["AAPL"], stream_factory=lambda: fake, clock=Clock(OPEN))
    report = stream.run(until=OPEN + pd.Timedelta("6h"))
    assert fake.stopped.is_set()
    assert "symbol limit exceeded" in report["fatal_error"]
    assert stream.disconnects == []
