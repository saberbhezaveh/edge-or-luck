"""Retail forex, against the contract every market's cost model satisfies.

Task `p8b`. It stood on the plan as "waiting for demand" until 14 November
2026, when Saber overruled that: he decides what the demand is, and it is to be
made rather than waited for.

What is checked here beyond the nine inherited checks is the three decisions
`engine/markets/forex.py` declares -- the spread in the units of the price and
not in pips, the financing out of the submitted file and never out of a rate of
ours, and the sentence about the dealer, which is quoted from regulators rather
than written by us.
"""
import datetime as dt

import pytest

from engine.cost_contract import CostModelContract
from engine.costs import BUY, SELL, Leg, MissingInput, RoundTrip
from engine.markets.forex import (AGGRESSIVE, COVERS_FROM, FINANCING,
                                  PASSIVE, SPREAD, STYLE, ForexCost)

OPEN = dt.datetime(2026, 3, 2, 10, 0)
SHUT = dt.datetime(2026, 3, 2, 15, 0)
NEXT = dt.datetime(2026, 3, 4, 15, 0)


def a_trip(**overrides) -> RoundTrip:
    extras = {SPREAD: 0.00008}
    extras.update(overrides.pop("extras", {}))
    return RoundTrip(
        symbol=overrides.pop("symbol", "EURUSD"),
        entry=Leg(1.0850, 10000, BUY, overrides.pop("entry_at", OPEN)),
        exit=Leg(1.0875, 10000, SELL, overrides.pop("exit_at", SHUT)),
        extras=extras,
    )


class TestForexContract(CostModelContract):
    def model(self):
        return ForexCost()

    def trip(self, **overrides):
        return a_trip(**overrides)


# --- the spread is in the units of the price ----------------------------


def test_the_spread_is_charged_in_the_units_of_the_price():
    """Half the spread on each leg, and the leg's own size. 0.00008 of price on
    10,000 units is 80 cents of spread for the round trip."""
    cost = ForexCost().round_trip(a_trip())
    assert cost.parts[SPREAD] == pytest.approx(0.8)


def test_there_is_no_pip_in_this_model_at_all():
    """A pip is the last decimal place a platform shows, which is the
    submitter's platform's convention and not ours: the regulator pages this
    model was built from define none, and assuming 0.0001 would be out by a
    hundred on a yen pair. So the number asked for is in price units and
    nothing here converts anything."""
    source = open("engine/markets/forex.py", encoding="utf-8").read()
    code = [line for line in source.splitlines()
            if not line.lstrip().startswith("#")]
    body = "\n".join(code[code.index("import datetime as dt"):])
    assert "0.0001" not in body and "0.01" not in body
    assert "pip" not in body.lower()


def test_no_spread_is_refused_rather_than_taken_as_zero():
    bare = RoundTrip("EURUSD", a_trip().entry, a_trip().exit, extras={})
    with pytest.raises(MissingInput) as refused:
        ForexCost().round_trip(bare)
    assert "dealer is the market" in str(refused.value)


def test_a_resting_order_pays_no_spread_and_the_sheet_says_which_way():
    trip = a_trip(extras={STYLE: PASSIVE})
    assert ForexCost().round_trip(trip).parts[SPREAD] == 0.0
    said = " ".join(" ".join(ForexCost().assumptions(trip)).split())
    assert "makes a record look best" in said


# --- the financing comes out of the file --------------------------------


def test_an_intraday_trade_is_financed_by_nothing_and_needs_no_column():
    model = ForexCost()
    trip = a_trip()
    assert model.held_overnight(trip) is False
    assert model.round_trip(trip).parts["financing"] == 0.0
    assert "no overnight financing was charged" in " ".join(
        " ".join(model.assumptions(trip)).split())


def test_a_trade_held_overnight_without_its_financing_is_refused():
    model = ForexCost()
    trip = a_trip(exit_at=NEXT)
    assert model.held_overnight(trip) is True
    with pytest.raises(MissingInput) as refused:
        model.round_trip(trip)
    said = " ".join(str(refused.value).split())
    assert "no rate of ours can say by how much" in said
    assert "documents a rollover convention" in said


def test_financing_is_charged_as_the_file_wrote_it_including_a_credit():
    """A carry trade really is paid to hold the position, and `Cost` allows a
    negative part for exactly that."""
    model = ForexCost()
    paid = model.round_trip(a_trip(exit_at=NEXT, extras={FINANCING: 1.25}))
    credited = model.round_trip(a_trip(exit_at=NEXT, extras={FINANCING: -0.35}))
    assert paid.parts["financing"] == pytest.approx(1.25)
    assert credited.parts["financing"] == pytest.approx(-0.35)
    assert credited.total < paid.total


def test_the_financing_column_is_the_one_a_perpetual_already_uses():
    """One column, two markets: the reader already carries `funding` through
    and already reads it as money."""
    from engine.markets.crypto import FUNDING_PAID
    from engine.record import NUMERIC_OPTIONAL, OPTIONAL

    assert FINANCING == FUNDING_PAID
    assert FINANCING in OPTIONAL and FINANCING in NUMERIC_OPTIONAL
    assert ForexCost().carries == (FINANCING,)


# --- what the sheet says about the market itself ------------------------


