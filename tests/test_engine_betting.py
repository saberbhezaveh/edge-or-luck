"""Sports betting: the market where the cost is exact, and the mapping that
lets one bet be read by machinery built for round trips.

The arithmetic to be sure of is small and checkable by hand: at -110 against
-110 the sportsbook's cut is 4.55% of the stake, and that is the number the
whole industry calls the vig. If this file agrees with that, the model agrees
with reality; if it drifts, every betting sheet is wrong by the same amount.
"""
import datetime as dt

import pytest

from engine.table import missing
from engine.checks import a1_sample, c1_costs, c3_beats_doing_nothing, inspect, to_frame
from engine.cost_contract import CostModelContract
from engine.costs import BUY, SELL, Leg, MissingInput, OutOfRange, RoundTrip
from engine.markets.betting import (ADDITIVE, BET_EXTRAS, COVERS_FROM, METHODS,
                                    PROPORTIONAL, BettingCost, decimal_of,
                                    fair_probability, implied, other_method, trade_row)
from engine.record import ABSENT, LIVE, read
from engine.sheet import FAIL, NOT_RUN, PASS

PLACED = dt.datetime(2025, 9, 14, 13, 0)
SETTLED = dt.datetime(2025, 9, 14, 16, 20)


def a_bet(stake=100.0, odds=-110, other=-110, won=True, **extras):
    """One $100 bet at the standard price, won."""
    return RoundTrip(
        symbol="NFL/BUF-NYJ/spread",
        entry=Leg(1.0, stake, BUY, PLACED),
        exit=Leg(decimal_of(odds) if won else 0.0, stake, SELL, SETTLED),
        extras=dict({"odds": odds, "other_side": other}, **extras),
    )


class TestBettingContract(CostModelContract):
    def model(self):
        return BettingCost()

    def trip(self, **overrides):
        return a_bet(**overrides)


# --- the prices ----------------------------------------------------------


@pytest.mark.parametrize("american,decimal", [
    (-110, 1.9090909), (+100, 2.0), (-100, 2.0), (+150, 2.5), (+250, 3.5),
    (-200, 1.5), (-1000, 1.1), (+1000, 11.0),
])
def test_what_a_dollar_returns_at_each_price(american, decimal):
    assert decimal_of(american) == pytest.approx(decimal)


def test_a_price_that_cannot_exist_is_refused():
    """American odds are never between -100 and +100. A 50 in that column is a
    data error, and reading it as a price would quietly halve a payout."""
    for impossible in (0, 50, -50, 99, -99):
        with pytest.raises(ValueError, match="not American odds"):
            decimal_of(impossible)


def test_the_implied_probability_of_the_standard_price():
    assert implied(-110) == pytest.approx(0.5238095, rel=1e-6)
    assert implied(+100) == pytest.approx(0.5)


# --- the cut, by hand ----------------------------------------------------


def test_the_standard_market_costs_four_and_a_half_percent_of_the_stake():
    """-110 against -110 is a 4.55% cut. This is the number the industry quotes
    and the one figure in this file worth checking against the outside world."""
    cost = BettingCost().round_trip(a_bet(stake=100.0))
    assert cost.total == pytest.approx(4.545, abs=0.001)
    assert cost.parts["vig"] == pytest.approx(cost.total)


def test_a_fair_two_way_market_costs_nothing():
    cost = BettingCost().round_trip(a_bet(odds=+100, other=+100))
    assert cost.total == pytest.approx(0.0, abs=1e-12)


def test_a_wider_market_costs_more():
    tight = BettingCost().round_trip(a_bet(odds=-105, other=-105)).total
    wide = BettingCost().round_trip(a_bet(odds=-120, other=-120)).total
    assert wide > tight


def test_the_cut_is_charged_on_the_stake_whether_the_bet_won_or_lost():
    """It was paid when the price was taken, not when the game ended."""
    won = BettingCost().round_trip(a_bet(won=True)).total
    lost = BettingCost().round_trip(a_bet(won=False)).total
    assert won == pytest.approx(lost)


