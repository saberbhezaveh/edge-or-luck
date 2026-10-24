"""Shared test setup: project import path, offline guard and fixture data."""
import os
import socket
import sys
from pathlib import Path

import pandas as pd
import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).resolve().parent / "fixtures"

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

if os.getenv("RUN_NETWORK_TESTS") == "1":
    # Network tests need the real keys from the project .env.
    from dotenv import load_dotenv

    load_dotenv(PROJECT_ROOT / ".env", override=True)
else:
    # Offline tests never use real keys.
    os.environ.setdefault("ALPACA_API_KEY", "test-key")
    os.environ.setdefault("ALPACA_SECRET_KEY", "test-secret")


def pytest_collection_modifyitems(config, items):
    if os.getenv("RUN_NETWORK_TESTS") == "1":
        return
    skip = pytest.mark.skip(reason="network test; set RUN_NETWORK_TESTS=1 to run")
    for item in items:
        if "network" in item.keywords:
            item.add_marker(skip)


# Placeholder tickers the tests trade. An unmapped symbol is refused outright
# (data/sector_map.py), which is right for a live trade and merely noise here,
# so the test universe declares its own names instead of forty call sites
# passing a sector by hand. "ZZZZ" is deliberately left out: it is what
# test_sector_map.py uses to prove the refusal still fires.
TEST_SYMBOLS = {
    "TEST": "Technology", "OTHER": "Energy", "SOMETHINGELSE": "Utilities",
    "MIDDLE": "Technology", "FAR": "Technology", "AMD": "Technology",
}


@pytest.fixture(autouse=True)
def test_universe_has_sectors():
    from data import sector_map

    rows = sector_map.load()
    added = {symbol: {"symbol": symbol, "sector": sector, "kind": "stock",
                      "source": "test fixture", "as_of": "2026-09-25"}
             for symbol, sector in TEST_SYMBOLS.items() if symbol not in rows}
    rows.update(added)
    yield
    for symbol in added:
        rows.pop(symbol, None)


@pytest.fixture(autouse=True)
def a_calendar_that_has_been_looked_at(tmp_path, monkeypatch):
    """A current, empty-of-nearby-events calendar for tests that are not about it.

    The shipped data/events.csv starts EXPIRED on purpose, which refuses every
    trade -- correct in production, and noise in a test about sector caps.
    tests/test_event_blackout.py points at its own files to exercise the real
    states, including the stale one.
    """
    import risk.event_blackout as blackout
    from datetime import date, timedelta

    far = date.today() + timedelta(days=3650)
    # In its own folder: tmp_path is where tests look for the files they made,
    # and a fixture's calendar turning up in a glob for "*.csv" is a bug that
    # looks like a failure of the code under test.
    folder = tmp_path / "fixture_calendar"
    folder.mkdir(exist_ok=True)
    path = folder / "events.csv"
    path.write_text("kind,date,time_et,scope,source,valid_until\n"
                    f"FOMC,{far},14:00,MARKET,test fixture,{date.today() + timedelta(days=365)}\n")
    monkeypatch.setattr(blackout, "EVENT_FILE", path)


@pytest.fixture(autouse=True)
def isolated_kill_switch(tmp_path, monkeypatch):
    """Point the kill switch at a temp file.

    Without this, engaging the real switch would turn the whole suite red, and
    a test could delete Saber's engaged switch from under a running system.
    """
    import risk.kill_switch as kill_switch

    monkeypatch.setattr(kill_switch, "SWITCH",
                        {**kill_switch.SWITCH, "file": str(tmp_path / "KILL_SWITCH")})


#: The only host an offline test may talk to, and only when it says so: a
#: server it started itself, in this process, on the loopback interface. That
#: reaches nothing outside this machine, which is what the guard below is for.
LOOPBACK = ("127.0.0.1", "::1", "localhost")


def _is_loopback(address):
    try:
        return address[0] in LOOPBACK
    except (TypeError, IndexError, KeyError):
        return False


@pytest.fixture(autouse=True)
def no_network(request, monkeypatch):
    """Fail fast if a non-network test tries to open a connection.

    A test marked `loopback` may reach a server it started on 127.0.0.1 and
    may still reach nothing else -- the guard is narrowed for it rather than
    turned off, because "this test needed a socket" has never been a reason to
    let a test reach the internet.
    """
    if "network" in request.keywords:
        return
    here = "loopback" in request.keywords

    def guard(address=None, *args, **kwargs):
        if here and _is_loopback(address):
            return _connect(address, *args, **kwargs)
        raise RuntimeError("Network access attempted in an offline test")

    def guard_method(self, address=None, *args, **kwargs):
        if here and _is_loopback(address):
            return _connect_method(self, address, *args, **kwargs)
        raise RuntimeError("Network access attempted in an offline test")

    _connect, _connect_method = socket.create_connection, socket.socket.connect
    monkeypatch.setattr(socket.socket, "connect", guard_method)
    monkeypatch.setattr(socket, "create_connection", guard)


def load_bars(name):
    frame = pd.read_csv(FIXTURES / name, index_col="timestamp")
    frame.index = pd.to_datetime(frame.index, utc=True)
    return frame


@pytest.fixture
def daily_bars():
    return load_bars("bars_1d_uptrend.csv")


@pytest.fixture
def hourly_bars():
    return load_bars("bars_1h_rth.csv")


@pytest.fixture
def five_min_bars():
    return load_bars("bars_5min_rth.csv")


@pytest.fixture(autouse=True)
def no_request_throttle(request, monkeypatch):
    """Offline tests never wait between fake requests."""
    if "network" in request.keywords or request.node.get_closest_marker("throttle"):
        return
    from data.multi_timeframe import MultiTimeframeDataEngine

    monkeypatch.setattr(MultiTimeframeDataEngine, "_throttle", lambda self: None)


# ---------------------------------------------------------------- synthetic frames

def rth_index(sessions, freq, start="2026-06-01"):
    """RTH timestamps on real trading days, like the committed fixtures."""
    from data.market_calendar import rules_calendar

    calendar = rules_calendar()
    stamps = []
    for day in calendar.trading_days(start, "2026-12-31")[:sessions]:
        session = calendar.session(day)
        bars = pd.date_range(session.open, session.close, freq=freq, inclusive="left")
        stamps.extend(bars.tz_convert("UTC"))
    return pd.DatetimeIndex(stamps, name="timestamp")


def frame_from_close(index, close):
    """A minimal OHLCV frame around a close series."""
    import numpy as np

    close = pd.Series(np.asarray(close, dtype=float), index=index)
    return pd.DataFrame(
        {
            "open": close.shift(1).fillna(close.iloc[0]),
            "high": close * 1.001,
            "low": close * 0.999,
            "close": close,
            "volume": 1_000_000.0,
        },
        index=index,
    )
