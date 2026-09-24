"""The market's own fear gauge -- and the rule that it cannot be read early.

A FRED value dated D is that day's close. During the session of day D it does
not exist yet, so a regime built at 11:00 must read D-1. Without that rule every
backtest that touches a daily series is reading the future.
"""
import json

import numpy as np
import pandas as pd
import pytest

import analysis.market_regime as market_regime
from core.config import CONFIG
from core.text import ordinal
from data import fred

VIX = CONFIG["regime"]["vix"]
MID_SESSION = pd.Timestamp("2026-09-16 15:00", tz="UTC")     # 11:00 ET
AFTER_CLOSE = pd.Timestamp("2026-09-16 21:00", tz="UTC")     # 17:00 ET


def make(values, end="2026-09-16"):
    """`len(values)` business days ending on `end`, in order."""
    dates = pd.bdate_range(end=pd.Timestamp(end), periods=len(values))
    return fred._frame(dates, values)


def rising(count=300, end="2026-09-16"):
    return make(list(np.linspace(10.0, 40.0, count)), end=end)


# ---------------------------------------------------------------- reading FRED

def test_missing_observations_are_dropped_not_carried():
    series = fred._frame(["2026-09-14", "2026-09-15", "2026-09-16"], ["15.0", ".", "17.0"])
    assert len(series) == 2 and series.iloc[-1] == 17.0


def test_the_series_comes_back_in_order():
    series = fred._frame(["2026-09-16", "2026-09-14", "2026-09-15"], [17.0, 15.0, 16.0])
    assert list(series) == [15.0, 16.0, 17.0]


def test_the_csv_endpoint_is_parsed(monkeypatch):
    csv = "observation_date,VIXCLS\n2026-09-15,16.20\n2026-09-16,.\n"

    class Response:
        text = csv
        def raise_for_status(self): pass

    monkeypatch.delenv("FRED_API_KEY", raising=False)
    monkeypatch.setattr(fred.requests, "get", lambda url, **kwargs: Response())
    series = fred.fetch("VIXCLS")
    assert len(series) == 1 and series.iloc[0] == 16.20


def test_the_json_api_is_used_when_a_key_exists(monkeypatch):
    payload = {"observations": [{"date": "2026-09-15", "value": "16.20"},
                                {"date": "2026-09-16", "value": "."}]}

    class Response:
        def raise_for_status(self): pass
        def json(self): return payload

    seen = {}

    def get(url, **kwargs):
        seen["url"] = url
        seen["params"] = kwargs.get("params", {})
        return Response()

    monkeypatch.setattr(fred.requests, "get", get)
    series = fred.fetch("VIXCLS", api_key="secret")
    assert seen["url"] == fred.API_URL and seen["params"]["api_key"] == "secret"
    assert len(series) == 1 and series.iloc[0] == 16.20


def test_an_empty_answer_is_an_error_not_an_empty_series(monkeypatch):
    class Response:
        text = "nothing useful\n"
        def raise_for_status(self): pass

    monkeypatch.delenv("FRED_API_KEY", raising=False)
    monkeypatch.setattr(fred.requests, "get", lambda url, **kwargs: Response())
    with pytest.raises(fred.FredError, match="no observations"):
        fred.fetch("VIXCLS")


# ---------------------------------------------------------------- the cache

def test_the_cache_returns_exactly_what_was_written(tmp_path):
    series = make([15.0, 16.0, 17.0])
    fred.write_cache(tmp_path / "VIXCLS.csv", series)
    pd.testing.assert_series_equal(fred.read_cache(tmp_path / "VIXCLS.csv"), series)


def test_a_fresh_cache_is_used_without_asking_fred(tmp_path, monkeypatch):
    series = make([15.0, 16.0, pd.Timestamp.now(tz="UTC").day * 1.0],
                  end=str(pd.Timestamp.now(tz="UTC").date()))
    path = tmp_path / "VIXCLS.csv"
    fred.write_cache(path, series)
    monkeypatch.setattr(fred, "project_path", lambda name: path)
    called = []
    loaded = fred.series("VIXCLS", "ignored", max_age_days=10,
                         fetcher=lambda name: called.append(name) or make([99.0]))
    assert not called and len(loaded) == len(series)


def test_a_stale_cache_is_refreshed(tmp_path, monkeypatch):
    path = tmp_path / "VIXCLS.csv"
    fred.write_cache(path, make([15.0, 16.0], end="2026-01-05"))
    monkeypatch.setattr(fred, "project_path", lambda name: path)
    loaded = fred.series("VIXCLS", "ignored", max_age_days=5, fetcher=lambda name: make([42.0]))
    assert loaded.iloc[-1] == 42.0
    assert fred.read_cache(path).iloc[-1] == 42.0          # and the refresh was written down


def test_a_failed_refresh_falls_back_to_the_cache(tmp_path, monkeypatch):
    path = tmp_path / "VIXCLS.csv"
    fred.write_cache(path, make([15.0, 16.0], end="2026-01-05"))
    monkeypatch.setattr(fred, "project_path", lambda name: path)

    def broken(name):
        raise RuntimeError("no network")

    assert fred.series("VIXCLS", "ignored", max_age_days=5, fetcher=broken).iloc[-1] == 16.0


def test_no_cache_and_no_network_is_an_error_not_a_silent_gap(tmp_path, monkeypatch):
    monkeypatch.setattr(fred, "project_path", lambda name: tmp_path / "missing.csv")

    def broken(name):
        raise RuntimeError("no network")

    with pytest.raises(fred.FredError, match="could not fetch"):
        fred.series("VIXCLS", "ignored", fetcher=broken)