def test_the_cut_scales_with_the_stake():
    small = BettingCost().round_trip(a_bet(stake=50.0)).total
    large = BettingCost().round_trip(a_bet(stake=500.0)).total
    assert large == pytest.approx(10 * small)


def test_two_prices_from_two_books_with_no_margin_are_not_charged_one():
    """Across two sportsbooks the two sides can sum to less than one. Inventing
    a cut there would charge money nobody took."""
    cost = BettingCost().round_trip(a_bet(odds=+120, other=-105))
    assert cost.total == pytest.approx(0.0, abs=1e-12)
    said = BettingCost().assumptions(a_bet(odds=+120, other=-105))
    assert "carried no margin" in said[0]


# --- what it will not invent --------------------------------------------


def test_one_side_of_a_market_is_not_enough_and_the_message_says_why():
    bare = RoundTrip("NFL", a_bet().entry, a_bet().exit, extras={"odds": -110})
    with pytest.raises(MissingInput, match="other side"):
        BettingCost().round_trip(bare)
    with pytest.raises(MissingInput, match="odds"):
        BettingCost().round_trip(RoundTrip("NFL", a_bet().entry, a_bet().exit,
                                           extras={"other_side": -110}))


def test_a_file_that_disagrees_with_itself_is_refused():
    """A winning bet that paid 2.5x the stake at odds of -110 is a contradiction
    in the submitter's own file. Guessing which half is right is not ours."""
    wrong = RoundTrip("NFL", Leg(1.0, 100, BUY, PLACED), Leg(2.5, 100, SELL, SETTLED),
                      extras={"odds": -110, "other_side": -110})
    with pytest.raises(ValueError, match="disagrees with itself"):
        BettingCost().round_trip(wrong)


def test_a_bet_before_a_legal_us_sportsbook_existed_is_refused():
    old = dt.datetime(2017, 9, 14, 13, 0)
    trip = RoundTrip("NFL", Leg(1.0, 100, BUY, old), Leg(1.9090909, 100, SELL, old),
                     extras={"odds": -110, "other_side": -110})
    with pytest.raises(OutOfRange, match=str(COVERS_FROM)):
        BettingCost().round_trip(trip)


# --- the choice in the middle of it -------------------------------------


def test_the_two_methods_agree_on_a_symmetric_market():
    """Where both sides are the same price there is nothing to argue about."""
    for method in METHODS:
        assert fair_probability(-110, -110, method) == pytest.approx(0.5)


def test_the_two_methods_disagree_on_a_long_price_and_that_is_the_point():
    """A record built on underdogs is scored differently by each method, which
    is why the choice is pre-registered and the other one is run beside it."""
    proportional = fair_probability(+450, -600, PROPORTIONAL)
    additive = fair_probability(+450, -600, ADDITIVE)
    assert proportional != pytest.approx(additive)
    assert additive < proportional, "additive moves more of the cut onto the longshot"


@pytest.mark.parametrize("long_price,short_price", [
    (+5000, -120), (+2000, -5000), (+900, -2000), (+150, -170), (+10000, -10000),
])
def test_the_additive_method_cannot_go_negative_on_a_two_way_market(long_price,
                                                                    short_price):
    """I wrote that it could, and the algebra says otherwise.

    Going negative needs q_long < (q_long + q_short - 1) / 2, which rearranges
    to q_long < q_short - 1, and q_short is at most 1. So on a market with two
    sides it cannot happen. The guard in the model stays, for the day a
    three-way market arrives -- a soccer draw -- where it can.
    """
    assert fair_probability(long_price, short_price, ADDITIVE) > 0


def test_an_unknown_method_is_refused_rather_than_defaulted():
    with pytest.raises(ValueError, match="de-vig method"):
        fair_probability(-110, -110, "whatever looks best")
    with pytest.raises(ValueError, match="de-vig method"):
        BettingCost("whatever looks best")


def test_the_sheet_says_which_method_was_used_and_that_it_is_a_choice():
    said = BettingCost(PROPORTIONAL).assumptions(a_bet())
    assert "proportional method" in said[0]
    assert "choice of ours" in said[0]
    assert "exact" in said[0], "the cut itself is not a guess, and that is worth saying"


