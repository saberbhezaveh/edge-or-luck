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
def isolated_kill_switch(tmp_path, monkeypatch):
    """Point the kill switch at a temp file.

    Without this, engaging the real switch would turn the whole suite red, and
    a test could delete Saber's engaged switch from under a running system.
    """
    import risk.kill_switch as kill_switch

    monkeypatch.setattr(kill_switch, "SWITCH",
                        {**kill_switch.SWITCH, "file": str(tmp_path / "KILL_SWITCH")})


@pytest.fixture(autouse=True)
def no_network(request, monkeypatch):
    """Fail fast if a non-network test tries to open a connection."""
    if "network" in request.keywords:
        return

    def guard(*args, **kwargs):
        raise RuntimeError("Network access attempted in an offline test")

    monkeypatch.setattr(socket.socket, "connect", guard)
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
