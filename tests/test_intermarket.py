"""Rates, the dollar and commodities: context, read the same careful way as the VIX."""
import json

import numpy as np
import pandas as pd
import pytest

import analysis.intermarket as intermarket
import analysis.market_regime as market_regime
from analysis.intermarket import (FALLING, FLAT, INVERTED, RISING, STEEP, UNKNOWN,
                                  build_intermarket, direction, read, yield_curve)
from core.config import CONFIG
from data import fred

CONF = CONFIG["intermarket"]
SERIES = dict(CONF["series"])
STEP = CONF["trend_sessions"]
AFTER_CLOSE = pd.Timestamp("2026-09-16 21:00", tz="UTC")
MID_SESSION = pd.Timestamp("2026-09-16 15:00", tz="UTC")


def daily(values, end="2026-09-16"):
    dates = pd.bdate_range(end=pd.Timestamp(end), periods=len(values))
    return fred._frame(dates, values)


def level(value, count=300):
    return daily([value] * count)


def moved(start, finish, count=300):
    """Flat, then a straight move over exactly the trend window."""
    return daily([start] * (count - STEP) + list(np.linspace(start, finish, STEP)))


# ---------------------------------------------------------------- direction

@pytest.mark.parametrize("change, expected", [
    (1.0, RISING), (-1.0, FALLING), (0.0, FLAT), (None, UNKNOWN),
])
def test_a_move_is_named(change, expected):
    assert direction(change) == expected


# ---------------------------------------------------------------- readings

def test_a_yield_moves_in_basis_points_not_percent():
    """A 2-year going from 3.50 to 3.75 moved 25 bps, not 7%."""
    reading = read(moved(3.50, 3.75), SERIES["two_year"], AFTER_CLOSE)
    assert reading["change_unit"] == "bps"
    assert reading["change"] == pytest.approx(25.0, abs=0.1)
    assert reading["direction"] == RISING and reading["value"] == 3.75


def test_a_price_moves_in_percent():
    reading = read(moved(100.0, 110.0), SERIES["gold"], AFTER_CLOSE)
    assert reading["change_unit"] == "pct"
    assert reading["change"] == pytest.approx(10.0, abs=0.01)
    assert reading["direction"] == RISING


def test_a_reading_carries_the_date_it_was_observed():
    assert read(level(4.0), SERIES["ten_year"], AFTER_CLOSE)["observed_on"] == "2026-09-16"


def test_during_a_session_todays_close_does_not_exist_yet():
    series = daily([4.00] * 200 + [4.50])
    assert read(series, SERIES["ten_year"], MID_SESSION)["value"] == 4.00
    assert read(series, SERIES["ten_year"], AFTER_CLOSE)["value"] == 4.50


def test_a_series_with_no_usable_observation_is_reported_as_missing():
    reading = read(level(4.0), SERIES["ten_year"], pd.Timestamp("2020-01-02 21:00", tz="UTC"))
    assert reading["value"] is None and reading["direction"] == UNKNOWN


def test_a_series_too_short_to_measure_a_move_still_gives_a_level():
    reading = read(daily([4.0, 4.1]), SERIES["ten_year"], AFTER_CLOSE)
    assert reading["value"] == 4.1 and reading["change"] is None
    assert reading["direction"] == UNKNOWN


def test_the_percentile_says_where_today_sits_in_its_own_year():
    assert read(daily(list(np.linspace(1.0, 5.0, 300))),
                SERIES["ten_year"], AFTER_CLOSE)["percentile"] == 100.0


# ---------------------------------------------------------------- the curve

def test_the_curve_is_ten_year_minus_two_year_in_basis_points():
    curve = yield_curve(level(3.50), level(4.25), AFTER_CLOSE)
    assert curve["yield_curve_bps"] == pytest.approx(75.0, abs=0.1)
    assert curve["curve_state"] == STEEP


def test_a_ten_year_below_the_two_year_is_an_inverted_curve():
    assert yield_curve(level(4.50), level(4.00), AFTER_CLOSE)["curve_state"] == INVERTED


def test_a_curve_inside_the_flat_band_is_called_flat():
    gap = (CONF["curve_flat_bps"] - 1) / 100.0
    assert yield_curve(level(4.00), level(4.00 + gap), AFTER_CLOSE)["curve_state"] == FLAT


def test_the_two_legs_are_read_on_the_dates_they_share():
    """Never the difference between two different days."""
    two = daily([3.5] * 300)
    ten = daily([4.5] * 200)                                  # a shorter history
    curve = yield_curve(two, ten, AFTER_CLOSE)
    assert curve["yield_curve_bps"] == pytest.approx(100.0, abs=0.1)


def test_a_missing_leg_is_no_curve_rather_than_a_wrong_one():
    assert yield_curve(None, level(4.0), AFTER_CLOSE)["curve_state"] == UNKNOWN
    assert yield_curve(level(4.0), None, AFTER_CLOSE)["yield_curve_bps"] is None


def test_the_curve_change_is_measured_over_the_same_window():
    curve = yield_curve(level(3.50), moved(4.25, 4.50), AFTER_CLOSE)
    assert curve["curve_change_bps"] == pytest.approx(25.0, abs=0.1)


