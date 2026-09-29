"""What a round trip costs, and the four ways the old flat rate got it wrong.

The old model charged 1 basis point on both legs plus half a cent a share of
commission. It was wrong about who charges what (nobody charges the
commission), about which leg pays (fees are on the sale, which for a short is
the entry), about the shape (a spread is cents, not a fraction of price) and
about symmetry (a resting limit order does not cross the spread a market order
crosses). Each of those is a test here.
"""
import pytest

from analysis.costs import (AGGRESSIVE, BUY, PASSIVE, SELL, COSTS, REGULATORY,
                            UnknownSpread, bps, half_spread, impact_fraction,
                            implausible, in_r, leg_cost, regulatory_fees,
                            round_trip, sell_leg, side_of, tick_floor)

PRICE = 209.0                       # the mean price in the swept universe
STOP_DISTANCE = 0.62                # its median stop, in dollars
PENNY = 0.01
BEFORE, AFTER = "2025-06-02", "2026-06-01"      # either side of the tick change


# ---------------------------------------------------------------- the commission that was not charged

def test_no_commission_is_charged_because_none_is():
    # Alpaca is commission-free for US listed equities through the API on a
    # self-directed account. The 0.005 this replaces was an IBKR-style rate.
    assert COSTS["commission_per_share"] == 0


# ---------------------------------------------------------------- which leg pays

def test_a_long_pays_its_fees_on_the_way_out():
    assert sell_leg("LONG") == "exit"
    assert side_of("entry", "LONG") == BUY and side_of("exit", "LONG") == SELL


def test_a_short_pays_its_fees_on_the_way_IN():
    # A short sells first. Charging the sale against the exit prices it at the
    # wrong price, which for any trade that moved is a different number.
    assert sell_leg("SHORT") == "entry"
    assert side_of("entry", "SHORT") == SELL and side_of("exit", "SHORT") == BUY


def test_the_fees_are_charged_at_the_price_of_the_leg_that_sold():
    # Section 31 is a share of notional, so the two legs are not interchangeable.
    high = round_trip(PRICE, PRICE * 2, "LONG", "TARGET_2", entry_spread=PENNY, on=AFTER)
    low = round_trip(PRICE * 2, PRICE, "SHORT", "TARGET_2", entry_spread=PENNY, on=AFTER)
    assert high["exit"]["fee_detail"]["sec"] > high["entry"]["fee_detail"]["sec"]
    assert low["entry"]["fee_detail"]["sec"] > low["exit"]["fee_detail"]["sec"]


# ---------------------------------------------------------------- the published rates

def test_a_purchase_pays_only_the_audit_trail_fee():
    fees = regulatory_fees(PRICE, 500, BUY)
    assert fees["sec"] == 0 and fees["taf"] == 0
    assert fees["cat"] == pytest.approx(REGULATORY["cat_per_share"] * 500)


def test_a_sale_pays_all_three():
    fees = regulatory_fees(PRICE, 500, SELL)
    assert fees["sec"] == pytest.approx(REGULATORY["sec_rate"] * PRICE * 500)
    assert fees["taf"] == pytest.approx(REGULATORY["taf_per_share"] * 500)
    assert fees["total"] == pytest.approx(fees["sec"] + fees["taf"] + fees["cat"])


def test_the_activity_fee_cap_is_per_trade_and_never_binds_at_our_size():
    where = REGULATORY["taf_max_per_trade"] / REGULATORY["taf_per_share"]
    assert regulatory_fees(PRICE, int(where) + 1, SELL)["taf"] == REGULATORY["taf_max_per_trade"]
    assert where > 50_000                                   # 50,205 shares
    assert regulatory_fees(PRICE, 5_000, SELL)["taf"] < REGULATORY["taf_max_per_trade"]


def test_a_side_that_is_neither_is_refused_rather_than_guessed():
    with pytest.raises(ValueError):
        regulatory_fees(PRICE, 1, "long")


def test_the_published_fees_are_not_the_story():
    # Under a cent a share on a round trip. Whatever the cost of trading is, it
    # is the spread; this pins that so nobody spends time on the fees.
    trip = round_trip(PRICE, PRICE, "LONG", "TARGET_2", entry_spread=PENNY, on=AFTER)
    fees = trip["entry"]["fees"] + trip["exit"]["fees"]
    assert fees < PENNY


# ---------------------------------------------------------------- the spread, and how the order asks

def test_a_resting_order_does_not_cross_the_spread():
    leg = leg_cost(PRICE, 500, BUY, PASSIVE, spread=PENNY, on=AFTER)
    assert leg["spread"] == 0


def test_a_market_order_crosses_half_of_it():
    leg = leg_cost(PRICE, 500, BUY, AGGRESSIVE, spread=PENNY, on=AFTER)
    assert leg["spread"] == pytest.approx(half_spread(PENNY) * 500)


def test_a_target_costs_less_to_leave_by_than_a_stop():
    # The asymmetry the flat rate could not see: a target is taken where it
    # rests, a stop goes to the market.
    target = round_trip(PRICE, PRICE + 1, "LONG", "TARGET_2", entry_spread=PENNY, on=AFTER)
    stop = round_trip(PRICE, PRICE - 1, "LONG", "STOP", entry_spread=PENNY, on=AFTER)
    assert target["exit"]["spread"] == 0 < stop["exit"]["spread"]
    assert target["styles"]["exit"] == PASSIVE and stop["styles"]["exit"] == AGGRESSIVE


def test_an_aggressive_leg_with_no_spread_refuses_to_answer():
    # The whole point of the module: it will not hand back a plausible number.
    with pytest.raises(UnknownSpread):
        leg_cost(PRICE, 500, BUY, AGGRESSIVE, spread=None, on=AFTER)


