"""Crypto: the market where the largest cost is not on the trade.

`p7a`. A stock or a futures contract costs what it costs when you trade it. A
perpetual also charges you for HOLDING it -- the whole notional, times the
funding rate, every settlement, for as long as the position is open. Unlike a
fee it is not bounded by the trade.

The model publishes no rates, and the tests below are mostly about that: the
venue is the broker in this market, so there is no fee that is independent of
who the submitter traded with, and every figure comes out of their own export.
What the model contributes is the structure, the refusals, and saying out loud
which part was supplied rather than measured.
"""
import datetime as dt

import pytest

from engine.cost_contract import CostModelContract
from engine.costs import BUY, SELL, Leg, MissingInput, OutOfRange, RoundTrip
from engine.markets.crypto import (AGGRESSIVE, BPS, COVERS_FROM, FEES_PAID,
                                   FUNDING_PAID, PASSIVE, SPREAD_BPS, STYLE,
                                   CryptoPerpetualCost, CryptoSpotCost,
                                   is_inverse)

OPENED = dt.datetime(2025, 6, 2, 9, 35)
CLOSED = dt.datetime(2025, 6, 5, 11, 5)


def a_trip(symbol="BTCUSDT", size=0.5, **extras):
    how = {FEES_PAID: 36.3, FUNDING_PAID: 42.0, SPREAD_BPS: 1.0}
    how.update(extras)
    return RoundTrip(symbol,
                     Leg(60000.0, size, BUY, OPENED),
                     Leg(61000.0, size, SELL, CLOSED),
                     how)


class TestPerpetualContract(CostModelContract):
    def model(self):
        return CryptoPerpetualCost()

    def trip(self, **overrides):
        return a_trip(**overrides)


class TestSpotContract(CostModelContract):
    def model(self):
        return CryptoSpotCost()

    def trip(self, **overrides):
        extras = {FEES_PAID: 36.3, SPREAD_BPS: 1.0}
        extras.update(overrides)
        return RoundTrip("BTCUSDT",
                         Leg(60000.0, 0.5, BUY, OPENED),
                         Leg(61000.0, 0.5, SELL, CLOSED),
                         extras)


# --- the parts ----------------------------------------------------------


def test_the_cost_is_the_fee_the_spread_and_the_bill_for_holding_it():
    cost = CryptoPerpetualCost().round_trip(a_trip())
    assert set(cost.parts) == {"fees", "rebates", "spread", "funding"}
    assert cost.parts["fees"] == pytest.approx(36.3)
    assert cost.parts["funding"] == pytest.approx(42.0)
    # Half the spread on each leg, measured from the mid, so a round trip that
    # crosses both ways pays the whole of it once.
    assert cost.parts["spread"] == pytest.approx(
        (60000.0 * 0.5 + 61000.0 * 0.5) * 1.0 / BPS / 2)
    assert cost.total == pytest.approx(sum(cost.parts.values()))


def test_spot_is_charged_for_nothing_it_did_not_trade():
    """No funding line at all, rather than a funding line of zero: a zero says
    we looked and it was nothing, and here there was nothing to look at."""
    cost = CryptoSpotCost().round_trip(
        RoundTrip("BTCUSDT", Leg(60000.0, 0.5, BUY, OPENED),
                  Leg(61000.0, 0.5, SELL, CLOSED),
                  {FEES_PAID: 36.3, SPREAD_BPS: 1.0}))
    assert "funding" not in cost.parts


def test_funding_can_be_negative_because_the_market_really_pays_the_holder():
    """A short in a market where longs are paying is paid to hold. That is the
    one part of a cost allowed to come out below zero."""
    cost = CryptoPerpetualCost().round_trip(a_trip(**{FUNDING_PAID: -18.0}))
    assert cost.parts["funding"] == pytest.approx(-18.0)
    assert cost.total < cost.parts["fees"] + cost.parts["spread"]


def test_a_resting_order_crosses_no_spread():
    cost = CryptoPerpetualCost().round_trip(a_trip(**{STYLE: PASSIVE}))
    assert cost.parts["spread"] == 0.0


# --- what it refuses to invent ------------------------------------------


def test_without_a_funding_figure_nothing_is_priced_and_the_sentence_says_why():
    """The whole point of this market. A record priced without funding is a
    record priced without the part that grows while you hold it."""
    trip = a_trip()
    bare = RoundTrip(trip.symbol, trip.entry, trip.exit,
                     {FEES_PAID: 36.3, SPREAD_BPS: 1.0})
    with pytest.raises(MissingInput) as refused:
        CryptoPerpetualCost().round_trip(bare)
    said = str(refused.value)
    assert "not bounded by the trade" in said
    assert "FUNDING_FEE" in said, "and it says which file to look in"
    assert "cannot be attributed" in said, "and what we will not do for them"


def test_without_a_fee_figure_it_will_not_pick_a_rate():
    """In this market the venue is the broker. There is no published number
    that would be true of somebody's fills."""
    trip = a_trip()
    bare = RoundTrip(trip.symbol, trip.entry, trip.exit,
                     {FUNDING_PAID: 42.0, SPREAD_BPS: 1.0})
    with pytest.raises(MissingInput) as refused:
        CryptoPerpetualCost().round_trip(bare)
    assert "the venue is the broker" in str(refused.value)