def test_the_warning_is_what_the_regulators_said_and_not_more():
    said = " ".join(" ".join(ForexCost().assumptions(a_trip())).split())
    # Sourced: SEC/investor.gov and the CFTC's own bulletins.
    assert "no exchange and no central clearing house" in said
    assert "dealer was the counterparty" in said
    assert "may not be the best price available in the market" in said
    # NOT claimed: the CFTC tells a trader to compare prices with third
    # parties, so verification is possible -- by them, not by us.
    assert "cannot be verified" not in said
    assert "compare them with a third party" in said


def test_the_size_units_are_read_as_written_and_said_so():
    said = " ".join(" ".join(ForexCost().assumptions(a_trip())).split())
    assert "whether that is lots or units" in said
    assert "cannot move the result" in said


def test_a_size_in_lots_rather_than_units_moves_no_ratio():
    """The reason the units do not have to be known: the cost and the notional
    are both proportional to the size, so the ratio the sheet prints is the
    same number either way."""
    model = ForexCost()
    units = a_trip()
    lots = RoundTrip(units.symbol,
                     Leg(units.entry.price, units.entry.size / 100000.0,
                         units.entry.side, units.entry.at),
                     Leg(units.exit.price, units.exit.size / 100000.0,
                         units.exit.side, units.exit.at),
                     extras=units.extras)
    def per_notional(trip):
        return (model.round_trip(trip).total
                / (trip.entry.price * trip.entry.size))
    assert per_notional(units) == pytest.approx(per_notional(lots))


# --- the window, and why there is none ----------------------------------


def test_the_window_is_the_one_the_structure_was_read_for():
    """The first version of this model covered every date, on the argument that
    it publishes no rate. The contract refused it and the contract was right:
    the market's STRUCTURE is a dated claim too -- the sentence about there
    being no clearing house was read from a bulletin dated 20 July 2011, and
    what the retail market was before that was not checked here."""
    model = ForexCost()
    assert model.covers(dt.date(2026, 3, 2))
    assert model.covers(COVERS_FROM)
    assert not model.covers(COVERS_FROM - dt.timedelta(days=1))
    assert not model.covers(dt.date(1999, 1, 4))


def test_the_model_publishes_no_rate_of_its_own():
    """The test that would fail if somebody added a swap table: every figure in
    a forex cost is the submitter's own."""
    cost = ForexCost().round_trip(a_trip(extras={"commission_total": 0.7}))
    assert set(cost.parts) == {SPREAD, "commission", "financing"}
    assert cost.parts["commission"] == pytest.approx(0.7)


# --- the door on the page -----------------------------------------------


def test_the_seam_knows_this_market_and_asks_for_the_spread_in_price_units():
    import json

    from engine.browser import MARKETS, sheet_from_mapping

    assert "forex" in MARKETS
    columns = {name: name for name in
               ("symbol", "entry_at", "exit_at", "direction", "entry_price",
                "exit_price", "size")}
    text = ("symbol,entry_at,exit_at,direction,entry_price,exit_price,size\n"
            "EURUSD,2026-03-02 10:00,2026-03-02 15:00,long,1.0850,1.0875,10000\n"
            "EURUSD,2026-03-03 10:00,2026-03-03 15:00,long,1.0860,1.0840,10000\n")
    priced = json.loads(sheet_from_mapping(text, columns, 1, market="forex",
                                           spread_price=0.00008))
    assert priced["ok"] is True
    flat = " ".join(priced["sheet"].split())
    assert "no central clearing house" in flat

    # And without it, the cost lines are unmeasured rather than invented.
    unpriced = json.loads(sheet_from_mapping(text, columns, 1, market="forex"))
    assert unpriced["ok"] is True
    assert "C1" in unpriced["sheet"]


# --- the sheet may not contradict its own sourced line -------------------


def _forex_sheet_with_a_commission_column() -> str:
    """A priced forex sheet whose commission came out of the file."""
    import json

    from engine.browser import sheet_from_mapping

    columns = {name: name for name in
               ("symbol", "entry_at", "exit_at", "direction", "entry_price",
                "exit_price", "size", "commission")}
    text = ("symbol,entry_at,exit_at,direction,entry_price,exit_price,size,"
            "commission\n"
            "EURUSD,2026-03-02 10:00,2026-03-02 15:00,long,1.0850,1.0875,10000,2.5\n"
            "EURUSD,2026-03-03 10:00,2026-03-03 15:00,long,1.0860,1.0840,10000,2.5\n")
    answer = json.loads(sheet_from_mapping(text, columns, 1, market="forex",
                                           spread_price=0.00008))
    assert answer["ok"] is True
    return " ".join(answer["sheet"].split())


def test_the_sheet_does_not_charge_an_exchange_fee_in_a_market_it_says_has_no_exchange():
    """Found by reading the live sheet, not by a test: C1 said "retail forex
    has no exchange and no central clearing house" and then, eight lines down,
    "Exchange and regulatory fees were added on top of it". Both sentences
    were on the same sheet and one of them was false."""
    flat = _forex_sheet_with_a_commission_column()
    assert "no exchange and no central clearing house" in flat
    assert "Exchange and regulatory fees were added" not in flat


def test_the_sheet_says_whose_figures_the_cost_is_made_of():
    """The other sentence would have been wrong too: the declared spread IS
    charged, so "nothing of ours was added on top of it" is not available
    either. What is true is that every figure came from the submitter."""
    flat = _forex_sheet_with_a_commission_column()
    assert "every figure in this cost is one you supplied" in flat
    assert "wrong in your favour" in flat
