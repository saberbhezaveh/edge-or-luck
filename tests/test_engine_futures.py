"""CME futures, through the contract and then on its own terms.

The two numbers this market exists to get right are the tick value and the
point value, because the research's whole scale is R -- a multiple of the stop
-- and a stop on an ES contract is quoted in index points while the cost is in
dollars. Forgetting the $50 a point makes a 0.019R cost read as 0.938R.
"""
import datetime as dt

import pytest

from engine.checks import c1_costs, how_far_it_moved, inspected_two_ways, to_frame
from engine.cost_contract import CostModelContract
from engine.costs import BUY, SELL, Leg, MissingInput, OutOfRange, RoundTrip, in_r
from engine.markets.futures import (CONTRACTS, COVERS_FROM, NFA_PER_SIDE, ONE_TICK,
                                    PASSIVE, CMEFuturesCost, doubled_spread, root_of)
from engine.sheet import NOT_RUN, PASS
from engine.record import FROM_FILE, LIVE, read

WHEN = dt.datetime(2025, 6, 2, 9, 35)
LATER = dt.datetime(2025, 6, 2, 11, 5)
NEEDS = {"commission": 0.35, "spread_ticks": ONE_TICK}


def a_long(symbol="ESZ5", size=1, **extras):
    """One E-mini S&P bought at 5312.25 and sold five points higher."""
    return RoundTrip(
        symbol=symbol,
        entry=Leg(5312.25, size, BUY, WHEN),
        exit=Leg(5317.25, size, SELL, LATER),
        extras=dict(NEEDS, **extras),
    )


class TestCMEFuturesContract(CostModelContract):
    def model(self):
        return CMEFuturesCost()

    def trip(self, **overrides):
        return a_long(**overrides)


# --- the contract code, which is where a lookup goes wrong ---------------


@pytest.mark.parametrize("written,root", [
    ("ESZ5", "ES"), ("ESZ25", "ES"), ("ESZ2025", "ES"), ("/ES", "ES"),
    ("ES.Z25", "ES"), ("es", "ES"), (" ESM6 ", "ES"),
    ("MESZ5", "MES"), ("MNQH26", "MNQ"), ("NQ", "NQ"),
])
def test_the_month_code_comes_off_without_eating_the_root(written, root):
    assert root_of(written) == root


def test_a_micro_is_not_read_as_its_full_size_contract():
    """MESZ5 priced as an ES is ten times the tick value. Stripping the code
    before the lookup is what prevents it; stripping after would read the M."""
    model = CMEFuturesCost()
    assert model.point_value("MESZ5") == pytest.approx(5.0)
    assert model.point_value("ESZ5") == pytest.approx(50.0)


def test_a_contract_with_no_published_rate_here_is_refused_not_guessed():
    with pytest.raises(MissingInput, match="not a contract this model has rates for"):
        CMEFuturesCost().round_trip(a_long(symbol="CLZ5"))


# --- the point value, which is the reason this task touched the interface -


@pytest.mark.parametrize("symbol,point", [
    ("ESZ5", 50.0), ("MESZ5", 5.0), ("NQZ5", 20.0), ("MNQZ5", 2.0),
])
def test_what_one_point_is_worth_on_each_contract(symbol, point):
    assert CMEFuturesCost().point_value(symbol) == pytest.approx(point)


def test_the_point_value_is_the_tick_value_over_the_tick_size():
    model = CMEFuturesCost()
    for root, (tick_size, tick_value, _) in CONTRACTS.items():
        assert model.point_value(root) == pytest.approx(tick_value / tick_size)


def test_a_cost_in_dollars_over_a_stop_in_points_needs_the_point_value():
    """The whole reason `in_r` was changed. Five ES points is $250 of risk, so
    this model's $15.99 round trip is 0.064R -- and 3.20R if the fifty is
    forgotten, which is a cost larger than everything at stake.

    The first version of this test asserted 0.019R and 0.938R, which were my
    arithmetic and not the model's: they left the tick out of the cost. The
    measured numbers are below."""
    model = CMEFuturesCost()
    cost = model.round_trip(a_long()).total
    right = in_r(cost, stop_distance=5.0, size=1, point_value=model.point_value("ESZ5"))
    wrong = in_r(cost, stop_distance=5.0, size=1, point_value=1.0)
    assert right == pytest.approx(cost / 250.0)
    assert wrong == pytest.approx(right * 50)
    assert right == pytest.approx(0.063976, rel=1e-4)
    assert wrong == pytest.approx(3.19880, rel=1e-4)
    assert wrong > 1.0, "a cost larger than the risk, which is what the bug looks like"


