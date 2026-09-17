"""Live market data over Alpaca's WebSocket: minute bars, quotes and trades.

    python data/stream.py --symbols AAPL MSFT SPY          # until today's close
    python data/stream.py --until-close                    # [history] universe, capped to the plan limit

Reconnects automatically (Alpaca SDK back-off, plus a reconnect when no data
arrives for data_timeout_seconds). Keeps the latest quote, trade and a rolling
buffer of minute bars per symbol, writes the bars to disk every few minutes,
and at the end writes a health report: uptime, reconnects, and for each symbol
how many of the session's minute bars actually arrived.
"""
import argparse
import asyncio
import json
import logging
import os
import sys
import threading
import time
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.config import CONFIG, project_path
from data.market_calendar import EASTERN, get_calendar

log = logging.getLogger("data.stream")

STREAM = CONFIG["stream"]
SDK_LOGGER = "alpaca.data.live.websocket"


@dataclass
class QuoteState:
    bid: float
    ask: float
    bid_size: float
    ask_size: float
    timestamp: pd.Timestamp

    @property
    def mid(self):
        return (self.bid + self.ask) / 2

    @property
    def spread(self):
        return self.ask - self.bid

    @property
    def spread_bps(self):
        return self.spread / self.mid * 10_000 if self.mid > 0 else float("nan")


class _ConnectionCounter(logging.Handler):
    """Counts SDK connection attempts and errors from its log records."""

    def __init__(self, monitor):
        super().__init__(level=logging.INFO)
        self.monitor = monitor

    def emit(self, record):
        message = record.getMessage()
        lowered = message.lower()
        if any(text in lowered for text in STREAM["fatal_errors"]):
            self.monitor.on_fatal(message)
            return
        if message.startswith("connecting to"):
            self.monitor.on_connect_attempt()
        elif "restarting connection" in message or "reconnecting" in message or record.levelno >= logging.ERROR:
            self.monitor.on_disconnect(message)


