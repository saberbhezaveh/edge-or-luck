"""The survivorship bound: the labelling, the difference trick, and the SIGN.

The plan's fix is blocked by the vendor (see docs/survivorship.md), so what
is tested here is the stand-in: the universe's own control, an index product
being free of the bias where a single name is not.

The last group is the one that matters. Twice in this project a correct number
has been reported with the wrong sign attached -- a Monte Carlo sentence that
turned a warning into reassurance, and a stress row whose dollars disagreed with
its R. A bound only means something if "the bias-prone half is higher" comes out
positive, so that is asserted on data built to have exactly that property.
"""
import numpy as np
import pandas as pd
import pytest

from analysis.robustness import sidak_threshold, total_trials
from analysis.survivorship import (FREE_OF_IT, PRONE_TO_IT, bound, difference,
                                   kinds, lines)

PRODUCTS = ["SPY", "QQQ"]
NAMES = ["AAPL", "MSFT"]
SESSIONS = [d.date() for d in pd.bdate_range("2024-01-02", periods=40)]


def trades(by_symbol, direction="LONG"):
    """One row per symbol per session, with the gross R each symbol is given.

    Both clustering dimensions need width: `cluster_test` clusters by symbol and
    by date, and a frame with one of either returns no standard error at all.
    """
    rows = []
    for symbol, values in by_symbol.items():
        for day, value in zip(SESSIONS, values):
            rows.append({"symbol": symbol, "date": day, "gross_r": value,
                         "direction": direction})
    return pd.DataFrame(rows)


def flat(symbol_values):
    """Each symbol's own constant, repeated across every session."""
    return {symbol: [value] * len(SESSIONS) for symbol, value in symbol_values.items()}


def wobbling(symbol_values, swing=0.05):
    """Each symbol's own mean, with alternating noise so the variance is not zero."""
    return {symbol: [value + (swing if i % 2 else -swing) for i in range(len(SESSIONS))]
            for symbol, value in symbol_values.items()}


# ------------------------------------------------------- which half is which

def test_an_index_product_is_labelled_free_of_the_bias_and_a_single_name_prone():
    frame = trades(flat({"SPY": 0.1, "AAPL": 0.1}))
    labelled = kinds(frame, products=PRODUCTS)
    assert set(labelled[frame["symbol"] == "SPY"]) == {FREE_OF_IT}
    assert set(labelled[frame["symbol"] == "AAPL"]) == {PRONE_TO_IT}


def test_the_split_comes_from_the_recorded_list_and_not_from_the_data():
    # The same symbol lands in either half depending only on the list passed in,
    # which is config's [history.universe]. Nothing is inferred from prices.
    frame = trades(flat({"AAPL": 0.1}))
    assert set(kinds(frame, products=["AAPL"])) == {FREE_OF_IT}
    assert set(kinds(frame, products=[])) == {PRONE_TO_IT}


# ------------------------------------------------- the difference-as-a-mean

def test_the_difference_trick_recovers_the_plain_difference_of_the_two_means():
    frame = trades(wobbling({"SPY": 0.00, "QQQ": 0.00, "AAPL": 0.20, "MSFT": 0.20}))
    frame["kind"] = kinds(frame, products=PRODUCTS)
    found = difference(frame, "kind", PRONE_TO_IT, FREE_OF_IT)
    assert found["mean"] == pytest.approx(0.20, abs=1e-9)


def test_the_trick_is_unbiased_when_the_two_halves_are_different_sizes():
    # The weights are 1/p and -1/(1-p) precisely so an uneven split still gives
    # the difference of means rather than something tilted towards the big half.
    uneven = wobbling({"SPY": 0.00, "AAPL": 0.30, "MSFT": 0.30, "AMZN": 0.30})
    frame = trades(uneven)
    frame["kind"] = kinds(frame, products=["SPY"])
    assert (frame["kind"] == PRONE_TO_IT).mean() == pytest.approx(0.75)
    assert difference(frame, "kind", PRONE_TO_IT, FREE_OF_IT)["mean"] == pytest.approx(0.30, abs=1e-9)


