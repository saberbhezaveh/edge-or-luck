"""Shares outside the United States, against the same contract. Task `p8c`.

The plan said these markets are the US model with a different fee table.
That is right about the structure and wrong about how easy the table is: a
market is priced here only when the tax or duty the state takes on the
transaction has been READ from the authority that sets it, verbatim, with the
quote and the URL in `config.toml`. Today that is the United Kingdom and
nothing else, and every other market is refused by name.

What these tests hold down is mostly that refusal. Charging nothing for a
market nobody has read would be the assumption that makes a record look best,
and it would be invisible on the sheet.
"""
import datetime as dt

import pytest

from engine.cost_contract import CostModelContract
from engine.costs import BUY, SELL, Leg, MissingInput, RoundTrip
from engine.markets.listed_equity import (AGGRESSIVE, PASSIVE, SPREAD,
                                          STATUTORY, STYLE, ListedEquityCost,
                                          NoSourceForThisMarket, markets)

OPEN = dt.datetime(2026, 3, 2, 10, 0)
SHUT = dt.datetime(2026, 3, 5, 15, 0)


def a_trip(**overrides) -> RoundTrip:
    extras = {SPREAD: 0.0005}
    extras.update(overrides.pop("extras", {}))
    return RoundTrip(
        symbol=overrides.pop("symbol", "VOD"),
        entry=Leg(0.75, 10000, BUY, overrides.pop("entry_at", OPEN)),
        exit=Leg(0.78, 10000, SELL, overrides.pop("exit_at", SHUT)),
        extras=extras,
    )


class TestUKEquityContract(CostModelContract):
    def model(self):
        return ListedEquityCost("uk")

    def trip(self, **overrides):
        return a_trip(**overrides)


# --- a market nobody has read is refused by name ------------------------


@pytest.mark.parametrize("where", ["japan", "canada", "australia", "brazil",
                                   "france", "italy", "india", "germany"])
def test_a_market_with_no_sourced_table_is_refused_and_named(where):
    """Three of these probably charge no transaction tax at all, and that is
    exactly the answer that may not be guessed: zero is the most flattering
    number on offer."""
    with pytest.raises(NoSourceForThisMarket) as refused:
        ListedEquityCost(where)
    said = " ".join(str(refused.value).split())
    assert where in said
    assert "read from the authority that sets it" in said
    assert "makes a record look best" in said
    # And it says which markets HAVE been read, so the refusal is actionable.
    assert "uk" in said


def test_the_only_market_here_is_the_one_that_was_sourced():
    assert markets() == ("uk",)


def test_every_table_carries_its_rate_its_window_and_its_source():
    """The rule that keeps this table honest: a market in it has a URL."""
    for where, rates in STATUTORY.items():
        assert set(rates) >= {"buy_rate", "sell_rate", "covers_from", "source"}, where
        assert str(rates["source"]).startswith("http"), where
        assert isinstance(rates["covers_from"], dt.date), where
        assert rates["buy_rate"] >= 0 and rates["sell_rate"] >= 0, where


# --- the United Kingdom, as its own authority states it -----------------


def test_the_statutory_charge_is_on_the_purchase_only():
    """HMRC's manual gives one rate, 0.5% of the consideration, on the
    agreement to transfer; GOV.UK's own page says "when you buy". Neither
    gives a sale-side rate, so the sell rate is zero because the source gives
    none -- not because selling was decided to be free."""
    cost = ListedEquityCost("uk").round_trip(a_trip())
    # 0.5% of 0.75 x 10,000 on the buy leg, and nothing on the sell.
    assert cost.parts["statutory"] == pytest.approx(37.5)


def test_the_sheet_says_the_rate_the_side_and_the_source():
    said = " ".join(" ".join(ListedEquityCost("uk").assumptions(a_trip())).split())
    assert "0.5% on a purchase and nothing on a sale" in said
    assert "gov.uk" in said
    # And the direction the sheet can be wrong in is named.
    assert "too low and the sheet is wrong in your favour" in said


