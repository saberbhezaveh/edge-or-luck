"""What a round trip costs, and the four ways the old flat rate got it wrong.

The old model charged 1 basis point on both legs plus half a cent a share of
commission. It was wrong about who charges what (nobody charges the
commission), about which leg pays (fees are on the sale, which for a short is
the entry), about the shape (a spread is cents, not a fraction of price) and
about symmetry (a resting limit order does not cross the spread a market order
crosses). Each of those is a test here.
"""
import pytest

import pandas as pd

from analysis.costs import (AGGRESSIVE, BUY, PASSIVE, REST, SELL, COSTS, REGULATORY,
                            UnknownSpread, bps, half_spread, impact_fraction,
                            entry_style_for, implausible, in_r, leg_cost, measured_spread,
                            measured_table,
                            opening_bucket, regulatory_fees, round_trip, sell_leg,
                            side_of, tick_floor)

PRICE = 209.0                       # the mean price in the swept universe
STOP_DISTANCE = 0.62                # its median stop, in dollars
PENNY = 0.01
# Either side of the tick change -- which is NOT where this file used to put it.
# AFTER was 2026-06-01, on the assumption that the half-penny arrived in November
# 2025 as adopted; the SEC then exempted the market until the first business day
# of November 2026, so 2026-06-01 is a PENNY date and this file was asserting the
# half-penny was in force five months before it is.
BEFORE, AFTER = "2025-06-02", "2026-11-03"      # either side of the tick change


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

def test_the_tick_floor_halves_in_november_2026_not_2025():
    """CHECKED on the SEC's own pages, 2026-10-08. The half-penny was adopted to
    start on the first business day of November 2025 and then exempted until the
    first business day of November 2026, so a date in mid-2026 is a PENNY date.
    This project had the adopted date and not the one in force."""
    from core.config import CONFIG
    assert CONFIG["backtest"]["costs"]["tick"]["half_penny_from"] == "2026-11-02"
    assert tick_floor(PRICE, BEFORE) == pytest.approx(PENNY)
    assert tick_floor(PRICE, "2026-06-01") == pytest.approx(PENNY)
    assert tick_floor(PRICE, AFTER) == pytest.approx(PENNY / 2)


def test_a_date_we_do_not_have_gets_the_STRICTER_floor():
    """And the comment above this used to claim the opposite. `implausible`
    flags a spread BELOW the floor, so the penny -- the LARGER increment -- is
    the strict answer, not the lenient one. Left strict on purpose, because no
    caller relies on it: whoever has a date passes it."""
    assert tick_floor(PRICE, None) == pytest.approx(PENNY)
    assert tick_floor(PRICE, None) > tick_floor(PRICE, AFTER)
    assert implausible(PENNY / 2, PRICE, None)              # strict, as documented
    assert implausible(PENNY / 2, PRICE, AFTER) is None      # lenient when dated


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


# ---------------------------------------------------------------- the measured table

TABLE = {                                   # a stand-in, shaped like the real one
    "by_symbol": {"WIDE": {"bps": 6.0, "n": 40}, "TIGHT": {"bps": 0.22, "n": 60}},
    "opening": {"first": {"multiple": 2.787}, "early": {"multiple": 1.776},
                REST: {"multiple": 1.0}},
    "pooled_bps": 1.78,
}


def at(clock, day="2026-06-01"):
    return pd.Timestamp(f"{day} {clock}", tz="America/New_York")


def test_the_session_has_three_parts_and_the_open_is_its_own():
    assert opening_bucket(at("09:30")) == "first"
    assert opening_bucket(at("09:45")) == "early"
    assert opening_bucket(at("10:00")) == REST          # already back to 0.81 measured
    assert opening_bucket(at("15:55")) == REST          # no closing effect to match


def test_a_bar_is_placed_by_the_exchange_clock_whatever_clock_it_arrives_on():
    assert opening_bucket(pd.Timestamp("2026-06-01 13:30", tz="UTC")) == "first"
    assert opening_bucket(pd.Timestamp("2026-06-01 13:30")) == "first"    # naive means UTC
    assert opening_bucket(None) == REST