# ---------------------------------------------------------------- the whole reading

def every_series():
    return {"two_year": level(3.5), "ten_year": level(4.25), "dollar": level(100.0),
            "oil": level(70.0), "gold": level(300.0)}


def test_every_configured_series_appears_even_when_it_is_missing():
    reading = build_intermarket({}, AFTER_CLOSE)
    assert set(reading["intermarket"]) == set(SERIES)
    assert all(item["value"] is None for item in reading["intermarket"].values())
    assert reading["curve_state"] == UNKNOWN


def test_the_reading_is_plain_json_so_it_can_be_stored():
    reading = build_intermarket(every_series(), AFTER_CLOSE)
    assert json.loads(json.dumps(reading)) == reading


def test_every_series_names_its_source_and_its_change_unit():
    for name, spec in SERIES.items():
        assert spec["source"] in ("fred", "alpaca")
        assert spec["change"] in ("bps", "pct")
        assert spec["label"] and spec["unit"]
    assert SERIES["two_year"]["change"] == SERIES["ten_year"]["change"] == "bps"


def test_only_gold_comes_from_a_tradable_fund():
    """A fund that rolls futures drifts from what it is named after; GLD does not roll."""
    from_etf = [name for name, spec in SERIES.items() if spec["source"] == "alpaca"]
    assert from_etf == ["gold"] and SERIES["gold"]["id"] == "GLD"


# ---------------------------------------------------------------- loading

class Engine:
    def __init__(self, bars, errors=None):
        self.bars, self.errors, self.calls = bars, errors or {}, []

    def fetch_bars_many(self, symbols, timeframe, days, mode="live"):
        self.calls.append((tuple(symbols), timeframe, days, mode))
        return {s: self.bars[s] for s in symbols if s in self.bars}, self.errors


def frame_of(series):
    return pd.DataFrame({"open": series, "high": series, "low": series,
                         "close": series, "volume": 1.0}, index=series.index)


def test_a_fred_series_is_read_through_the_shared_cache(monkeypatch):
    seen = {}

    def fake(series_id, cache_file, max_age_days=None, refresh=False, fetcher=None):
        seen["id"], seen["cache"] = series_id, cache_file
        return level(4.0)

    monkeypatch.setattr(intermarket.fred, "series", fake)
    assert intermarket.load("ten_year", at=AFTER_CLOSE).iloc[-1] == 4.0
    assert seen["id"] == "DGS10" and seen["cache"].endswith("DGS10.csv")


def test_an_alpaca_series_is_read_from_daily_bars_point_in_time():
    engine = Engine({"GLD": frame_of(daily([100.0] * 200 + [110.0]))})
    assert intermarket.load("gold", at=MID_SESSION, engine=engine).iloc[-1] == 100.0
    assert intermarket.load("gold", at=AFTER_CLOSE, engine=engine).iloc[-1] == 110.0


def test_one_missing_series_does_not_stop_the_others(monkeypatch):
    def only_rates(series_id, cache_file, **kwargs):
        if series_id in ("DGS2", "DGS10"):
            return level(4.0 if series_id == "DGS10" else 3.5)
        raise RuntimeError("no network")

    monkeypatch.setattr(intermarket.fred, "series", only_rates)
    reading = intermarket.analyze_intermarket(AFTER_CLOSE, Engine({}))
    assert reading["intermarket"]["ten_year"]["value"] == 4.0
    assert reading["intermarket"]["oil"]["value"] is None
    assert reading["curve_state"] == STEEP


def test_an_unknown_source_is_refused():
    with pytest.raises(ValueError, match="unknown source"):
        intermarket.load("x", {"source": "carrier pigeon", "id": "X", "change": "pct"}, AFTER_CLOSE)


# ---------------------------------------------------------------- in the regime

def assets():
    return {"SPY": {"bias": "BULLISH", "score": 40.0, "trend": "BULLISH", "momentum": "BULLISH",
                    "volatility_regime": "NORMAL", "complete_bar_timestamp": AFTER_CLOSE}}


def test_the_regime_carries_the_intermarket_reading_and_the_curve():
    regime = market_regime.build_market_regime(
        assets(), None, None, None, build_intermarket(every_series(), AFTER_CLOSE))
    assert regime["intermarket"]["ten_year"]["value"] == 4.25
    assert regime["curve_state"] == STEEP
    assert "intermarket: two_year" in regime["data_sources"]


def test_intermarket_is_reported_but_does_not_move_the_regime_label_yet():
    steep = build_intermarket(every_series(), AFTER_CLOSE)
    inverted = build_intermarket({**every_series(), "two_year": level(5.0)}, AFTER_CLOSE)
    assert inverted["curve_state"] == INVERTED
    assert market_regime.build_market_regime(assets(), None, None, None, steep)["market_regime"] == \
           market_regime.build_market_regime(assets(), None, None, None, inverted)["market_regime"]


def test_a_regime_without_any_intermarket_reading_still_works():
    regime = market_regime.build_market_regime(assets())
    assert regime["curve_state"] == UNKNOWN and "intermarket:" not in regime["data_sources"]