def test_the_other_method_is_the_one_not_chosen():
    assert other_method(PROPORTIONAL) == ADDITIVE
    assert other_method(ADDITIVE) == PROPORTIONAL


# --- a bet as a trade ---------------------------------------------------


def bets(count=48, per_day=8):
    """A season: several bets a Sunday, mostly favourites, a few dogs.

    Several bets a day on purpose. A record with one bet a day gives the
    two-way standard error nothing to share between its two groupings, and the
    estimate then does not exist -- which the engine says plainly and which is
    tested below, but is not what a real betting record looks like.
    """
    out = []
    for i in range(count):
        day = 7 + (i // per_day)
        odds = -110 if i % 4 else +160
        won = (i % 4 != 0) if i % 3 else (i % 4 == 0)
        out.append(trade_row(
            # Four teams, several bets a Sunday, so a team really does appear
            # more than once on a day. That is what gives the two-way error
            # something to measure.
            symbol="NFL/team-{}".format(i % 4),
            placed_at="2025-09-{:02d} 13:00".format(day),
            settled_at="2025-09-{:02d} 16:20".format(day),
            # The two sides of one real market: +160 is quoted against about
            # -190, not against -110. A pair that sums to less than one is two
            # different books, and then there is no margin to charge.
            stake=100.0, odds=odds, won=won,
            other_side=-190 if odds > 0 else -110))
    return out


def test_a_bet_is_a_position_bought_at_one_that_settles_at_the_odds():
    row = trade_row("NFL", PLACED, SETTLED, 100.0, -110, True, -110)
    assert row["entry_price"] == 1.0
    assert row["exit_price"] == pytest.approx(1.9090909)
    assert row["size"] == 100.0
    assert row["stop_price"] == ""


def test_a_losing_bet_settles_at_nothing_and_the_reader_accepts_that():
    """Zero is a real settlement. The reader refuses a negative price and takes
    a zero, because a losing bet, an expired option and a defaulted bond all
    end at nothing."""
    record = read([trade_row("NFL", PLACED, SETTLED, 100.0, -110, False, -110)],
                  provenance=LIVE, variants_tried=4, extras_columns=BET_EXTRAS)
    assert record.trades[0].exit_price == 0.0


def test_the_odds_reach_the_model_out_of_the_file_and_not_from_us():
    record = read(bets(4), provenance=LIVE, variants_tried=4,
                  extras_columns=BET_EXTRAS)
    assert record.trades[0].extras["odds"] in (-110, 160)
    frame = to_frame(record, BettingCost())
    assert frame["priced"].all(), "nothing had to be supplied by the caller"


def test_a_betting_record_is_measured_on_the_stake_and_never_in_r():
    """A bet has no stop, so R is not defined. The engine falls back on its own
    and A1 says it did -- nothing invents a stop at the stake.

    C3 used to be NOT_RUN here and that was a defect of ours, not a property of
    betting: the economic bar is in basis points of notional, which for a bet is
    its stake. Corrected 1 November 2026; docs/transferability-limit.md carries
    the retraction of the claim that rested on it."""
    record = read(bets(), provenance=LIVE, variants_tried=4,
                  extras_columns=BET_EXTRAS)
    assert record.stops == ABSENT
    frame = to_frame(record, BettingCost())
    assert all(missing(value) for value in frame["net_r"])
    sheet = inspect(record, BettingCost())
    assert "basis points" in sheet.by_code("A1").says
    c3 = sheet.by_code("C3")
    assert c3.outcome in (PASS, FAIL)
    assert "basis points" in c3.says
    assert c3.measured["measured"] == pytest.approx(float(frame["net_bps"].mean()))


def test_a_won_bet_makes_the_money_the_odds_say():
    frame = to_frame(read([trade_row("NFL", PLACED, SETTLED, 100.0, +150, True, -170)],
                          provenance=LIVE, variants_tried=1,
                          extras_columns=BET_EXTRAS),
                     BettingCost())
    assert frame["gross"][0] == pytest.approx(150.0)


def test_a_lost_bet_loses_the_stake_and_no_more():
    frame = to_frame(read([trade_row("NFL", PLACED, SETTLED, 100.0, +150, False, -170)],
                          provenance=LIVE, variants_tried=1,
                          extras_columns=BET_EXTRAS),
                     BettingCost())
    assert frame["gross"][0] == pytest.approx(-100.0)


def test_the_return_is_measured_against_the_stake():
    """10,000 basis points is the whole stake, which is what a bettor means by
    "I made one unit"."""
    frame = to_frame(read([trade_row("NFL", PLACED, SETTLED, 100.0, +100, True, -110)],
                          provenance=LIVE, variants_tried=1,
                          extras_columns=BET_EXTRAS),
                     BettingCost())
    assert frame["gross_bps"][0] == pytest.approx(10_000.0)


def test_the_whole_sheet_comes_out_and_c1_says_the_cost_was_not_estimated():
    record = read(bets(), provenance=LIVE, variants_tried=4,
                  extras_columns=BET_EXTRAS)
    sheet = inspect(record, BettingCost())
    assert [f.code for f in sheet.findings] == [
        "G1", "G2", "G3", "C1", "C2", "C3", "C4", "C5", "A1", "A2"]
    assert "exact" in sheet.by_code("C1").says


def test_a_record_whose_two_way_error_does_not_exist_is_told_the_truth_about_why():
    """The two-way error is the name variance plus the day variance minus their
    intersection, and on a record where each name appears at most once a day
    that subtraction leaves nothing, so the square root does not exist.

    Eight teams over twenty days, one bet each: a shape a real bettor could
    hand us. The sheet says the error is undefined rather than claiming the
    record was too small, and it does NOT quietly fall back on the one-way
    figure -- which is the error that understates, and which manufactured three
    of four findings in the research this engine came from.
    """
    thin = []
    for i in range(24):
        thin.append(trade_row(
            symbol="NFL/game-{}".format(i % 8),
            placed_at="2025-09-{:02d} 13:00".format(7 + (i % 20)),
            settled_at="2025-09-{:02d} 16:20".format(7 + (i % 20)), stake=100.0,
            odds=-110 if i % 4 else +160,
            won=(i % 4 != 0) if i % 3 else (i % 4 == 0),
            other_side=-110 if i % 4 else -190))
    sheet = inspect(read(thin, provenance=LIVE, variants_tried=4,
                         extras_columns=BET_EXTRAS), BettingCost())
    said = sheet.by_code("C4").says
    assert sheet.by_code("C4").outcome == NOT_RUN
    assert "came out undefined" in said
    assert "will not put the single-grouping figure in its place" in said
    assert "too small" not in said and "not enough" not in said
    assert sheet.by_code("C4").measured["trades"] == 24


def test_the_mirror_cannot_be_held_up_on_a_betting_record_and_says_so():
    """A recorded gap, not a bug. Every bet is a side you backed, so there is no
    second half of the book to compare against -- and betting the exact opposite
    of each bet is not an independent test either, because the two sides of a
    price sum to minus the cut by construction.

    docs/betting-arena-survey.md records that G3 has to be re-specified for this
    market as a split that carries information (favourites against underdogs),
    and task pbz holds the redesign. Until then the engine says the
    mirror could not be held up, which is true, rather than passing it.
    """
    sheet = inspect(read(bets(), provenance=LIVE, variants_tried=4,
                         extras_columns=BET_EXTRAS), BettingCost())
    assert sheet.by_code("G3").outcome == NOT_RUN
    assert "could not be held up" in sheet.by_code("G3").says
    assert sheet.verdict == "not_proven", "a gap is never a pass"


def test_the_cut_is_charged_on_a_real_pair_of_prices():
    """+160 against -190 is one market with a 4% margin in it. The sheet should
    charge that, not report the market as margin-free."""
    sheet = inspect(read(bets(), provenance=LIVE, variants_tried=4,
                         extras_columns=BET_EXTRAS), BettingCost())
    said = sheet.by_code("C1").says
    assert "carried no margin" not in said
    assert "proportional method" in said
    assert sheet.by_code("C1").measured["cost_total"] > 0