def test_there_is_no_difference_to_report_when_one_half_is_missing():
    frame = trades(wobbling({"AAPL": 0.2, "MSFT": 0.2}))
    frame["kind"] = kinds(frame, products=PRODUCTS)
    assert difference(frame, "kind", PRONE_TO_IT, FREE_OF_IT) is None


def test_a_universe_of_one_kind_yields_no_bound_at_all():
    frame = trades(wobbling({"AAPL": 0.2, "MSFT": 0.2}))
    assert bound(frame) is None
    assert "nothing to compare" in " ".join(lines(None))


# --------------------------------------------------------------- the sign

def test_a_higher_bias_prone_half_comes_out_POSITIVE():
    # The whole bound is read through this sign. If the survivable half earns
    # more, the difference must be positive, or the doc's conclusion inverts.
    frame = trades(wobbling({"SPY": 0.00, "QQQ": 0.00, "AAPL": 0.40, "MSFT": 0.40}))
    frame["kind"] = kinds(frame, products=PRODUCTS)
    assert difference(frame, "kind", PRONE_TO_IT, FREE_OF_IT)["mean"] > 0


def test_a_lower_bias_prone_half_comes_out_NEGATIVE_which_is_what_we_measured():
    frame = trades(wobbling({"SPY": 0.40, "QQQ": 0.40, "AAPL": 0.00, "MSFT": 0.00}))
    frame["kind"] = kinds(frame, products=PRODUCTS)
    assert difference(frame, "kind", PRONE_TO_IT, FREE_OF_IT)["mean"] < 0


# ----------------------------------------------------------------- the bar

def test_the_bar_is_the_cumulative_sidak_bar_and_counts_this_measurement_too():
    frame = trades(wobbling({"SPY": 0.0, "QQQ": 0.0, "AAPL": 0.0, "MSFT": 0.0}))
    found = bound(frame, trials=3)
    assert found["trials"] == total_trials() + 3
    assert found["bar"] == pytest.approx(sidak_threshold(found["trials"]))


def test_a_gap_of_nothing_does_not_clear_the_bar():
    frame = trades(wobbling({"SPY": 0.0, "QQQ": 0.0, "AAPL": 0.0, "MSFT": 0.0}))
    found = bound(frame)
    assert found["clears"] is False
    assert "BELOW THE BAR" in " ".join(lines(found))


def test_both_halves_are_reported_separately_so_a_difference_can_be_read():
    frame = trades(wobbling({"SPY": 0.0, "QQQ": 0.0, "AAPL": 0.2, "MSFT": 0.2}))
    found = bound(frame)
    assert set(found["each"]) == {FREE_OF_IT, PRONE_TO_IT}
    assert found["each"][PRONE_TO_IT]["mean"] > found["each"][FREE_OF_IT]["mean"]


def test_the_mirror_is_reported_per_direction_because_beta_has_fooled_us_before():
    long_side = trades(wobbling({"SPY": 0.0, "QQQ": 0.0, "AAPL": 0.3, "MSFT": 0.3}), "LONG")
    short_side = trades(wobbling({"SPY": 0.0, "QQQ": 0.0, "AAPL": -0.3, "MSFT": -0.3}), "SHORT")
    found = bound(pd.concat([long_side, short_side], ignore_index=True))
    assert found["mirror"]["LONG"]["mean"] > 0 > found["mirror"]["SHORT"]["mean"]


# -------------------------------------------------------- what it is not

def test_the_report_refuses_to_call_the_bound_an_estimate():
    frame = trades(wobbling({"SPY": 0.0, "QQQ": 0.0, "AAPL": 0.1, "MSFT": 0.1}))
    said = " ".join(lines(bound(frame)))
    assert "upper bound" in said
    assert "not an estimate of survivorship" in said
    assert "not tight" in said