# --- what is charged ------------------------------------------------------


def test_the_published_fees_are_charged_on_both_sides():
    cost = CMEFuturesCost().round_trip(a_long())
    _, _, exchange = CONTRACTS["ES"]
    assert cost.parts["exchange"] == pytest.approx(2 * exchange)
    assert cost.parts["regulatory"] == pytest.approx(2 * NFA_PER_SIDE)
    assert cost.parts["commission"] == pytest.approx(2 * 0.35)


def test_a_round_trip_crossing_both_ways_pays_one_whole_tick():
    """Half a tick a leg from the mid, which is the one-tick round turn every
    futures trader prices slippage at."""
    cost = CMEFuturesCost().round_trip(a_long())
    assert cost.parts["spread"] == pytest.approx(12.50)


def test_a_resting_order_that_was_taken_pays_no_spread():
    cost = CMEFuturesCost().round_trip(a_long(style=PASSIVE))
    assert cost.parts["spread"] == 0.0
    assert cost.total < CMEFuturesCost().round_trip(a_long()).total


def test_the_spread_scales_with_size_and_so_do_the_fees():
    one = CMEFuturesCost().round_trip(a_long(size=1)).total
    ten = CMEFuturesCost().round_trip(a_long(size=10)).total
    assert ten == pytest.approx(10 * one)


def test_the_whole_cost_of_one_es_round_trip_is_the_sum_of_its_published_parts():
    """Arithmetic a reader can check by hand: $12.50 the tick, $2.772 exchange,
    $0.022 NFA, $0.70 commission."""
    cost = CMEFuturesCost().round_trip(a_long())
    assert cost.total == pytest.approx(12.50 + 2 * 1.386 + 2 * 0.011 + 2 * 0.35)


# --- the two things it will not invent ------------------------------------


def test_the_broker_commission_is_required_because_there_is_no_median_to_use():
    bare = RoundTrip("ESZ5", a_long().entry, a_long().exit,
                     extras={"spread_ticks": ONE_TICK})
    with pytest.raises(MissingInput, match="commission"):
        CMEFuturesCost().round_trip(bare)


def test_the_spread_is_required_and_the_message_says_what_to_pass():
    bare = RoundTrip("ESZ5", a_long().entry, a_long().exit,
                     extras={"commission": 0.35})
    with pytest.raises(MissingInput, match="spread_ticks=ONE_TICK"):
        CMEFuturesCost().round_trip(bare)


def test_a_spread_tighter_than_the_tick_is_refused_as_a_data_error():
    with pytest.raises(ValueError, match="tighter than the tick"):
        CMEFuturesCost().round_trip(a_long(spread_ticks=0.5))


def test_a_locked_book_is_priced_rather_than_refused():
    """Zero ticks is not an error: it is a book with no spread to cross."""
    cost = CMEFuturesCost().round_trip(a_long(spread_ticks=0.0))
    assert cost.parts["spread"] == 0.0
    assert cost.total > 0


# --- the window -----------------------------------------------------------


def test_a_trade_before_the_fee_change_is_refused_rather_than_mispriced():
    old = dt.datetime(2023, 6, 2, 9, 35)
    trip = RoundTrip("ESZ5", Leg(4300.0, 1, BUY, old), Leg(4305.0, 1, SELL, old),
                     extras=dict(NEEDS))
    with pytest.raises(OutOfRange, match=str(COVERS_FROM)):
        CMEFuturesCost().round_trip(trip)


# --- through the engine ---------------------------------------------------


def futures_rows(count=3):
    out = []
    for i in range(count):
        out.append({
            "symbol": "ESZ5",
            "entry_at": "2025-06-0{} 09:35".format(i + 2),
            "exit_at": "2025-06-0{} 11:05".format(i + 2),
            "direction": "long",
            "entry_price": 5312.25,
            "exit_price": 5317.25 + i * 0.25,
            "size": 1,
            "stop_price": 5307.25,
        })
    return out


