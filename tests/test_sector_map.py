"""A sector is a fact read from a file, not a default that happened to be set.

Every position used to come back "Technology" because that was the demo
account's one setting, so the 25% sector cap either never bound or put every
holding in one bucket -- and the second is worse than the first, because it
looks like it is working.
"""
import pytest

from analysis.risk_engine import evaluate_trade
from core.config import CONFIG
from data.sector_map import (BROAD_MARKET, configured_universe, kind_of, load, sector_names,
                             sector_of, unmapped)

PLAN = {"action": "LONG", "risk_plan": {"entry": 100.0, "risk_per_share": 2.0}}
ACCOUNT = {"equity": 100_000, "last_equity": 100_000, "equity_change": 0.0, "realized_pnl": 0.0}


# --- the file itself ---------------------------------------------------------

def test_the_whole_configured_universe_is_mapped():
    """So the "not in the map" refusal can only fire on something genuinely new."""
    assert unmapped(configured_universe()) == []


def test_every_sector_name_is_one_the_rotation_report_also_uses():
    """A second spelling of "Technology" splits a risk bucket in half silently."""
    assert {row["sector"] for row in load().values()} <= sector_names()


def test_each_sector_etf_is_filed_under_its_own_sector():
    for symbol, sector in CONFIG["sectors"]["etfs"].items():
        assert sector_of(symbol) == sector
        assert kind_of(symbol) == "sector_etf"


def test_a_broad_index_is_not_a_sector():
    """SPY is about a third technology. Filing it under Technology would count
    a diversified index against one sector's cap and let two indices sit
    outside each other's."""
    for symbol in ("SPY", "QQQ", "IWM", "DIA"):
        assert sector_of(symbol) == BROAD_MARKET and kind_of(symbol) == "broad_etf"


def test_stocks_sit_with_their_own_sector_etf():
    assert sector_of("AAPL") == sector_of("XLK")
    assert sector_of("JPM") == sector_of("XLF")
    assert sector_of("XOM") == sector_of("XLE")
    assert sector_of("GOOGL") == sector_of("XLC")       # not Technology, since 2018


def test_an_unknown_symbol_has_no_sector_rather_than_a_shared_one():
    assert sector_of("ZZZZ") is None
    assert sector_of("ZZZZ", default="UNKNOWN") == "UNKNOWN"


def test_every_row_says_when_it_was_last_checked():
    """GICS reclassifies; a map with no date pretends to be timeless."""
    assert all(row["as_of"] and row["source"] for row in load().values())


@pytest.mark.parametrize("broken", [
    "symbol,sector,kind,source,as_of\nAAPL,Technology,stock,gics,2026-01-01\n"
    "AAPL,Financials,stock,gics,2026-01-01\n",
    "symbol,sector,kind,source,as_of\nAAPL,Tech,stock,gics,2026-01-01\n",
    "symbol,sector,kind,source,as_of\nAAPL,Technology,equity,gics,2026-01-01\n",
])
def test_a_bad_file_is_refused_loudly(tmp_path, broken):
    path = tmp_path / "sectors.csv"
    path.write_text(broken)
    with pytest.raises(ValueError):
        load(path)


# --- what the risk engine does with it ---------------------------------------

def test_an_unmapped_symbol_is_refused_rather_than_sized():
    """Not caution about the market -- caution about ourselves. An unmapped
    symbol means the file is out of date, which should be loud."""
    decision = evaluate_trade(PLAN, "ZZZZ", ACCOUNT, day_type="TREND_UP")
    assert not decision["approved"] and decision["shares"] == 0
    assert "not in data/sectors.csv" in decision["reasons"][0]


def test_the_sector_comes_from_the_file_when_nobody_passes_one():
    decision = evaluate_trade(PLAN, "JPM", ACCOUNT, day_type="TREND_UP", positions=[
        {"symbol": "XLF", "market_value": 30_000}])
    assert decision["sector_exposure_before"] == 30_000      # both are Financials


def test_a_different_sector_does_not_share_the_bucket():
    decision = evaluate_trade(PLAN, "JPM", ACCOUNT, day_type="TREND_UP", positions=[
        {"symbol": "XLE", "market_value": 30_000}])
    assert decision["sector_exposure_before"] == 0


def test_a_held_position_with_no_sector_counts_against_whatever_is_tested():
    """It is already owned, so it cannot be refused; the only safe reading of
    an unknown holding is the one that constrains the most."""
    decision = evaluate_trade(PLAN, "JPM", ACCOUNT, day_type="TREND_UP", positions=[
        {"symbol": "ZZZZ", "market_value": 30_000}])
    assert decision["sector_exposure_before"] == 30_000


def test_the_sector_cap_can_now_actually_bite():
    """With everything labelled Technology this was either always or never on."""
    over = evaluate_trade(PLAN, "AAPL", ACCOUNT, day_type="TREND_UP", positions=[
        {"symbol": "MSFT", "market_value": 25_000}])
    assert over["shares"] == 0
    apart = evaluate_trade(PLAN, "AAPL", ACCOUNT, day_type="TREND_UP", positions=[
        {"symbol": "XOM", "market_value": 25_000}])
    assert apart["shares"] > 0
