"""Prediction markets: the fee is a published formula, so the arithmetic is
checkable by hand and the only judgements are which rate and whose rounding.

Two figures worth checking against the outside world, because every sheet for
these venues rests on them: 100 Polymarket sports shares at 50c cost $1.25, and
100 Kalshi contracts at 50c cost $1.75.
"""
import datetime as dt

import pytest

from engine.checks import c1_costs, inspect, to_frame
from engine.cost_contract import CostModelContract
from engine.costs import BUY, SELL, Leg, MissingInput, OutOfRange, RoundTrip
from engine.markets.prediction import (KALSHI_SCHEDULE_FROM, MAKER, NOTHING_BEFORE,
                                       POLYMARKET_FEES_FROM, POLYMARKET_RATES,
                                       POLYMARKET_REST_FROM, TABLE_IN_FORCE_FROM, TAKER,
                                       KalshiCost, PolymarketCost, fee)
from engine.record import ABSENT, LIVE, read
from engine.sheet import FAIL, NOT_RUN, PASS

NOW = dt.datetime(2026, 10, 5, 14, 0)
LATER = dt.datetime(2026, 10, 5, 19, 30)
BEFORE_FEES = dt.datetime(2025, 11, 2, 14, 0)


def a_position(entry=0.50, exit=0.62, contracts=100, at=NOW, done=LATER, **extras):
    return RoundTrip(
        symbol="will-x-happen",
        entry=Leg(entry, contracts, BUY, at),
        exit=Leg(exit, contracts, SELL, done),
        extras=dict(extras),
    )


class TestPolymarketContract(CostModelContract):
    def model(self):
        return PolymarketCost()

    def trip(self, **overrides):
        return a_position(category="sports", **overrides)


class TestKalshiContract(CostModelContract):
    def model(self):
        return KalshiCost()

    def trip(self, **overrides):
        return a_position(**overrides)


# --- the shape of the fee -----------------------------------------------


def test_the_fee_peaks_in_the_middle_and_almost_vanishes_at_the_ends():
    """p x (1-p) is a quarter at 50c and a twentieth at 5c. Worth knowing before
    reading a record full of longshots: the fee on a 5c contract is tiny, and
    the cost of being wrong about one is not."""
    middle = fee(0.50, 100, 0.05)
    edge = fee(0.05, 100, 0.05)
    assert middle == pytest.approx(1.25)
    assert edge == pytest.approx(0.2375)
    assert middle > edge * 5


def test_the_fee_is_symmetric_about_the_middle():
    assert fee(0.20, 100, 0.05) == pytest.approx(fee(0.80, 100, 0.05))


def test_a_price_outside_the_range_is_not_a_price():
    for impossible in (-0.1, 1.2, 2.0):
        with pytest.raises(ValueError, match="not a prediction-market price"):
            fee(impossible, 100, 0.05)


# --- Polymarket, by hand ------------------------------------------------


def test_a_hundred_sports_shares_at_fifty_cents_cost_a_dollar_twenty_five():
    """The venue's own worked example."""
    cost = PolymarketCost().round_trip(
        a_position(entry=0.50, exit=1.0, contracts=100, category="sports"))
    assert cost.total == pytest.approx(1.25)


def test_each_category_is_charged_its_published_rate():
    model = PolymarketCost()
    for category, rate in POLYMARKET_RATES.items():
        cost = model.round_trip(
            a_position(entry=0.50, exit=1.0, contracts=100, category=category))
        assert cost.total == pytest.approx(rate * 100 * 0.25), category


def test_a_world_event_market_is_free_and_says_so():
    trip = a_position(entry=0.50, exit=1.0, category="geopolitics")
    cost = PolymarketCost().round_trip(trip)
    assert cost.total == 0.0
    assert any("no fee on this venue" in line
               for line in PolymarketCost().assumptions(trip))


def test_a_maker_is_never_charged_on_polymarket():
    cost = PolymarketCost().round_trip(
        a_position(category="sports", style=MAKER))
    assert cost.total == 0.0


def test_the_category_is_required_because_it_is_the_whole_of_the_cost():
    with pytest.raises(MissingInput, match="no category"):
        PolymarketCost().round_trip(a_position())
    with pytest.raises(MissingInput, match="not a category this model"):
        PolymarketCost().round_trip(a_position(category="horoscopes"))


# --- Polymarket's history ------------------------------------------------


def test_before_a_category_had_a_fee_nothing_is_charged_and_that_is_a_fact():
    trip = a_position(at=BEFORE_FEES, done=BEFORE_FEES, category="politics",
                      entry=0.40, exit=1.0)
    cost = PolymarketCost().round_trip(trip)
    assert cost.total == 0.0
    said = PolymarketCost().assumptions(trip)
    assert any("charged no fee on politics markets until" in line for line in said)
    assert any("not an estimate of ours" in line for line in said)


