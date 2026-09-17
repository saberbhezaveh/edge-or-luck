"""Regenerate the synthetic market-data fixtures (deterministic, seed-based).

    python tests/fixtures/make_fixtures.py

The CSVs are committed so tests never need the network. Prices are synthetic,
not real AAPL data: a steady uptrend for daily bars and RTH-only intraday bars.
"""
from pathlib import Path

import sys

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

from data.market_calendar import rules_calendar  # noqa: E402


def _ohlcv(index, drift, seed, start=100.0, vol=0.01):
    rng = np.random.default_rng(seed)
    close = start * np.exp(np.cumsum(rng.normal(drift, vol, len(index))))
    open_ = np.r_[close[0], close[:-1]]
    high = np.maximum(open_, close) * (1 + rng.uniform(0.0005, 0.004, len(index)))
    low = np.minimum(open_, close) * (1 - rng.uniform(0.0005, 0.004, len(index)))
    volume = rng.integers(200_000, 2_000_000, len(index)).astype(float)
    frame = pd.DataFrame(
        {"open": open_, "high": high, "low": low, "close": close, "volume": volume,
         "trade_count": (volume / 100).round(), "vwap": (high + low + close) / 3},
        index=index,
    )
    frame.index.name = "timestamp"
    return frame.round(4)


def _rth_index(days, freq):
    """RTH timestamps on real trading days (holidays skipped, early closes honoured)."""
    calendar = rules_calendar()
    stamps = []
    for day in calendar.trading_days("2026-06-01", "2026-12-31")[:days]:
        session = calendar.session(day)
        bars = pd.date_range(session.open, session.close, freq=freq, inclusive="left")
        stamps.extend(bars.tz_convert("UTC"))
    return pd.DatetimeIndex(stamps)


def main():
    daily = pd.bdate_range("2025-01-02", periods=400, tz="UTC") + pd.Timedelta(hours=4)
    _ohlcv(daily, drift=0.002, seed=1).to_csv(HERE / "bars_1d_uptrend.csv")
    _ohlcv(_rth_index(40, "1h"), drift=0.0006, seed=2).to_csv(HERE / "bars_1h_rth.csv")
    _ohlcv(_rth_index(20, "5min"), drift=0.0001, seed=3, vol=0.002).to_csv(HERE / "bars_5min_rth.csv")


if __name__ == "__main__":
    main()