# ---------------------------------------------------------------- point in time

def test_during_a_session_todays_close_does_not_exist_yet():
    series = make([15.0, 16.0, 17.0])                      # ..., 09-15, 09-16
    assert fred.as_of(series, MID_SESSION)["observed_on"] == "2026-09-15"
    assert fred.as_of(series, AFTER_CLOSE)["observed_on"] == "2026-09-16"


def test_the_moment_a_value_becomes_knowable_is_its_session_close():
    series = make([15.0, 16.0, 17.0])
    assert fred.as_of(series, AFTER_CLOSE)["available_at"] == pd.Timestamp("2026-09-16 20:00", tz="UTC")


def test_before_the_series_begins_there_is_no_reading():
    assert fred.as_of(make([15.0]), pd.Timestamp("2020-01-02 21:00", tz="UTC")) is None


def test_a_naive_moment_is_refused():
    with pytest.raises(fred.FredError, match="naive"):
        fred.usable(make([15.0]), pd.Timestamp("2026-09-16 21:00"))


def test_the_percentile_only_ranks_what_was_already_knowable():
    series = rising(300)
    during = fred.percentile(series, MID_SESSION, 252)
    after = fred.percentile(series, AFTER_CLOSE, 252)
    assert during == 100.0 and after == 100.0              # a rising series is always at its own top
    lower = fred.percentile(series[:-100], AFTER_CLOSE, 252)
    assert lower == 100.0


def test_a_percentile_needs_more_than_one_observation():
    assert fred.percentile(make([15.0]), AFTER_CLOSE, 252) is None


def test_the_percentile_window_is_the_configured_number_of_sessions():
    values = [50.0] + [10.0] * 20 + [30.0]
    series = make(values)
    assert fred.percentile(series, AFTER_CLOSE, len(values)) < 100.0      # the 50 is in the window
    assert fred.percentile(series, AFTER_CLOSE, 5) == 100.0               # it is not


# ---------------------------------------------------------------- in the regime

@pytest.mark.parametrize("percentile, state", [
    (0.0, "LOW"), (20.0, "LOW"), (20.1, "NORMAL"), (79.9, "NORMAL"),
    (80.0, "HIGH"), (94.9, "HIGH"), (95.0, "EXTREME"), (100.0, "EXTREME"), (None, "UNKNOWN"),
])
def test_the_state_is_named_from_the_percentile(percentile, state):
    assert market_regime.vix_state(percentile) == state


def test_the_regime_carries_the_reading_its_date_and_its_percentile():
    reading = market_regime.build_vix(rising(300), AFTER_CLOSE)
    assert reading["vix"] == 40.0 and reading["vix_observed_on"] == "2026-09-16"
    assert reading["vix_percentile"] == 100.0 and reading["vix_state"] == "EXTREME"


def test_without_a_series_the_regime_says_so_instead_of_guessing():
    assert market_regime.build_vix(None)["vix_state"] == "UNKNOWN"
    assert market_regime.build_vix(pd.Series(dtype="float64"))["vix"] is None


def test_a_reading_older_than_the_series_start_is_unknown():
    assert market_regime.build_vix(make([15.0]),
                                   pd.Timestamp("2020-01-02 21:00", tz="UTC"))["vix"] is None


def assets(volatility="NORMAL"):
    return {"SPY": {"bias": "BEARISH", "score": -40.0, "trend": "BEARISH", "momentum": "BEARISH",
                    "volatility_regime": volatility, "complete_bar_timestamp": AFTER_CLOSE}}


def test_the_regime_output_names_where_the_reading_came_from():
    regime = market_regime.build_market_regime(assets(), market_regime.build_vix(rising(), AFTER_CLOSE))
    assert "FRED VIXCLS" in regime["data_sources"] and "2026-09-16" in regime["data_sources"]


def test_vix_is_reported_but_does_not_move_the_regime_label_yet():
    """Reported, not acted on: changing live decisions needs evidence (phase 7)."""
    calm = market_regime.build_vix(make([12.0] * 30 + [11.0]), AFTER_CLOSE)
    afraid = market_regime.build_vix(rising(300), AFTER_CLOSE)
    assert calm["vix_state"] != afraid["vix_state"]
    assert market_regime.build_market_regime(assets(), calm)["market_regime"] == \
           market_regime.build_market_regime(assets(), afraid)["market_regime"]


def test_a_regime_built_without_a_reading_still_works():
    regime = market_regime.build_market_regime(assets())
    assert regime["vix"] is None and regime["vix_state"] == "UNKNOWN"
    assert "FRED" not in regime["data_sources"]


@pytest.mark.parametrize("number, text", [
    (1, "1st"), (2, "2nd"), (3, "3rd"), (4, "4th"), (11, "11th"), (12, "12th"), (13, "13th"),
    (21, "21st"), (22, "22nd"), (43.4, "43rd"), (100, "100th"),
])
def test_a_percentile_reads_like_english(number, text):
    assert ordinal(number) == text


def test_the_reading_is_plain_json_so_it_can_be_recorded():
    regime = market_regime.build_market_regime(assets(), market_regime.build_vix(rising(), AFTER_CLOSE))
    plain = {key: value for key, value in regime.items() if key.startswith("vix")}
    assert json.loads(json.dumps(plain)) == plain