def test_without_a_spread_it_does_not_charge_nothing():
    """Charging nothing is the assumption that makes a record look best, which
    is the one direction a cost may not be wrong in."""
    trip = a_trip()
    bare = RoundTrip(trip.symbol, trip.entry, trip.exit,
                     {FEES_PAID: 36.3, FUNDING_PAID: 42.0})
    with pytest.raises(MissingInput) as refused:
        CryptoPerpetualCost().round_trip(bare)
    assert "no exchange minimum" in str(refused.value)


@pytest.mark.parametrize("symbol", ["BTCUSD_PERP", "BTC-USD-SWAP",
                                    "eth-usd-swap", "ETHUSD_PERP"])
def test_a_coin_margined_contract_is_declined_by_name(symbol):
    """Its position value is size DIVIDED by price, so a stop in price units
    is not the multiple of risk the rest of the sheet treats it as."""
    assert is_inverse(symbol)
    with pytest.raises(MissingInput) as refused:
        CryptoPerpetualCost().round_trip(a_trip(symbol=symbol))
    assert "coin-margined" in str(refused.value)


@pytest.mark.parametrize("symbol", ["BTCUSDT", "ETH-USDT-SWAP", "SOLUSDC",
                                    "BTC/USDT"])
def test_a_stablecoin_quoted_pair_is_priced(symbol):
    assert not is_inverse(symbol)
    assert CryptoPerpetualCost().point_value(symbol) == 1.0


def test_a_negative_fee_is_a_rebate_and_is_charged_as_one():
    """On the first real records inspected, several addresses were 95-100%
    maker: the venue PAID them to trade. A model that refused a negative fee
    would have been refusing the truth. It goes under its own name, so "a fee
    is never negative" stays true as a guard."""
    cost = CryptoPerpetualCost().round_trip(a_trip(**{FEES_PAID: -12.5}))
    assert cost.parts["fees"] == 0.0
    assert cost.parts["rebates"] == pytest.approx(-12.5)
    assert cost.total == pytest.approx(sum(cost.parts.values()))


def test_a_record_that_was_paid_more_than_it_paid_has_a_cost_below_zero():
    cost = CryptoPerpetualCost().round_trip(
        a_trip(**{FEES_PAID: -100.0, FUNDING_PAID: -50.0, SPREAD_BPS: 0.0}))
    assert cost.total == pytest.approx(-150.0)


def test_a_negative_spread_is_still_not_a_spread():
    """A rebate is money. A spread narrower than nothing is not a thing."""
    with pytest.raises(ValueError):
        CryptoPerpetualCost().round_trip(a_trip(**{SPREAD_BPS: -1.0}))


def test_a_record_older_than_the_mechanism_we_checked_is_refused():
    old = RoundTrip("BTCUSDT",
                    Leg(60000.0, 0.5, BUY, dt.datetime(2015, 6, 2, 9, 35)),
                    Leg(61000.0, 0.5, SELL, dt.datetime(2015, 6, 5, 11, 5)),
                    {FEES_PAID: 1.0, FUNDING_PAID: 1.0, SPREAD_BPS: 1.0})
    with pytest.raises(OutOfRange):
        CryptoPerpetualCost().round_trip(old)
    assert COVERS_FROM.year == 2020


# --- the arithmetic, against the venue's own worked example -------------


def test_the_venues_own_worked_example_comes_out_at_the_venues_own_number():
    """From OKX's funding documentation: ten BTCUSDT contracts of 0.01 BTC at
    a mark of 60,000 USDT is 6,000 USDT of position value, and at a funding
    rate of 0.1% the fee is 6 USDT.

    We do not compute that -- the funding a position paid comes out of the
    submitter's ledger, because the settlement convention differs by venue and
    three of the four inputs are in no export. What this pins is that the
    figure reaches the cost untouched: 6 USDT in, 6 USDT charged.
    """
    notional = 10 * 0.01 * 60000.0
    assert notional == 6000.0
    due = notional * 0.001
    assert due == pytest.approx(6.0)

    trip = RoundTrip("BTCUSDT",
                     Leg(60000.0, 0.1, BUY, OPENED),
                     Leg(60000.0, 0.1, SELL, CLOSED),
                     {FEES_PAID: 0.0, FUNDING_PAID: due, SPREAD_BPS: 0.0})
    cost = CryptoPerpetualCost().round_trip(trip)
    assert cost.parts["funding"] == pytest.approx(6.0)
    assert cost.total == pytest.approx(6.0)


# --- what it says it took on faith --------------------------------------


def test_the_spread_is_declared_as_supplied_and_not_measured():
    said = " ".join(CryptoPerpetualCost().assumptions(a_trip()))
    assert "IT WAS NOT MEASURED" in said
    assert "no exchange minimum" in said
    assert "1 basis point" in said and "1 basis points" not in said


def test_a_locked_book_is_declared_as_the_flattering_assumption():
    said = " ".join(CryptoPerpetualCost().assumptions(a_trip(**{SPREAD_BPS: 0.0})))
    assert "makes a record look best" in said


def test_resting_orders_are_declared_too():
    said = " ".join(CryptoPerpetualCost().assumptions(a_trip(**{STYLE: PASSIVE})))
    assert "resting" in said and "makes a record look best" in said
