"""The cost-model contract, and US equities as its first subject.

Every market added later brings its own module like this one: name the model,
name a trade it can price, inherit the nine checks. A model that does not pass
them does not go in the engine.
"""
import datetime as dt

import pytest

from engine.cost_contract import CostModelContract
from engine.costs import BUY, SELL, Cost, Leg, MissingInput, OutOfRange, RoundTrip, in_bps, in_r
from engine.markets.us_equity import PASSIVE, USEquityCost

WHEN = dt.datetime(2026, 3, 12, 10, 30)
LATER = dt.datetime(2026, 3, 12, 15, 45)


def a_long(**extras):
    """100 shares of a $182 stock, bought and sold the same day, penny-wide."""
    return RoundTrip(
        symbol="AAPL",
        entry=Leg(182.40, 100, BUY, WHEN),
        exit=Leg(184.10, 100, SELL, LATER),
        extras=dict({"spread": 0.01}, **extras),
    )


class TestUSEquityContract(CostModelContract):
    def model(self):
        return USEquityCost()

    def trip(self, **overrides):
        return a_long(**overrides)


# --- what is specific to this market, beyond the contract ----------------


def test_the_sell_leg_carries_the_sec_fee_and_the_buy_leg_does_not():
    """Section 31 is charged on sales only, so a long and a short of the same
    shape are not priced alike: the short sells first, at the entry price."""
    model = USEquityCost()
    long_cost = model.round_trip(a_long())
    short = RoundTrip(
        symbol="AAPL",
        entry=Leg(182.40, 100, SELL, WHEN),
        exit=Leg(184.10, 100, BUY, LATER),
        extras={"spread": 0.01},
    )
    short_cost = model.round_trip(short)
    assert long_cost.parts["sec"] > 0 and short_cost.parts["sec"] > 0
    # The long sells at 184.10, the short at 182.40, so the fee differs.
    assert long_cost.parts["sec"] != short_cost.parts["sec"]


def test_a_spread_tighter_than_the_tick_in_force_is_refused():
    with pytest.raises(ValueError, match="tighter than"):
        USEquityCost().round_trip(a_long(spread=0.001))


def test_a_locked_market_is_priced_not_refused():
    cost = USEquityCost().round_trip(a_long(spread=0.0))
    assert cost.parts["spread"] == 0.0
    assert cost.total > 0          # the published fees are still charged


def test_a_resting_order_is_not_charged_the_spread():
    model = USEquityCost()
    crossing = model.round_trip(a_long())
    resting = model.round_trip(a_long(style=PASSIVE))
    assert resting.parts["spread"] == 0.0
    assert resting.total < crossing.total


def test_rates_are_not_claimed_for_trades_before_they_were_bounded():
    old = RoundTrip(
        symbol="AAPL",
        entry=Leg(182.40, 100, BUY, dt.datetime(2019, 3, 12, 10, 30)),
        exit=Leg(184.10, 100, SELL, dt.datetime(2019, 3, 12, 15, 45)),
        extras={"spread": 0.01},
    )
    with pytest.raises(OutOfRange):
        USEquityCost().round_trip(old)


# --- the two conversions --------------------------------------------------


def test_cost_in_r_divides_by_what_was_risked_not_by_notional():
    """The mistake this exists to prevent: 100 shares at $182 with a $1.90 stop
    risks $190, not $18,240. Dividing by notional makes the cost look 96 times
    smaller than it is."""
    model = USEquityCost()
    cost = model.round_trip(a_long()).total
    risked = in_r(cost, stop_distance=1.90, size=100,
                  point_value=model.point_value("AAPL"))
    notional = in_bps(cost, price=182.40, size=100) / 10_000
    assert risked > notional * 90


def test_in_r_refuses_a_missing_stop_rather_than_assuming_one():
    with pytest.raises(MissingInput):
        in_r(1.0, stop_distance=None, size=100, point_value=1.0)


def test_in_r_refuses_to_form_r_without_a_point_value():
    """A cost in dollars over a stop in index points is not a multiple of
    anything. The number that joins them belongs to the market."""
    with pytest.raises(MissingInput, match="point value"):
        in_r(4.69, stop_distance=5.0, size=1, point_value=None)


def test_the_point_value_is_what_separates_a_contract_from_a_share():
    """Same cost, same stop, same size: fifty times the R if the point value is
    forgotten. This is the bug the interface was changed to make impossible."""
    as_shares = in_r(4.69, stop_distance=5.0, size=1, point_value=1.0)
    as_contracts = in_r(4.69, stop_distance=5.0, size=1, point_value=50.0)
    assert as_shares == pytest.approx(as_contracts * 50)
