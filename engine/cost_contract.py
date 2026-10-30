"""The contract every cost model must satisfy, as a reusable test base.

A new market's model imports `CostModelContract`, names its model and a trade
it can price, and inherits nine checks. The checks are not style: each one
corresponds to a way a cost model has actually been wrong.
"""
import datetime as dt

import pytest

from engine.costs import BUY, SELL, Cost, Leg, MissingInput, OutOfRange, RoundTrip


class CostModelContract:
    """Subclass in a test module, set `model()` and `trip()`, inherit the checks."""

    def model(self):
        raise NotImplementedError("the contract needs a model to test")

    def trip(self, **overrides) -> RoundTrip:
        raise NotImplementedError("the contract needs a trade this model can price")

    # --- identity -------------------------------------------------------

    def test_declares_market_and_currency(self):
        model = self.model()
        assert model.market, "a model must say which market it is for"
        assert model.currency, "a model must say what currency it charges in"

    def test_whatever_it_assumed_comes_back_as_sentences(self):
        """A model may assume; it may not assume quietly. Whatever it took on
        faith is printed on the sheet, so it has to be readable English."""
        said = self.model().assumptions(self.trip())
        assert isinstance(said, tuple)
        for line in said:
            assert isinstance(line, str) and line.strip()
            assert len(line.split()) > 3, "an assumption has to be a sentence"

    def test_declares_what_a_point_of_its_own_instrument_is_worth(self):
        """Without it, a cost in money over a stop in price units is not R.
        One for a share, fifty for an E-mini S&P contract; either way the model
        says so rather than the arithmetic assuming."""
        model = self.model()
        point = model.point_value(self.trip().symbol)
        assert point is not None and point > 0, (
            "the model does not say what a price move of 1.0 on one unit of its "
            "own example instrument is worth")

    # --- the parts are the whole ----------------------------------------

    def test_parts_sum_to_total(self):
        cost = self.model().round_trip(self.trip())
        assert isinstance(cost, Cost)
        assert cost.parts, "a cost with no breakdown cannot be checked by anyone"
        assert cost.total == pytest.approx(sum(cost.parts.values()), abs=1e-9)

    def test_currency_matches_the_model(self):
        model = self.model()
        assert model.round_trip(self.trip()).currency == model.currency

    # --- fees and spread are never a gift -------------------------------

    def test_fee_and_spread_parts_are_not_negative(self):
        cost = self.model().round_trip(self.trip())
        for name, value in cost.parts.items():
            if ("carry" in name or "funding" in name or "swap" in name
                    or "rebate" in name):
                # Financing really can be paid TO the holder, and so can a
                # maker rebate: on the first real crypto records inspected,
                # several addresses were 95-100% maker and were PAID to
                # trade. A guard that forbade that would have been a guard
                # against the truth.
                continue
            assert value >= 0, "{} came out negative at {}".format(name, value)

    # --- size ------------------------------------------------------------

    def test_zero_size_costs_nothing(self):
        trip = self.trip()
        empty = RoundTrip(
            symbol=trip.symbol,
            entry=Leg(trip.entry.price, 0, trip.entry.side, trip.entry.at),
            exit=Leg(trip.exit.price, 0, trip.exit.side, trip.exit.at),
            extras=trip.extras,
        )
        assert self.model().round_trip(empty).total == pytest.approx(0.0, abs=1e-9)

    def test_cost_does_not_fall_when_size_rises(self):
        model = self.model()
        small = self.trip()
        big = RoundTrip(
            symbol=small.symbol,
            entry=Leg(small.entry.price, small.entry.size * 10, small.entry.side, small.entry.at),
            exit=Leg(small.exit.price, small.exit.size * 10, small.exit.side, small.exit.at),
            extras=small.extras,
        )
        assert model.round_trip(big).total >= model.round_trip(small).total

    # --- determinism -----------------------------------------------------

    def test_same_input_same_answer(self):
        model = self.model()
        trip = self.trip()
        assert model.round_trip(trip).total == model.round_trip(trip).total

    # --- the two rules that were paid for in bugs ------------------------

    def test_an_absent_fact_raises_rather_than_defaulting(self):
        """Strip the extras the model needs; it must refuse, not guess."""
        trip = self.trip()
        if not trip.extras:
            pytest.skip("this model needs nothing beyond the fills")
        bare = RoundTrip(trip.symbol, trip.entry, trip.exit, extras={})
        with pytest.raises(MissingInput):
            self.model().round_trip(bare)

    def test_refuses_a_date_its_rates_were_not_read_for(self):
        model = self.model()
        trip = self.trip()
        assert model.covers(trip.on), "the model cannot price its own example trade"
        long_ago = dt.date(1970, 1, 1)
        assert not model.covers(long_ago), (
            "the model claims to know 1970's fee schedule; "
            "a model that covers every date has no dated rates"
        )
        stale = RoundTrip(
            symbol=trip.symbol,
            entry=Leg(trip.entry.price, trip.entry.size, trip.entry.side,
                      dt.datetime.combine(long_ago, trip.entry.at.time(), trip.entry.at.tzinfo)),
            exit=Leg(trip.exit.price, trip.exit.size, trip.exit.side,
                     dt.datetime.combine(long_ago, trip.exit.at.time(), trip.exit.at.tzinfo)),
            extras=trip.extras,
        )
        with pytest.raises(OutOfRange):
            model.round_trip(stale)
