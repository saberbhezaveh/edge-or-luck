"""Live check: FRED really serves VIXCLS, and the series looks like the VIX.

    RUN_NETWORK_TESTS=1 python -m pytest tests/test_network_fred.py
"""
import pandas as pd
import pytest

from core.config import CONFIG
from data import fred

VIX = CONFIG["regime"]["vix"]


@pytest.mark.network
def test_fred_serves_the_volatility_index():
    series = fred.fetch(VIX["series"])
    assert len(series) > 5000                                  # VIXCLS starts in 1990
    assert series.index.is_monotonic_increasing and series.index.tz is not None
    assert series.notna().all()
    # The VIX has never closed below 8 or above 90; anything outside that is a parsing bug.
    assert 8.0 < series.min() and series.max() < 90.0
    age = (pd.Timestamp.now(tz="UTC") - series.index[-1]).days
    assert age < 10, f"the newest {VIX['series']} observation is {age} days old"


@pytest.mark.network
def test_todays_close_is_never_read_during_todays_session():
    """The rule the whole module exists for, against the real series."""
    series = fred.fetch(VIX["series"])
    last = series.index[-1]
    mid_session = last.tz_convert("America/New_York").normalize() + pd.Timedelta(hours=11)
    reading = fred.as_of(series, mid_session.tz_convert("UTC"))
    assert reading is not None
    assert reading["observed_on"] < last.tz_convert("America/New_York").date().isoformat()