def test_a_resting_leg_needs_no_spread_at_all():
    # Not knowing it is not a gap in the answer, because it is not crossed.
    assert leg_cost(PRICE, 500, BUY, PASSIVE, spread=None)["total"] > 0


def test_an_outcome_with_no_known_exit_style_is_refused():
    with pytest.raises(ValueError):
        round_trip(PRICE, PRICE, "LONG", "NO_FILL", entry_spread=PENNY)


# ---------------------------------------------------------------- the shape the flat rate got wrong

def test_the_same_spread_is_a_bigger_cost_on_a_cheaper_share():
    # A spread is a number of ticks, roughly constant in cents. As a fraction
    # of price it therefore FALLS as price rises -- the opposite of what a flat
    # basis-point rate assumes, which is that it is constant.
    cheap, dear = bps(half_spread(PENNY), 30.0), bps(half_spread(PENNY), PRICE)
    assert cheap > dear
    assert dear < 1.0 < cheap           # the old flat rate sat between the two


# ---------------------------------------------------------------- the tick, which moved

def test_the_tick_floor_halved_in_november_2025():
    assert tick_floor(PRICE, BEFORE) == pytest.approx(PENNY)
    assert tick_floor(PRICE, AFTER) == pytest.approx(PENNY / 2)


def test_a_date_we_do_not_have_gets_the_looser_floor():
    # An unknown date must not be able to make a real spread look impossible.
    assert tick_floor(PRICE, None) == pytest.approx(PENNY)


def test_a_sub_dollar_share_has_its_own_floor():
    assert tick_floor(0.5, AFTER) < tick_floor(1.0, AFTER)


def test_a_spread_tighter_than_the_tick_in_force_is_called_a_data_error():
    assert implausible(PENNY / 2, PRICE, BEFORE)            # half-pennies did not exist yet
    assert implausible(PENNY / 2, PRICE, AFTER) is None     # by then they did
    assert implausible(0.0, PRICE, AFTER) and implausible(None, PRICE, AFTER)


def test_a_penny_is_not_tighter_than_a_penny():
    # 164.31 - 164.30 is 0.009999999999990905 in binary floating point. The
    # first version compared that with 0.01 and called every penny-wide quote
    # impossible, which threw away 488 of 2,000 measured quotes -- all of them
    # the tight ones, so the sample that survived was the wide ones.
    assert implausible(164.31 - 164.30, PRICE, BEFORE) is None
    assert implausible(0.505 - 0.5, PRICE, AFTER) is None      # and at the half-penny floor


def test_a_locked_market_is_named_not_called_nonsense():
    # Bid equal to ask is rare and real, and has no spread to cross.
    assert "locked" in implausible(0.0, PRICE, AFTER)


def test_a_crossed_quote_is_still_refused():
    assert "crossed" in implausible(-0.01, PRICE, AFTER)


def test_a_wide_spread_is_never_called_impossible():
    # The floor bounds one side only. A name can be as thin as it likes.
    assert implausible(1.0, PRICE, AFTER) is None


# ---------------------------------------------------------------- our own size

def test_an_order_that_fits_inside_the_quote_moves_nothing():
    # The square-root law describes a metaorder worked over hours, not one
    # order that trades against size already resting at the touch.
    assert impact_fraction(100, 50e6, 0.02, displayed_size=200) == 0


def test_a_larger_order_moves_more_but_not_proportionally():
    small = impact_fraction(1_000, 50e6, 0.02)
    large = impact_fraction(4_000, 50e6, 0.02)
    assert large == pytest.approx(2 * small)                # four times the size, twice the impact


def test_the_unguarded_law_is_NOT_small_at_our_size_which_is_why_it_is_guarded():
    # This test was written expecting the opposite, and was wrong. At 1,000
    # shares of a name trading 50M a day the square-root law returns about 0.9
    # basis points -- nearly four times the round-trip fees, and more than the
    # half-spread it is added to. That is not a measurement of us; it is the
    # law being read at a participation rate of 0.002%, three orders of
    # magnitude below the 0.1%-10% range it is fitted on, where it is known to
    # overstate. So the number stands here as an UPPER BOUND, and the guarded
    # form below is the one the cost model uses.
    loose = impact_fraction(1_000, 50e6, 0.02) * PRICE
    assert loose > regulatory_fees(PRICE, 1, SELL)["total"]
    assert loose > half_spread(PENNY)
    assert bps(loose, PRICE) == pytest.approx(0.9, abs=0.1)


def test_the_guarded_law_charges_nothing_for_an_order_the_book_already_holds():
    assert impact_fraction(1_000, 50e6, 0.02, displayed_size=1_000) == 0


def test_nothing_is_charged_for_size_we_cannot_measure():
    assert impact_fraction(1_000, None, 0.02) == 0
    assert impact_fraction(1_000, 50e6, None) == 0


# ---------------------------------------------------------------- the unit everything is reported in

def test_the_same_cents_cost_more_behind_a_narrower_stop():
    # Why a per-share cost cannot be netted off an R figure as a constant.
    assert in_r(0.01, 0.62) > in_r(0.01, 2.0)
    assert in_r(0.01, 0.62) == pytest.approx(0.01 / 0.62)


def test_a_stop_at_the_entry_leaves_the_cost_in_r_undefined_rather_than_infinite():
    assert in_r(0.01, 0.0) is None


def test_a_short_stop_is_measured_by_its_width_not_its_sign():
    assert in_r(0.01, -STOP_DISTANCE) == in_r(0.01, STOP_DISTANCE)
