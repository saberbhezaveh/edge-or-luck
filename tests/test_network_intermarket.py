"""Live check: every configured intermarket series really exists and is sane.

    RUN_NETWORK_TESTS=1 python -m pytest tests/test_network_intermarket.py

These ids cannot be verified offline, and a FRED series that was discontinued
returns something that parses but means nothing. The curve is also checked
against FRED's own published 10y-2y spread, which is an independent answer to
the same question.
"""
import pandas as pd
import pytest

from analysis.intermarket import yield_curve
from core.config import CONFIG
from data import fred

SERIES = dict(CONFIG["intermarket"]["series"])
FRED_SERIES = {name: spec for name, spec in SERIES.items() if spec["source"] == "fred"}
# Ranges wide enough that only a wrong or dead series falls outside them.
SANE = {"two_year": (0.0, 20.0), "ten_year": (0.5, 20.0),
        "dollar": (50.0, 200.0), "oil": (-40.0, 250.0)}


@pytest.mark.network
@pytest.mark.parametrize("name", sorted(FRED_SERIES))
def test_the_series_exists_and_is_still_published(name):
    spec = FRED_SERIES[name]
    series = fred.fetch(spec["id"])
    assert len(series) > 1000, f"{spec['id']} returned only {len(series)} observations"
    low, high = SANE[name]
    assert low <= series.min() and series.max() <= high, f"{spec['id']} is outside a sane range"
    age = (pd.Timestamp.now(tz="UTC") - series.index[-1]).days
    assert age < 30, f"{spec['id']} has not been updated for {age} days -- discontinued?"


@pytest.mark.network
def test_our_curve_matches_the_one_fred_publishes():
    """An independent answer to the same question, from the same source."""
    at = pd.Timestamp.now(tz="UTC")
    ours = yield_curve(fred.fetch("DGS2"), fred.fetch("DGS10"), at)
    published = fred.as_of(fred.fetch("T10Y2Y"), at)
    assert published is not None
    assert ours["yield_curve_bps"] == pytest.approx(published["value"] * 100.0, abs=2.0)