def test_a_futures_record_is_measured_in_r_against_its_own_point_value():
    record = read(futures_rows(), provenance=LIVE, variants_tried=12)
    frame = to_frame(record, CMEFuturesCost(), lambda trade: dict(NEEDS))
    assert frame["priced"].all()
    assert all(value == 50.0 for value in frame["point_value"])
    # Five points on one contract is $250 gross, and the risk is also $250.
    assert frame["gross"][0] == pytest.approx(250.0)
    assert frame["net_r"][0] == pytest.approx((250.0 - 15.994) / 250.0, rel=1e-6)


def test_the_basis_point_column_does_not_double_count_the_point_value():
    """It is in the money on top and in the notional underneath, so it cancels.
    Five points on 5312.25 is 9.41bp whether the contract is a Micro or not."""
    record = read(futures_rows(1), provenance=LIVE, variants_tried=12)
    big = to_frame(record, CMEFuturesCost(), lambda trade: dict(NEEDS))
    small = to_frame(
        read([dict(row, symbol="MESZ5") for row in futures_rows(1)],
             provenance=LIVE, variants_tried=12),
        CMEFuturesCost(), lambda trade: dict(NEEDS))
    assert big["gross_bps"][0] == pytest.approx(small["gross_bps"][0])
    assert big["gross_bps"][0] == pytest.approx(5.0 / 5312.25 * 10_000)
    # and the cost does NOT cancel: a Micro pays a tenth of the tick for a
    # tenth of the gross, but the same commission.
    assert small["net_bps"][0] < big["net_bps"][0]


# --- the commission out of the file --------------------------------------


def with_commission(amount=4.18, **extras):
    """The same ES round trip, with the broker's own charge supplied."""
    return RoundTrip(
        symbol="ESZ5",
        entry=Leg(5312.25, 1, BUY, WHEN),
        exit=Leg(5317.25, 1, SELL, LATER),
        extras=dict({"spread_ticks": ONE_TICK, "commission_total": amount}, **extras),
    )


def test_the_brokers_own_figure_is_used_whole_and_not_per_side():
    """It is what was charged for the round trip, so it is not doubled."""
    cost = CMEFuturesCost().round_trip(with_commission(4.18))
    assert cost.parts["commission"] == pytest.approx(4.18)


def test_with_the_figure_in_the_file_no_rate_has_to_be_supplied():
    """The MissingInput that otherwise fires: the file answered the question."""
    cost = CMEFuturesCost().round_trip(with_commission())
    assert cost.total > 0


def test_a_caller_supplied_rate_is_ignored_when_the_file_carried_the_charge():
    """The broker's own number beats a rate we were told about."""
    cost = CMEFuturesCost().round_trip(with_commission(4.18, commission=99.0))
    assert cost.parts["commission"] == pytest.approx(4.18)


def test_the_exchange_fee_is_still_charged_on_top_of_the_brokers_figure():
    """No file says whether a platform's commission column already includes the
    exchange fee, so it is added. If it was included it is counted twice, which
    overstates the cost and never understates it -- and C1 says so."""
    cost = CMEFuturesCost().round_trip(with_commission(4.18))
    _, _, exchange = CONTRACTS["ES"]
    assert cost.parts["exchange"] == pytest.approx(2 * exchange)
    assert cost.total == pytest.approx(12.50 + 2 * exchange + 2 * NFA_PER_SIDE + 4.18)


def test_a_negative_commission_reaching_the_model_is_refused():
    with pytest.raises(ValueError, match="not a commission"):
        CMEFuturesCost().round_trip(with_commission(-4.18))


def test_a_record_whose_file_carried_the_commission_says_so_on_the_sheet():
    rows = [dict(row, commission=4.18) for row in futures_rows()]
    record = read(rows, provenance=LIVE, variants_tried=12)
    assert record.commissions == FROM_FILE
    frame = to_frame(record, CMEFuturesCost(), lambda trade: {"spread_ticks": ONE_TICK})
    assert frame["priced"].all()
    assert frame["commission_in_file"].all()
    found = c1_costs(frame, CMEFuturesCost())
    assert found.outcome == PASS
    assert "your broker's own figure" in found.says
    assert "counted twice" in found.says
    assert found.measured["commission_from_file"] == 1.0