def test_a_date_before_the_source_was_published_is_refused():
    model = ListedEquityCost("uk")
    assert model.covers(dt.date(2026, 3, 2))
    assert not model.covers(dt.date(2015, 1, 1))


def test_the_spread_is_in_price_units_and_has_no_default():
    """Not cents: there is no minor unit true of pence, yen, rupees and reais
    at once."""
    model = ListedEquityCost("uk")
    assert model.round_trip(a_trip()).parts[SPREAD] == pytest.approx(5.0)
    bare = RoundTrip("VOD", a_trip().entry, a_trip().exit, extras={})
    with pytest.raises(MissingInput):
        model.round_trip(bare)


def test_a_resting_order_pays_the_tax_but_not_the_spread():
    """The duty is on the transaction and does not care how the order sat."""
    cost = ListedEquityCost("uk").round_trip(a_trip(extras={STYLE: PASSIVE}))
    assert cost.parts[SPREAD] == 0.0
    assert cost.parts["statutory"] == pytest.approx(37.5)


def test_the_commission_comes_out_of_the_file():
    cost = ListedEquityCost("uk").round_trip(
        a_trip(extras={"commission_total": 7.5}))
    assert cost.parts["commission"] == pytest.approx(7.5)


# --- the door on the page -----------------------------------------------


def test_there_is_one_door_per_sourced_market_and_no_others():
    from engine.browser import MARKETS

    assert "listed_equity.uk" in MARKETS
    for absent in ("listed_equity.japan", "listed_equity.india",
                   "listed_equity.france"):
        assert absent not in MARKETS


def test_a_uk_record_goes_from_file_to_sheet():
    import json

    from engine.browser import sheet_from_mapping

    columns = {name: name for name in
               ("symbol", "entry_at", "exit_at", "direction", "entry_price",
                "exit_price", "size")}
    text = ("symbol,entry_at,exit_at,direction,entry_price,exit_price,size\n"
            "VOD,2026-03-02 10:00,2026-03-05 15:00,long,0.75,0.78,10000\n"
            "VOD,2026-03-09 10:00,2026-03-10 15:00,long,0.76,0.77,10000\n")
    answer = json.loads(sheet_from_mapping(text, columns, 1,
                                           market="listed_equity.uk",
                                           spread_price=0.0005))
    assert answer["ok"] is True
    flat = " ".join(answer["sheet"].split())
    assert "0.5% on a purchase" in flat


# --- what the sheet calls the charge, and the market --------------------


def _uk_sheet_with_a_commission_column() -> str:
    import json

    from engine.browser import sheet_from_mapping

    columns = {name: name for name in
               ("symbol", "entry_at", "exit_at", "direction", "entry_price",
                "exit_price", "size", "commission")}
    text = ("symbol,entry_at,exit_at,direction,entry_price,exit_price,size,"
            "commission\n"
            "VOD,2026-03-02 10:00,2026-03-05 15:00,long,0.75,0.78,10000,7.5\n"
            "VOD,2026-03-09 10:00,2026-03-10 15:00,long,0.76,0.77,10000,7.5\n")
    answer = json.loads(sheet_from_mapping(text, columns, 1,
                                           market="listed_equity.uk",
                                           spread_price=0.0005))
    assert answer["ok"] is True
    return " ".join(answer["sheet"].split())


def test_the_sheet_names_the_statutory_charge_instead_of_calling_it_an_exchange_fee():
    """A stamp duty reserve tax is not an exchange or regulatory fee, and the
    sheet had already said what was added and at what rate. Found by reading
    the live sheet."""
    flat = _uk_sheet_with_a_commission_column()
    assert "statutory charge above (SDRT) was added on top of it" in flat
    assert "Exchange and regulatory fees were added" not in flat


def test_the_sheet_says_which_market_was_priced_not_only_the_country():
    """The Market line read "uk", which does not say that shares were priced
    -- the same label would fit a future or a spot pair in the same country."""
    assert ListedEquityCost("uk").market == "listed_equity.uk"
    assert "listed_equity.uk" in _uk_sheet_with_a_commission_column()
