"""Live checks against Alpaca. Run on a machine with API keys and internet:

    RUN_NETWORK_TESTS=1 python -m pytest tests/test_network_adjustment.py
"""
from datetime import datetime, timezone

import pytest
from alpaca.data.requests import StockBarsRequest
from alpaca.data.timeframe import TimeFrame

from data.multi_timeframe import FEEDS, MultiTimeframeDataEngine, resolve_adjustment

# 10-for-1 splits: NVDA effective 2024-06-10, AVGO effective 2024-07-15.
SPLITS = [("NVDA", "2024-06-10"), ("AVGO", "2024-07-15")]


def _daily_closes(symbol, adjustment):
    engine = MultiTimeframeDataEngine()
    request = StockBarsRequest(
        symbol_or_symbols=symbol,
        timeframe=TimeFrame.Day,
        start=datetime(2024, 5, 20, tzinfo=timezone.utc),
        end=datetime(2024, 8, 1, tzinfo=timezone.utc),
        feed=FEEDS["sip"],
        adjustment=adjustment,
    )
    return engine.client.get_stock_bars(request).df.loc[symbol]["close"]


@pytest.mark.network
@pytest.mark.parametrize(("symbol", "split_day"), SPLITS)
def test_adjusted_bars_have_no_split_jump(symbol, split_day):
    for mode in ("live", "historical"):
        closes = _daily_closes(symbol, resolve_adjustment(mode))
        assert closes.pct_change().abs().max() < 0.25, f"{symbol} {mode} bars still jump around {split_day}"


@pytest.mark.network
@pytest.mark.parametrize(("symbol", "split_day"), SPLITS)
def test_raw_bars_do_show_the_split(symbol, split_day):
    """Proves the check above would catch unadjusted data."""
    closes = _daily_closes(symbol, resolve_adjustment("live").__class__.RAW)
    assert closes.pct_change().abs().max() > 0.8
