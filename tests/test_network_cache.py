"""Live check that the bar cache saves real Alpaca requests.

    RUN_NETWORK_TESTS=1 python -m pytest tests/test_network_cache.py
"""
import pandas as pd
import pytest

from data.bar_cache import BarCache
from data.multi_timeframe import MultiTimeframeDataEngine


@pytest.mark.network
@pytest.mark.parametrize(("timeframe", "days"), [("1D", 60), ("5Min", 5)])
def test_second_run_makes_no_alpaca_request(tmp_path, timeframe, days):
    engine = MultiTimeframeDataEngine(cache=BarCache(root=tmp_path))
    calls = []
    original = engine.client.get_stock_bars
    engine.client.get_stock_bars = lambda request: calls.append(request) or original(request)

    first = engine.fetch_bars("AAPL", timeframe, days=days, mode="historical")
    second = engine.fetch_bars("AAPL", timeframe, days=days, mode="historical")

    assert len(first) > 0
    assert len(calls) == 1
    pd.testing.assert_frame_equal(first.drop(columns=["is_current_bar", "is_partial", "is_complete"]),
                                  second.drop(columns=["is_current_bar", "is_partial", "is_complete"]),
                                  check_freq=False)
