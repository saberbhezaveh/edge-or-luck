"""Live check on real SIP data: aligned 1H/4H bars match the 5Min bars they summarize.

    RUN_NETWORK_TESTS=1 python -m pytest tests/test_network_session_bars.py
"""
import pytest

from data.multi_timeframe import MultiTimeframeDataEngine


@pytest.mark.network
@pytest.mark.parametrize("symbol", ["AAPL", "SPY"])
def test_real_hourly_and_4h_match_5min(symbol):
    engine = MultiTimeframeDataEngine()
    data = engine.get_all_timeframes(symbol, mode="historical")
    five = engine.fetch_bars(symbol, "5Min", days=30, mode="historical")
    hourly, four_hour = data["1H"], data["4H"]

    eastern = hourly.index.tz_convert("America/New_York")
    assert (eastern.strftime("%H:%M").isin(["09:30", "10:30", "11:30", "12:30", "13:30", "14:30", "15:30"])).all()
    assert set(four_hour["bar_start"]) == {"09:30", "13:30"}

    five_eastern = five.tz_convert("America/New_York")
    for day in sorted(set(five_eastern.index.date))[-5:-1]:           # four complete recent sessions
        day_hours = hourly[eastern.date == day]
        for start, row in day_hours.iterrows():
            window = five[(five.index >= start) & (five.index < start + __import__("pandas").Timedelta("1h"))]
            assert row["open"] == pytest.approx(window["open"].iloc[0], rel=1e-6)
            assert row["high"] == pytest.approx(window["high"].max(), rel=1e-6)
            assert row["low"] == pytest.approx(window["low"].min(), rel=1e-6)
            assert row["close"] == pytest.approx(window["close"].iloc[-1], rel=1e-6)
            assert row["volume"] == pytest.approx(window["volume"].sum(), rel=0.01)
