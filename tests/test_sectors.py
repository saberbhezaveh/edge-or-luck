"""Sectors are measured against the market they are part of, never on their own."""
import json

import numpy as np
import pandas as pd
import pytest

import analysis.market_regime as market_regime
import analysis.sectors as sectors
from analysis.sectors import (IMPROVING, LAGGING, LEADING, WEAKENING, build_sector_rotation,
                              closed, phase, rank_sectors, relative_strength)
from core.config import CONFIG

SECTORS = CONFIG["sectors"]
AFTER_CLOSE = pd.Timestamp("2026-09-16 21:00", tz="UTC")
MID_SESSION = pd.Timestamp("2026-09-16 15:00", tz="UTC")


def closes(values, end="2026-09-16"):
    """A daily close series stamped the way a 1D bar is: midnight New York."""
    dates = pd.bdate_range(end=pd.Timestamp(end), periods=len(values))
    index = dates.tz_localize("America/New_York").tz_convert("UTC")
    return pd.Series([float(value) for value in values], index=index)


def flat_then(sector_move, market_move, sessions=200, split=150):
    """Two series that track each other, then part ways over the last stretch."""
    market = [100.0] * split + list(np.linspace(100.0, 100.0 * (1 + market_move), sessions - split))
    sector = [50.0] * split + list(np.linspace(50.0, 50.0 * (1 + sector_move), sessions - split))
    return closes(sector), closes(market)


def frame(values, end="2026-09-16"):
    series = closes(values, end)
    return pd.DataFrame({"open": series, "high": series, "low": series,
                         "close": series, "volume": 1.0}, index=series.index)


# ---------------------------------------------------------------- the quadrants

@pytest.mark.parametrize("ratio, momentum, expected", [
    (103.0, 2.0, LEADING), (100.0, 0.0, LEADING),
    (103.0, -2.0, WEAKENING), (100.0, -0.01, WEAKENING),
    (97.0, 2.0, IMPROVING), (99.99, 0.0, IMPROVING),
    (97.0, -2.0, LAGGING),
    (None, 1.0, None), (100.0, None, None),
])
def test_the_pair_of_numbers_names_the_phase(ratio, momentum, expected):
    assert phase(ratio, momentum) == expected


# ---------------------------------------------------------------- relative, not absolute

def test_a_sector_that_tracks_the_market_exactly_sits_at_the_baseline():
    sector, market = flat_then(0.0, 0.0)
    strength = relative_strength(sector, market)
    assert strength["ratio"] == pytest.approx(100.0, abs=0.01)
    assert strength["momentum"] == pytest.approx(0.0, abs=0.01)
    assert strength["relative_return_pct"] == pytest.approx(0.0, abs=0.01)


def test_a_sector_that_falls_less_than_the_market_is_leading():
    """The whole point: in a selloff, the sector being bought is the one that falls least."""
    sector, market = flat_then(-0.10, -0.20)
    strength = relative_strength(sector, market)
    assert strength["ratio"] > 100.0 and strength["momentum"] > 0
    assert strength["relative_return_pct"] > 0
    assert strength["phase"] == LEADING


def test_a_sector_that_rises_less_than_the_market_is_not_leading():
    sector, market = flat_then(0.05, 0.20)
    strength = relative_strength(sector, market)
    assert strength["relative_return_pct"] < 0 and strength["ratio"] < 100.0
    assert strength["phase"] == LAGGING


def test_a_strong_sector_that_has_stopped_climbing_is_called_weakening():
    """Still above its own quarter average, but no longer gaining on the market."""
    sessions, plateau = 200, 30
    market = closes([100.0] * sessions)
    climb = list(np.linspace(50.0, 70.0, sessions - 100 - plateau))
    sector = closes([50.0] * 100 + climb + [70.0] * plateau)
    strength = relative_strength(sector, market)
    assert strength["ratio"] > 100.0 and strength["momentum"] < 0
    assert strength["phase"] == WEAKENING


def test_too_little_shared_history_is_no_answer_rather_than_a_guess():
    short = closes([100.0] * (SECTORS["min_sessions"] - 1))
    assert relative_strength(short, short) is None


def test_only_the_dates_both_series_have_are_used():
    sector, market = flat_then(0.0, 0.0)
    assert relative_strength(sector, market.iloc[10:])["sessions"] == len(market) - 10


# ---------------------------------------------------------------- the ranking

def measurable(move):
    sector, market = flat_then(move, 0.0)
    return sector, market


def test_the_ranking_is_strongest_first_and_numbered():
    sector_a, market = measurable(0.20)
    sector_b, _ = measurable(-0.20)
    sector_c, _ = measurable(0.0)
    ranked = rank_sectors({"XLK": sector_a, "XLU": sector_b, "XLV": sector_c}, market)
    assert [item["symbol"] for item in ranked] == ["XLK", "XLV", "XLU"]
    assert [item["rank"] for item in ranked] == [1, 2, 3]
    assert ranked[0]["sector"] == "Technology"


def test_a_sector_that_cannot_be_measured_is_left_out_not_ranked_with_a_blank():
    sector, market = measurable(0.10)
    ranked = rank_sectors({"XLK": sector, "XLE": closes([1.0, 2.0]), "XLU": None}, market)
    assert [item["symbol"] for item in ranked] == ["XLK"]