def test_each_category_started_charging_on_its_own_day():
    model = PolymarketCost()
    assert model.fees_from("crypto") == POLYMARKET_FEES_FROM["crypto"]
    assert model.fees_from("sports") == POLYMARKET_FEES_FROM["sports"]
    assert model.fees_from("politics") == POLYMARKET_REST_FROM
    assert model.fees_from("geopolitics") is None


def test_the_stretch_where_the_rates_changed_is_refused_not_guessed():
    """Between the first fee and the table we hold, the rates moved twice and we
    have those moves from one source. A trade there is refused."""
    middle = dt.datetime(2026, 5, 1, 14, 0)
    with pytest.raises(OutOfRange, match="one source"):
        PolymarketCost().round_trip(
            a_position(at=middle, done=middle, category="sports"))


def test_a_category_that_had_not_started_charging_is_priced_inside_the_gap():
    """Politics paid nothing until 30 March 2026. A politics trade in February
    sits in the stretch `covers()` refuses for the table as a whole, and it is
    still priced -- at zero, which is a fact about the venue."""
    february = dt.datetime(2026, 2, 2, 14, 0)
    trip = a_position(at=february, done=february, category="politics")
    assert not PolymarketCost().covers(february.date())
    assert PolymarketCost().round_trip(trip).total == 0.0
    said = PolymarketCost().assumptions(trip)
    assert any("charged no fee on politics markets until" in line for line in said)


def test_a_category_that_had_started_charging_is_still_refused_in_the_gap():
    february = dt.datetime(2026, 2, 20, 14, 0)          # sports began 18 February
    with pytest.raises(OutOfRange, match="one source"):
        PolymarketCost().round_trip(
            a_position(at=february, done=february, category="sports"))


def test_a_position_that_runs_past_its_category_fee_start_is_refused():
    """Opened before politics charged and closed after: the exit was charged at
    a rate we cannot date, so the whole position is refused."""
    opened = dt.datetime(2026, 3, 1, 14, 0)
    closed = dt.datetime(2026, 4, 2, 14, 0)
    with pytest.raises(OutOfRange):
        PolymarketCost().round_trip(
            a_position(at=opened, done=closed, category="politics"))


def test_a_market_free_today_is_not_assumed_free_in_the_gap():
    """Geopolitics is zero in today's table. That is not a statement about the
    months the rates moved in, so it is refused there rather than let through."""
    february = dt.datetime(2026, 2, 2, 14, 0)
    with pytest.raises(OutOfRange):
        PolymarketCost().round_trip(
            a_position(at=february, done=february, category="geopolitics"))


def test_a_gap_date_without_a_category_asks_for_the_category():
    february = dt.datetime(2026, 2, 2, 14, 0)
    with pytest.raises(MissingInput):
        PolymarketCost().round_trip(a_position(at=february, done=february))


def test_a_position_opened_free_and_closed_under_the_fee_is_charged():
    """Bought in December 2025, before politics charged; sold under today's
    table. The exit paid a fee, so the position is charged -- on both legs,
    which overstates it and never understates it."""
    opened = dt.datetime(2025, 12, 1, 14, 0)
    closed = dt.datetime(2026, 10, 5, 14, 0)
    cost = PolymarketCost().round_trip(
        a_position(at=opened, done=closed, category="politics"))
    assert cost.total > 0


def test_the_window_is_dated_at_both_ends():
    model = PolymarketCost()
    assert not model.covers(dt.date(1970, 1, 1))
    assert not model.covers(dt.date(2019, 12, 31))
    assert model.covers(NOTHING_BEFORE)
    assert model.covers(TABLE_IN_FORCE_FROM)
    assert not model.covers(dt.date.today() + dt.timedelta(days=1))


# --- Kalshi, by hand -----------------------------------------------------


def test_a_hundred_kalshi_contracts_at_fifty_cents_cost_a_dollar_seventy_five():
    cost = KalshiCost().round_trip(a_position(entry=0.50, exit=1.0, contracts=100))
    assert cost.total == pytest.approx(1.75)


def test_kalshi_rounds_the_fee_up_to_the_cent_because_the_venue_does():
    """One contract at 50c is 1.75 cents of fee, and the schedule rounds up."""
    cost = KalshiCost().round_trip(a_position(entry=0.50, exit=1.0, contracts=1))
    assert cost.total == pytest.approx(0.02)