class MarketStream:
    def __init__(self, symbols, feed_name=None, stream_factory=None, clock=None, quote_symbols=None):
        data = CONFIG["data"]
        self.feed_name = (feed_name or data["live_feed"]).lower()
        limit = STREAM["max_subscriptions"][data["subscription"]]
        self.symbols = list(dict.fromkeys(symbol.upper() for symbol in symbols))
        if not self.symbols:
            raise ValueError("No symbols to stream")
        wanted = STREAM["quote_trade_symbols"] if quote_symbols is None else quote_symbols
        self.quote_symbols = [s for s in dict.fromkeys(q.upper() for q in wanted) if s in self.symbols]
        used = len(self.symbols) + 2 * len(self.quote_symbols)
        if used > limit:
            raise ValueError(
                f"{len(self.symbols)} bar symbols + {len(self.quote_symbols)} quote/trade symbols x2 = {used} "
                f"subscriptions, above the {data['subscription']} plan limit of {limit}"
            )
        self.fatal_error = None
        if self.feed_name == "sip" and data["subscription"] == "basic":
            raise ValueError("Real-time SIP streaming needs Algo Trader Plus; set live_feed = \"iex\".")

        self.clock = clock or (lambda: datetime.now(timezone.utc))
        self.stream_factory = stream_factory or self._alpaca_stream
        self.bars = {symbol: deque(maxlen=STREAM["bar_buffer"]) for symbol in self.symbols}
        self.quotes, self.trades = {}, {}
        self.counts = defaultdict(int)
        self.connect_attempts = 0
        self.disconnects = []
        self.started_at = None
        self.last_message_at = None
        self._unflushed = []
        self._lock = threading.Lock()
        self.stream = None

    # ------------------------------------------------------------ SDK wiring
    def _alpaca_stream(self):
        from alpaca.data.enums import DataFeed
        from alpaca.data.live import StockDataStream
        from dotenv import load_dotenv

        load_dotenv(PROJECT_ROOT / ".env")
        return StockDataStream(
            os.getenv("ALPACA_API_KEY"), os.getenv("ALPACA_SECRET_KEY"),
            feed={"iex": DataFeed.IEX, "sip": DataFeed.SIP}[self.feed_name],
            data_timeout=STREAM["data_timeout_seconds"],
        )

    def on_connect_attempt(self):
        self.connect_attempts += 1
        log.info("Stream connection attempt %d", self.connect_attempts)

    def on_fatal(self, message):
        if self.fatal_error is None:
            self.fatal_error = message[:200]
            log.error("Stream stopped: %s (retrying cannot fix this; check the plan limits in [stream])", message[:200])

    def on_disconnect(self, message):
        self.disconnects.append((pd.Timestamp(self.clock()), message[:200]))
        log.warning("Stream disconnected (%d so far): %s", len(self.disconnects), message[:200])

    # ------------------------------------------------------------ handlers
    def _touch(self, kind):
        with self._lock:
            self.counts[kind] += 1
            self.last_message_at = pd.Timestamp(self.clock())

    async def on_bar(self, bar):
        row = {"symbol": bar.symbol.upper(), "timestamp": pd.Timestamp(bar.timestamp).tz_convert("UTC"),
               "open": bar.open, "high": bar.high, "low": bar.low, "close": bar.close,
               "volume": bar.volume, "trade_count": bar.trade_count, "vwap": bar.vwap}
        with self._lock:
            self.bars[row["symbol"]].append(row)
            self._unflushed.append(row)
        self._touch("bars")

    async def on_quote(self, quote):
        self.quotes[quote.symbol.upper()] = QuoteState(quote.bid_price, quote.ask_price, quote.bid_size,
                                                       quote.ask_size, pd.Timestamp(quote.timestamp))
        self._touch("quotes")

    async def on_trade(self, trade):
        self.trades[trade.symbol.upper()] = (trade.price, trade.size, pd.Timestamp(trade.timestamp))
        self._touch("trades")

    # ------------------------------------------------------------ views
    def latest_bars(self, symbol):
        with self._lock:
            rows = list(self.bars[symbol.upper()])
        if not rows:
            return pd.DataFrame(columns=["open", "high", "low", "close", "volume", "trade_count", "vwap"])
        return pd.DataFrame(rows).drop(columns="symbol").set_index("timestamp").sort_index()

    def stale_symbols(self, now=None):
        """Symbols with no minute bar for stale_symbol_minutes while the market is open."""
        now = pd.Timestamp(now or self.clock())
        if not get_calendar().is_open(now):
            return []
        limit = pd.Timedelta(minutes=STREAM["stale_symbol_minutes"])
        session_open = pd.Timestamp(get_calendar().session(now.tz_convert(EASTERN).date()).open)
        stale = []
        for symbol in self.symbols:
            last = self.bars[symbol][-1]["timestamp"] if self.bars[symbol] else session_open
            if now - max(last, session_open) > limit + pd.Timedelta("1min"):
                stale.append(symbol)
        return stale

    def status_line(self):
        age = (pd.Timestamp(self.clock()) - self.last_message_at).total_seconds() if self.last_message_at is not None else None
        stale = self.stale_symbols()
        return (f"stream {self.feed_name} | symbols {len(self.symbols)} | bars {self.counts['bars']} | quotes "
                f"{self.counts['quotes']} | trades {self.counts['trades']} | connections {self.connect_attempts} | "
                f"disconnects {len(self.disconnects)} | last message {'-' if age is None else f'{age:.0f}s ago'}"
                + (f" | no recent bars: {', '.join(stale)}" if stale else ""))

    # ------------------------------------------------------------ persistence
    def _day_dir(self, when=None):
        day = pd.Timestamp(when or self.clock()).tz_convert(EASTERN).date()
        return project_path(STREAM["dir"]) / day.isoformat()

    def flush(self):
        with self._lock:
            rows, self._unflushed = self._unflushed, []
        if not rows:
            return 0
        folder = self._day_dir()
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"bars_{self.feed_name}.parquet"
        frame = pd.DataFrame(rows)
        if path.exists():
            frame = pd.concat([pd.read_parquet(path), frame])
        frame = frame.drop_duplicates(["symbol", "timestamp"], keep="last").sort_values(["symbol", "timestamp"])
        temp = path.with_suffix(".tmp")
        frame.to_parquet(temp, index=False)
        os.replace(temp, path)
        return len(rows)

    def health_report(self, day=None):
        """Per-symbol completeness of today's minute bars against the session's expected minutes."""
        calendar = get_calendar()
        now = pd.Timestamp(self.clock())
        day = day or now.tz_convert(EASTERN).date()
        session = calendar.session(day)
        path = self._day_dir(now) / f"bars_{self.feed_name}.parquet"
        stored = pd.read_parquet(path) if path.exists() else pd.DataFrame(columns=["symbol", "timestamp"])
        report = {"date": str(day), "feed": self.feed_name, "started_at": str(self.started_at),
                  "ended_at": str(now), "connect_attempts": self.connect_attempts,
                  "disconnects": [[str(t), m] for t, m in self.disconnects],
                  "fatal_error": self.fatal_error,
                  "subscriptions": {"bars": self.symbols, "quotes_trades": self.quote_symbols},
                  "messages": dict(self.counts), "symbols": {}}
        if session is None:
            report["note"] = "market closed"
            return report
        start = max(pd.Timestamp(session.open), pd.Timestamp(self.started_at or session.open).ceil("1min"))
        end = min(pd.Timestamp(session.close), now.floor("1min"))
        expected = max(0, int((end - start) / pd.Timedelta("1min")))
        for symbol in self.symbols:
            times = pd.to_datetime(stored.loc[stored["symbol"] == symbol, "timestamp"], utc=True)
            received = int(((times >= start) & (times < end)).sum())
            report["symbols"][symbol] = {"expected_minutes": expected, "bars": received,
                                         "coverage": round(received / expected, 3) if expected else None}
        return report

    def write_health(self):
        report = self.health_report()
        folder = self._day_dir()
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / "health.json"
        path.write_text(json.dumps(report, indent=2))
        return path, report

    # ------------------------------------------------------------ run
    def run(self, until=None):
        """Stream until `until` (UTC) or Ctrl+C; always flushes and writes the health report."""
        sdk_logger = logging.getLogger(SDK_LOGGER)
        sdk_logger.setLevel(logging.INFO)
        counter = _ConnectionCounter(self)
        sdk_logger.addHandler(counter)

        self.stream = self.stream_factory()
        self.stream.subscribe_bars(self.on_bar, *self.symbols)
        if self.quote_symbols:
            self.stream.subscribe_quotes(self.on_quote, *self.quote_symbols)
            self.stream.subscribe_trades(self.on_trade, *self.quote_symbols)
        self.started_at = pd.Timestamp(self.clock())

        worker = threading.Thread(target=self.stream.run, name="alpaca-stream", daemon=True)
        worker.start()
        last_status = last_flush = time.monotonic()
        try:
            while worker.is_alive():
                if self.fatal_error:
                    break
                if until is not None and pd.Timestamp(self.clock()) >= pd.Timestamp(until):
                    log.info("Session end reached; stopping stream")
                    break
                time.sleep(1)
                if time.monotonic() - last_status >= STREAM["status_every_seconds"]:
                    log.info(self.status_line())
                    last_status = time.monotonic()
                if time.monotonic() - last_flush >= STREAM["flush_every_seconds"]:
                    self.flush()
                    last_flush = time.monotonic()
            else:
                log.error("Stream thread ended unexpectedly")
        except KeyboardInterrupt:
            log.info("Stopped by user")
        finally:
            try:
                self.stream.stop()
            except Exception as error:  # the loop may already be closed
                log.debug("stream.stop(): %s", error)
            worker.join(timeout=10)
            self.flush()
            sdk_logger.removeHandler(counter)
            path, report = self.write_health()
            log.info(self.status_line())
            log.info(f"Health report: {path}")
        return report


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--symbols", nargs="+")
    parser.add_argument("--until-close", action="store_true", help="stop at today's market close")
    args = parser.parse_args()

    symbols = args.symbols or list(CONFIG["history"]["symbols"])[:STREAM["bar_symbols"]]
    calendar = get_calendar()
    now = pd.Timestamp.now(tz="UTC")
    session = calendar.session(now.tz_convert(EASTERN).date())
    until = None
    if args.until_close:
        if session is None or now >= pd.Timestamp(session.close):
            log.warning("The market is closed today or already closed; streaming until Ctrl+C instead")
        else:
            until = pd.Timestamp(session.close) + pd.Timedelta("2min")      # let the last minute bar arrive
    stream = MarketStream(symbols)
    log.info(f"Streaming bars for {len(stream.symbols)} symbols, quotes/trades for {len(stream.quote_symbols)} "
             f"({', '.join(stream.quote_symbols) or 'none'}) on {stream.feed_name}"
             + (f" until {until.tz_convert(EASTERN):%H:%M} ET" if until is not None else " (Ctrl+C to stop)"))
    report = stream.run(until=until)
    if report.get("fatal_error"):
        raise SystemExit(f"Stream failed: {report['fatal_error']}")
    covered = [v["coverage"] for v in report.get("symbols", {}).values() if v["coverage"] is not None]
    if covered:
        log.info(f"Minute-bar coverage: min {min(covered):.1%}, median {pd.Series(covered).median():.1%} "
                 f"| disconnects {len(report['disconnects'])}")


if __name__ == "__main__":
    from core.logging_setup import run_main

    run_main(main, "stream")
