"""Live check: session VWAP from real 5Min bars equals Alpaca's own daily VWAP.

    RUN_NETWORK_TESTS=1 python -m pytest tests/test_network_vwap.py
"""
import pytest

from data.multi_timeframe import MultiTimeframeDataEngine
from technical.vwap_support import session_vwap


@pytest.mark.network
@pytest.mark.parametrize("symbol", ["SPY", "AAPL", "NVDA"])
def test_end_of_day_vwap_matches_alpaca_daily_bar(symbol):
    engine = MultiTimeframeDataEngine()
    five = engine.fetch_bars(symbol, "5Min", days=20, mode="historical")
    daily = engine.fetch_bars(symbol, "1D", days=20, mode="historical")
    vwap = session_vwap(five)
    five_days = five.index.tz_convert("America/New_York").date
    daily_by_date = {stamp.tz_convert("America/New_York").date(): row for stamp, row in daily.iterrows()}

    checked = 0
    for day in sorted(set(five_days))[:-1]:                       # complete sessions only
        if day not in daily_by_date:
            continue
        session_close_vwap = vwap[five_days == day].iloc[-1]
        # Daily bars include a few pre/post-market prints; RTH-only VWAP must still be within 0.3%.
        assert session_close_vwap == pytest.approx(daily_by_date[day]["vwap"], rel=0.003), f"{symbol} {day}"
        checked += 1
    assert checked >= 5