def test_a_fee_that_is_already_whole_cents_is_not_rounded_up_again():
    """100 contracts at 50c is exactly $1.75. Floating point makes that divide
    into 175.00000000000003 cents, and a ceiling on that charges an extra cent
    for nothing. This is the test that caught it."""
    assert KalshiCost().round_trip(
        a_position(entry=0.50, exit=1.0, contracts=100)).total == pytest.approx(1.75)


def test_a_kalshi_maker_pays_nothing_by_default_and_the_sheet_says_why():
    trip = a_position(style=MAKER, entry=0.50, exit=1.0)
    assert KalshiCost().round_trip(trip).total == 0.0
    assert any("set to zero and pay no fee" in line
               for line in KalshiCost().assumptions(trip))


def test_a_series_with_its_own_multiplier_is_charged_by_it():
    plain = KalshiCost().round_trip(a_position(entry=0.50, exit=1.0)).total
    doubled = KalshiCost().round_trip(
        a_position(entry=0.50, exit=1.0, multiplier=2)).total
    free = KalshiCost().round_trip(
        a_position(entry=0.50, exit=1.0, multiplier=0)).total
    assert plain == pytest.approx(1.75)
    assert doubled == pytest.approx(3.50)
    assert free == 0.0


def test_a_kalshi_trade_before_the_schedule_was_effective_is_refused():
    old = dt.datetime(2026, 1, 2, 14, 0)
    with pytest.raises(OutOfRange, match=str(KALSHI_SCHEDULE_FROM)):
        KalshiCost().round_trip(a_position(at=old, done=old))


# --- a settlement is not a trade ----------------------------------------


@pytest.mark.parametrize("ended", [0.0, 1.0])
def test_a_position_held_to_the_result_pays_one_fee_not_two(ended):
    """Neither venue quotes outside one cent to ninety-nine, so an exit at 0 or
    1 was a resolution -- and neither charges to settle."""
    model = PolymarketCost()
    held = model.round_trip(a_position(entry=0.50, exit=ended, category="sports"))
    sold = model.round_trip(a_position(entry=0.50, exit=0.50, category="sports"))
    assert held.total == pytest.approx(sold.total / 2)
    assert any("held to the result rather than sold" in line
               for line in model.assumptions(
                   a_position(entry=0.50, exit=ended, category="sports")))


def test_an_entry_at_a_price_nobody_could_have_paid_is_refused():
    for impossible in (0.0, 1.0):
        with pytest.raises(ValueError, match="not a price anyone could have paid"):
            PolymarketCost().round_trip(
                a_position(entry=impossible, category="sports"))


# --- through the engine -------------------------------------------------


def positions(count=48, per_day=8):
    """A trader's month: several positions a day across four markets."""
    rows = []
    for i in range(count):
        day = 2 + (i // per_day)
        entry = 0.35 + (i % 5) * 0.05
        ended = 1.0 if i % 3 else 0.0
        rows.append({
            "symbol": "market-{}".format(i % 4),
            "entry_at": "2026-10-{:02d} 14:00".format(day),
            "exit_at": "2026-10-{:02d} 19:30".format(day),
            "direction": "long",
            "entry_price": entry,
            "exit_price": ended,
            "size": 100,
            "stop_price": "",
            "category": "politics",
        })
    return rows


def test_a_prediction_market_record_needs_no_translation_to_be_read():
    """Unlike a bet, a contract IS a price. Nothing is mapped."""
    record = read(positions(), provenance=LIVE, variants_tried=4,
                  extras_columns=("category",))
    frame = to_frame(record, PolymarketCost())
    assert frame["priced"].all()
    assert record.stops == ABSENT
    # The first position resolved to nothing and the second resolved to one.
    assert frame["gross"][0] == pytest.approx((0.0 - 0.35) * 100)
    assert frame["gross"][1] == pytest.approx((1.0 - 0.40) * 100)


def test_the_whole_sheet_comes_out_for_a_polymarket_record():
    record = read(positions(), provenance=LIVE, variants_tried=4,
                  extras_columns=("category",))
    sheet = inspect(record, PolymarketCost())
    assert [f.code for f in sheet.findings] == [
        "G1", "G2", "G3", "C1", "C2", "C3", "C4", "C5", "A1", "A2"]
    # C3 used to be NOT_RUN here on the grounds that there is no stop, hence no
    # R. The bar was never in R (docs/economic-bar-without-r.md, 1 Nov 2026), so
    # it runs, measured against the money put on the market.
    assert sheet.by_code("C3").outcome in (PASS, FAIL)
    assert "basis points" in sheet.by_code("C3").says
    said = sheet.by_code("C1").says
    assert "crossed the book" in said, "the taker assumption is declared"
    assert "held to the result" in said
