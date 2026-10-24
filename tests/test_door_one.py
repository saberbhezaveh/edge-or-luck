"""Door one: six questions, an answer, and no file.

What is pinned is the shape of the answers rather than their exact prose: that
a losing average is told it is a losing average and not given a trade count,
that numbers with the costs still in them buy nothing, that trying more
versions raises the bar, and that the number is offered as a floor rather than
an estimate. The last one matters most -- a floor quoted as an estimate is the
same mistake this project exists to catch, made by us.
"""
import math

import pytest

from analysis.robustness import sidak_threshold
from engine.door_one import how_long


def test_a_losing_average_is_not_a_sample_size_problem():
    """More trades make a losing average clearer, not better. A1 says this on
    a real record; door one says it before there is one."""
    answer = how_long(True, 200, 40, 1.0, 1.0, 1)
    assert not answer.settles
    assert answer.trades_needed is None
    assert "loses" in answer.says and "settles that" in answer.says


def test_numbers_with_the_costs_still_in_them_buy_nothing():
    answer = how_long(False, 200, 55, 2.0, 1.0, 1)
    assert not answer.settles
    assert "costs" in answer.says
    assert "spread" in answer.says, "and it says why costs are not a detail"


def test_a_book_that_never_loses_is_not_a_book():
    answer = how_long(True, 200, 100, 1.0, 1.0, 1)
    assert not answer.settles
    assert answer.spread_per_trade == 0


def test_trying_more_versions_raises_the_bar_and_the_count():
    once = how_long(True, 200, 55, 2.0, 1.0, 1)
    fifty = how_long(True, 200, 55, 2.0, 1.0, 50)
    assert fifty.bar > once.bar
    assert fifty.trades_needed > once.trades_needed
    assert "versions" in fifty.says and "versions" not in once.says


def test_the_bar_is_the_research_s_own_and_not_a_number_written_here():
    for variants in (1, 3, 17, 353):
        assert how_long(True, 200, 55, 2.0, 1.0, variants).bar == sidak_threshold(variants)


def test_the_count_is_the_one_a1_would_derive_from_the_same_numbers():
    """n >= (bar * spread / mean) ** 2 -- the same step a1_sample takes from a
    real record's standard error, reached from a description instead."""
    answer = how_long(True, 200, 55, 2.0, 1.0, 1)
    wanted = math.ceil((answer.bar * answer.spread_per_trade
                        / answer.mean_per_trade) ** 2)
    assert answer.trades_needed == wanted


def test_the_answer_says_it_is_a_floor_and_says_why():
    """It assumes independent trades. They are not, which is the whole reason
    this project clusters its errors."""
    says = how_long(True, 1000, 52, 1.0, 1.0, 1).says
    assert "floor" in says
    assert "independent" in says
    assert "same name" in says and "same day" in says


def test_a_wait_longer_than_a_life_says_so_without_calling_the_idea_dead():
    """p5d: this used to end "which is a way of saying never". The number is
    the same; what changed is that it is now a statement about how long the
    wait is, not a verdict on somebody's idea. The positioning of this whole
    door is "find out before you spend three years", and a door that answers
    "never" is the thing it exists not to be."""
    answer = how_long(True, 2, 51, 1.0, 1.0, 1)
    assert answer.settles, "it is still a number, not a refusal"
    assert "longer than anybody trades" in answer.says
    assert "trading it is not the way to find out" in answer.says
    assert "never" not in answer.says


@pytest.mark.parametrize("bad", [
    dict(win_rate=101), dict(win_rate=-1), dict(win=-1.0), dict(loss=-1.0),
    dict(trades_a_year=0),
])
def test_an_impossible_description_is_refused_rather_than_answered(bad):
    how = dict(after_costs=True, trades_a_year=200, win_rate=55, win=2.0,
               loss=1.0, variants_tried=1)
    how.update(bad)
    with pytest.raises(ValueError):
        how_long(**how)