def test_without_the_column_the_model_still_refuses_to_pick_a_commission():
    record = read(futures_rows(), provenance=LIVE, variants_tried=12)
    frame = to_frame(record, CMEFuturesCost(), lambda trade: {"spread_ticks": ONE_TICK})
    assert not any(frame["priced"])
    assert c1_costs(frame, CMEFuturesCost()).outcome == NOT_RUN


# --- the assumption on the sheet, and what happens if it is wrong --------
#
# 78% of an ES round trip is the spread, and no statement shows it. The sheet
# does not get to present an assumed number and a measured one as the same kind
# of thing. These tests are the line that cannot be removed.


def full_extras(trade):
    return {"spread_ticks": ONE_TICK, "commission": 0.35}


def a_record(count=24):
    rows = []
    for i in range(count):
        rows.append({
            "symbol": "ESZ5",
            "entry_at": "2025-06-{:02d} 09:35".format(2 + (i % 20)),
            "exit_at": "2025-06-{:02d} 11:05".format(2 + (i % 20)),
            "direction": "long" if i % 3 else "short",
            "entry_price": 5312.25,
            "exit_price": 5312.25 + (6.0 if i % 3 else -5.0) + (i % 5) * 0.25,
            "size": 1,
            "stop_price": 5307.25,
        })
    return read(rows, provenance=LIVE, variants_tried=12)


def test_the_sheet_says_the_spread_was_assumed_and_how_big_the_assumption_is():
    found = c1_costs(to_frame(a_record(), CMEFuturesCost(), full_extras), CMEFuturesCost())
    assert "IT WAS NOT MEASURED" in found.says
    assert "three quarters of the whole cost" in found.says
    assert found.measured["assumptions"] >= 1


def test_the_line_is_there_for_every_futures_record_and_cannot_be_dropped():
    """Pinned, like the paragraph at the bottom of the sheet. A model that
    stopped declaring its assumption would fail here."""
    for ticks in (ONE_TICK, 2.0, 4.0):
        frame = to_frame(a_record(6), CMEFuturesCost(),
                         lambda trade: {"spread_ticks": ticks, "commission": 0.35})
        assert "not measured" in c1_costs(frame, CMEFuturesCost()).says.lower()


def test_a_locked_book_and_a_resting_order_each_say_what_was_assumed():
    locked = to_frame(a_record(6), CMEFuturesCost(),
                      lambda t: {"spread_ticks": 0.0, "commission": 0.35})
    assert "taken as locked" in c1_costs(locked, CMEFuturesCost()).says
    resting = to_frame(a_record(6), CMEFuturesCost(),
                       lambda t: {"spread_ticks": ONE_TICK, "commission": 0.35,
                                  "style": PASSIVE})
    said = c1_costs(resting, CMEFuturesCost()).says
    assert "taken as resting" in said
    assert "makes a record look best" in said


def test_the_sensitivity_reading_is_the_same_record_at_twice_the_spread():
    record = a_record()
    first, other = inspected_two_ways(
        record, CMEFuturesCost(), full_extras,
        doubled_spread(full_extras), "spread")
    moved = how_far_it_moved(first, other)
    assert moved["share_of_bar"] is not None
    assert moved["share_of_bar_otherwise"] is not None
    # Twice the spread is a larger cost, so the net result can only be worse.
    assert moved["share_of_bar_otherwise"] < moved["share_of_bar"]


def test_a_record_whose_verdict_turns_on_the_spread_is_not_gradeable():
    """The point of measuring the sensitivity rather than mentioning it: if one
    tick passes and two ticks fails, the verdict belongs to our assumption."""
    record = a_record()
    first, other = inspected_two_ways(
        record, CMEFuturesCost(), full_extras,
        doubled_spread(full_extras), "spread")
    if first.verdict != other.verdict:
        assert "spread" in first.sensitive
        assert not first.gradeable
    else:
        assert first.sensitive == ()


def test_doubling_the_spread_leaves_a_record_with_no_spread_alone():
    """A locked book has nothing to double, and the reading must not invent one."""
    extras = lambda trade: {"spread_ticks": 0.0, "commission": 0.35}
    assert doubled_spread(extras)(None)["spread_ticks"] == 0.0