def test_the_leaders_and_laggards_come_from_both_ends():
    market = closes([100.0] * 200)
    moves = {"XLK": 0.30, "XLC": 0.20, "XLV": 0.10, "XLF": 0.0, "XLE": -0.10, "XLU": -0.30}
    ranked = rank_sectors({symbol: flat_then(move, 0.0)[0] for symbol, move in moves.items()}, market)
    rotation = build_sector_rotation(ranked)
    count = SECTORS["leaders"]
    assert rotation["sector_leaders"] == ["XLK", "XLC", "XLV"][:count]
    assert rotation["sector_laggards"][0] == "XLU"          # worst first
    assert len(rotation["sector_laggards"]) == count


def test_with_nothing_to_rank_the_report_is_empty_rather_than_broken():
    rotation = build_sector_rotation([])
    assert rotation["sectors"] == [] and rotation["sector_leaders"] == []
    assert rotation["sector_laggards"] == [] and rotation["sectors_as_of"] is None


# ---------------------------------------------------------------- point in time

def test_a_session_that_has_not_closed_yet_is_not_used():
    bars = frame([100.0, 101.0, 102.0])                     # ..., 09-15, 09-16
    assert len(closed(bars, MID_SESSION)) == 2
    assert len(closed(bars, AFTER_CLOSE)) == 3


def test_no_bars_at_all_is_no_series():
    assert closed(None, AFTER_CLOSE) is None
    assert closed(pd.DataFrame(), AFTER_CLOSE) is None


# ---------------------------------------------------------------- fetching

class Engine:
    def __init__(self, bars, errors=None):
        self.bars, self.errors, self.calls = bars, errors or {}, []

    def fetch_bars_many(self, symbols, timeframe, days, mode="live"):
        self.calls.append((tuple(symbols), timeframe, days, mode))
        return {symbol: self.bars[symbol] for symbol in symbols if symbol in self.bars}, self.errors


def bars_for(move):
    sector, _ = flat_then(move, 0.0)
    return pd.DataFrame({"open": sector, "high": sector, "low": sector,
                         "close": sector, "volume": 1.0}, index=sector.index)


def test_the_benchmark_and_every_etf_are_asked_for_in_one_request():
    engine = Engine({"SPY": bars_for(0.0), "XLK": bars_for(0.2)})
    sectors.analyze_sectors(AFTER_CLOSE, engine)
    requested, timeframe, days, mode = engine.calls[0]
    assert requested[0] == "SPY" and set(requested) == {"SPY", *sectors.ETFS}
    assert (timeframe, days, mode) == ("1D", SECTORS["lookback_days"], "historical")


def test_one_missing_etf_does_not_stop_the_others():
    engine = Engine({"SPY": bars_for(0.0), "XLK": bars_for(0.2), "XLU": bars_for(-0.2)},
                    errors={"XLE": ValueError("no data")})
    rotation = sectors.analyze_sectors(AFTER_CLOSE, engine)
    assert [item["symbol"] for item in rotation["sectors"]] == ["XLK", "XLU"]


def test_without_the_benchmark_nothing_can_be_ranked_against_anything():
    engine = Engine({"XLK": bars_for(0.2)})
    assert sectors.analyze_sectors(AFTER_CLOSE, engine)["sectors"] == []


# ---------------------------------------------------------------- in the regime

def assets():
    return {"SPY": {"bias": "BEARISH", "score": -40.0, "trend": "BEARISH", "momentum": "BEARISH",
                    "volatility_regime": "NORMAL", "complete_bar_timestamp": AFTER_CLOSE}}


def rotation_of(moves):
    market = closes([100.0] * 200)
    return build_sector_rotation(
        rank_sectors({symbol: flat_then(move, 0.0)[0] for symbol, move in moves.items()}, market))


def test_the_regime_carries_the_ranking_and_says_where_it_came_from():
    regime = market_regime.build_market_regime(assets(), None, rotation_of({"XLK": 0.2, "XLU": -0.2}))
    assert [item["symbol"] for item in regime["sectors"]] == ["XLK", "XLU"]
    assert regime["sector_leaders"] == ["XLK", "XLU"]
    assert "sector ETFs against SPY" in regime["data_sources"]


def test_sector_rotation_is_reported_but_does_not_move_the_regime_label_yet():
    strong = rotation_of({"XLK": 0.5, "XLU": -0.5})
    weak = rotation_of({"XLK": -0.5, "XLU": 0.5})
    assert market_regime.build_market_regime(assets(), None, strong)["market_regime"] == \
           market_regime.build_market_regime(assets(), None, weak)["market_regime"]


def test_a_regime_without_a_ranking_still_works():
    regime = market_regime.build_market_regime(assets())
    assert regime["sectors"] == [] and "sector ETFs" not in regime["data_sources"]


def test_the_ranking_is_plain_json_so_it_can_be_recorded():
    regime = market_regime.build_market_regime(assets(), None, rotation_of({"XLK": 0.2, "XLU": -0.2}))
    plain = {key: regime[key] for key in ("sectors", "sector_leaders", "sector_laggards", "sectors_as_of")}
    assert json.loads(json.dumps(plain)) == plain
