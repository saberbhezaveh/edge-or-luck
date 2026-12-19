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
                                   "germany", "spain", "switzerland"])
def test_a_market_with_no_sourced_table_is_refused_and_named(where):
    """Three of these probably charge no transaction tax at all, and that is
    exactly the answer that may not be guessed: zero is the most flattering
    number on offer. An authority publishes the tax it levies and not the ones
    it does not, so an absence is harder to source than a rate."""
    with pytest.raises(NoSourceForThisMarket) as refused:
        ListedEquityCost(where)
    said = " ".join(str(refused.value).split())
    assert where in said
    assert "read from the authority that sets it" in said
    assert "makes a record look best" in said
    # And it says which markets HAVE been read, so the refusal is actionable.
    assert "uk" in said


def test_the_markets_here_are_exactly_the_ones_that_were_sourced():
    """Not a list of countries anyone wanted: a list of pages that were read.
    If this fails because a market was added, the thing to check is whether
    its rate came off the authority's own page or out of a summary of it --
    the second is how India was nearly priced wrong, twice."""
    assert markets() == ("france", "india", "italy", "uk")


def test_every_table_carries_its_rate_its_window_and_its_source():
    """The rule that keeps this table honest: a market in it has a URL."""
    for where, rates in STATUTORY.items():
        assert set(rates) >= {"buy_rate", "sell_rate", "covers_from", "source",
                              "name"}, where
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

    doors = {name for name in MARKETS if name.startswith("listed_equity.")}
    assert doors == {"listed_equity." + where for where in markets()}
    for absent in ("listed_equity.japan", "listed_equity.brazil",
                   "listed_equity.germany"):
        assert absent not in MARKETS


def test_every_door_is_offered_on_the_page():
    """A sourced table that never reaches the page is a market nobody can
    pick. The doors are generated from the config and the page's options are
    written by hand, so the two can drift -- and the drift is silent.
    """
    from pathlib import Path

    from engine.browser import MARKETS

    page = Path(__file__).resolve().parent.parent / "web" / "inspect.html"
    html = page.read_text(encoding="utf-8")
    offered = html[html.index('<select id="market">'):]
    offered = offered[:offered.index("</select>")]
    for name in sorted(MARKETS):
        assert 'value="{}"'.format(name) in offered, name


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


# --- France, Italy, India: the three markets that count a day ----------

#: Two legs inside one day of the file's own clock, and two legs either side
#: of a day boundary. The only difference between them is the date.
SAME_DAY_IN = dt.datetime(2026, 11, 2, 10, 0)
SAME_DAY_OUT = dt.datetime(2026, 11, 2, 15, 0)
OVERNIGHT_OUT = dt.datetime(2026, 11, 5, 15, 0)


def a_trip_on(entry_at, exit_at, **overrides) -> RoundTrip:
    extras = {SPREAD: 0.0}
    extras.update(overrides.pop("extras", {}))
    return RoundTrip(
        symbol=overrides.pop("symbol", "XXXXXXX"),
        entry=Leg(100.0, 1000, BUY, entry_at),
        exit=Leg(100.0, 1000, SELL, exit_at),
        extras=extras,
    )


class TestFranceContract(CostModelContract):
    def model(self):
        return ListedEquityCost("france")

    def trip(self, **overrides):
        return a_trip_on(SAME_DAY_IN, OVERNIGHT_OUT, **overrides)


class TestItalyContract(CostModelContract):
    def model(self):
        return ListedEquityCost("italy")

    def trip(self, **overrides):
        return a_trip_on(SAME_DAY_IN, OVERNIGHT_OUT, **overrides)


class TestIndiaContract(CostModelContract):
    def model(self):
        return ListedEquityCost("india")

    def trip(self, **overrides):
        return a_trip_on(SAME_DAY_IN, OVERNIGHT_OUT, **overrides)