def test_the_open_costs_more_to_trade_in():
    tight = measured_spread("TIGHT", 500.0, at("15:00"), table=TABLE)
    open_ = measured_spread("TIGHT", 500.0, at("09:30"), table=TABLE)
    assert open_ == pytest.approx(tight * TABLE["opening"]["first"]["multiple"])


def test_the_tick_is_a_floor_under_the_rate():
    # 0.22 bps of a $20 share is a twentieth of a cent, which is not a price
    # anyone may quote.
    assert measured_spread("TIGHT", 20.0, at("15:00"), table=TABLE) == tick_floor(20.0, at("15:00"))


def test_the_rate_wins_wherever_it_is_above_the_tick():
    assert measured_spread("WIDE", 450.0, at("15:00"), table=TABLE) == pytest.approx(0.27)


def test_a_symbol_that_was_never_measured_is_refused_not_borrowed_from():
    # The measured spreads run from 0.22 bps to 6.35. A neighbour is worth
    # nothing, so a universe that has outgrown the measurement is measured
    # again rather than guessed at.
    with pytest.raises(UnknownSpread):
        measured_spread("NEVERSEEN", 100.0, at("15:00"), table=TABLE)


def test_the_committed_table_is_per_symbol_and_not_one_number_in_disguise():
    table = measured_table()
    rates = {symbol: what["bps"] for symbol, what in table["by_symbol"].items()}
    assert len(rates) > 40
    assert max(rates.values()) / min(rates.values()) > 10      # SPY 0.22 against LIN 6.35
    assert all(what["n"] > 0 for what in table["by_symbol"].values())
    assert table["measured"]["quotes"] > 1_000


# ---------------------------------------------------------------- how the entry order asked

def test_a_buy_above_the_market_has_to_cross_to_get_there():
    # Whatever the order type is called, a buy above the market waits for price
    # to rise to it and then takes the ask.
    assert entry_style_for(101.0, 100.0, "LONG") == AGGRESSIVE
    assert entry_style_for(100.0, 100.0, "LONG") == AGGRESSIVE      # at the market, marketable


def test_a_buy_below_the_market_rests_and_is_taken():
    assert entry_style_for(99.0, 100.0, "LONG") == PASSIVE


def test_a_sell_is_the_mirror_of_a_buy():
    assert entry_style_for(99.0, 100.0, "SHORT") == AGGRESSIVE      # has to fall to it
    assert entry_style_for(101.0, 100.0, "SHORT") == PASSIVE        # rests above as an offer


def test_without_a_market_price_it_says_it_does_not_know():
    # So the caller falls back to config rather than being handed a guess.
    assert entry_style_for(100.0, None, "LONG") is None
    assert entry_style_for(None, 100.0, "LONG") is None


def test_the_style_of_the_entry_is_derived_in_preference_to_the_setting():
    # The setting is wrong for about two trades in five whichever way it is set:
    # measured over all 30,893 filled swept trades, 60.7% of entries cross and
    # 39.3% rest. So where the market was beats what config says.
    resting = round_trip(99.0, 101.0, "LONG", "TARGET_2", entry_spread=PENNY,
                         on=AFTER, market=100.0)
    crossing = round_trip(101.0, 103.0, "LONG", "TARGET_2", entry_spread=PENNY,
                          on=AFTER, market=100.0)
    assert resting["styles"]["entry"] == PASSIVE
    assert crossing["styles"]["entry"] == AGGRESSIVE
    assert resting["entry"]["spread"] == 0 < crossing["entry"]["spread"]


def test_an_explicit_style_still_wins_over_the_data():
    # Needed to price the same trades both ways and report the band.
    both = round_trip(99.0, 101.0, "LONG", "TARGET_2", entry_spread=PENNY, on=AFTER,
                      market=100.0, entry_style=AGGRESSIVE)
    assert both["styles"]["entry"] == AGGRESSIVE