@pytest.mark.parametrize("where,held,same_day", [
    # France: 0.4% on the acquisition from 1 April 2025, nothing on the sale,
    # and nothing at all on a day whose buys and sells cancel.
    ("france", 0.004 * 100.0 * 1000, 0.0),
    # Italy: the regulated-market rate is half of 0.4%, and the base is the
    # day's net balance in the instrument.
    ("italy", 0.002 * 100.0 * 1000, 0.0),
    # India: 0.1% each side when the share is delivered; when it is squared
    # off the same day, 0.025% on the sale and nothing on the purchase.
    ("india", 0.001 * 100.0 * 1000 * 2, 0.00025 * 100.0 * 1000),
])
def test_a_round_trip_inside_one_day_is_taxed_as_its_authority_taxes_it(
        where, held, same_day):
    model = ListedEquityCost(where)
    overnight = model.round_trip(a_trip_on(SAME_DAY_IN, OVERNIGHT_OUT))
    squared = model.round_trip(a_trip_on(SAME_DAY_IN, SAME_DAY_OUT))
    assert overnight.parts["statutory"] == pytest.approx(held)
    assert squared.parts["statutory"] == pytest.approx(same_day)


def test_the_uk_does_not_care_how_long_the_share_was_held():
    """And that is a statement, not a gap: no page we read says a share bought
    and sold the same day escapes SDRT, so the purchase rate applies either
    way. The day boundary must not grow a UK exemption by accident."""
    model = ListedEquityCost("uk")
    assert not model.taxes_a_same_day_round_trip_differently()
    held = model.round_trip(a_trip_on(SAME_DAY_IN, OVERNIGHT_OUT))
    squared = model.round_trip(a_trip_on(SAME_DAY_IN, SAME_DAY_OUT))
    assert held.parts["statutory"] == pytest.approx(0.005 * 100.0 * 1000)
    assert squared.parts["statutory"] == pytest.approx(0.005 * 100.0 * 1000)


@pytest.mark.parametrize("where", ["france", "italy", "india"])
def test_the_sheet_says_which_side_of_the_day_boundary_it_was(where):
    """Both ways round. A reader told only about the cheap case would not know
    the expensive one exists, and the reverse."""
    model = ListedEquityCost(where)
    squared = " ".join(" ".join(
        model.assumptions(a_trip_on(SAME_DAY_IN, SAME_DAY_OUT))).split())
    held = " ".join(" ".join(
        model.assumptions(a_trip_on(SAME_DAY_IN, OVERNIGHT_OUT))).split())
    assert "held past a day boundary" in held
    assert "taxed differently in this market" in held
    assert "held past a day boundary" not in squared
    assert model.rates["intraday_says"] in squared


@pytest.mark.parametrize("where", ["france", "italy", "india"])
def test_what_each_table_overstates_or_leaves_out_is_on_the_sheet(where):
    """Every one of these three is wrong about something it cannot know -- an
    issuer's size in France and Italy, the four other Indian levies -- and the
    sentence that says so travels with the rate, not with the code."""
    model = ListedEquityCost(where)
    said = " ".join(" ".join(
        model.assumptions(a_trip_on(SAME_DAY_IN, OVERNIGHT_OUT))).split())
    for sentence in model.rates["also_says"]:
        assert " ".join(sentence.split()) in said


@pytest.mark.parametrize("where,inside,outside", [
    ("france", dt.date(2025, 4, 1), dt.date(2025, 3, 31)),
    ("italy", dt.date(2026, 1, 1), dt.date(2025, 12, 31)),
    ("india", dt.date(2026, 10, 25), dt.date(2026, 10, 24)),
])
def test_each_window_starts_where_its_own_source_starts(where, inside, outside):
    """France and Italy state the day their rate took effect. India's page
    states no date at all, so its window starts on the day that page says it
    was last reviewed -- which is nearly useless and is the honest answer."""
    model = ListedEquityCost(where)
    assert model.covers(inside)
    assert not model.covers(outside)


def test_the_rate_a_market_charges_is_never_read_from_another_market():
    """Four markets, four rates, and no sharing: the bug this guards against
    is one lookup falling through to a neighbour's table."""
    charged = {}
    for where in markets():
        cost = ListedEquityCost(where).round_trip(
            a_trip_on(SAME_DAY_IN, OVERNIGHT_OUT))
        charged[where] = cost.parts["statutory"]
    assert charged == {
        "uk": pytest.approx(500.0),
        "france": pytest.approx(400.0),
        "italy": pytest.approx(200.0),
        "india": pytest.approx(200.0),
    }

