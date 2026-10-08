"""A book that never crossed the spread: both ends, and neither on its own.

The test that matters most is `test_a_lever_big_enough_to_flip_the_sign_is_seen
_to_flip_it`. Every conclusion this module reaches is "no, not enough", and a
module whose arithmetic silently could not see "yes" would reach that conclusion
whatever the data said. So it has to be shown finding a flip it was given.
"""
import logging

import pandas as pd
import pytest

from analysis import resting
from analysis.costs import AGGRESSIVE, PASSIVE, tick_floor
from analysis.sweep_report import reads_as_beta

STAMP = pd.Timestamp("2024-03-05 15:00", tz="UTC")       # inside the session, plain bucket


def book(rows=24, gross=0.01, risk=1.0, symbol="SPY"):
    """A filled book `priced` can cost, with a real MIX of entry styles in it.

    The mix is the point: "as filled" is a measurement of how the entries
    actually went, and a fixture where every row rests would let a bug that
    ignores `market_at_order` pass. A buy at or above the market crosses, a buy
    below it rests, and the mirror for a sell -- so the market price is placed
    on either side in turn.
    """
    rows_out = []
    for i in range(rows):
        long_side = i % 2 == 0
        crosses = (i // 2) % 2 == 0
        # LONG crosses when the market is BELOW the entry; SHORT when it is above.
        market = 100.0 + (-0.5 if crosses == long_side else 0.5)
        rows_out.append({
            "symbol": symbol, "filled": True, "direction": "LONG" if long_side else "SHORT",
            "setup": "pullback", "outcome": "TIME_EXIT",
            "signal_entry": 100.0, "exit": 100.0 + gross * risk, "stop_loss": 100.0 - risk,
            "risk_per_share": risk, "gross_r": gross, "cost_r": 0.0,
            "fill_timestamp": STAMP, "exit_timestamp": STAMP + pd.Timedelta(hours=1),
            "market_at_order": market,
            "date": STAMP.date(), "entry_timestamp": STAMP,
        })
    return pd.DataFrame(rows_out)


# --- the ends -----------------------------------------------------------------

def test_both_ends_exist_and_are_the_two_styles():
    assert set(resting.ENDS.values()) == {PASSIVE, AGGRESSIVE}
    assert resting.ENDS["optimistic"] == PASSIVE
    assert resting.ENDS["pessimistic"] == AGGRESSIVE


def test_three_books_are_costed_and_the_first_is_not_forced():
    costed = resting.books(book())
    assert set(costed) == {"as filled", "optimistic", "pessimistic"}
    # The derived mix must hold BOTH styles; the two counterfactuals hold one each.
    assert set(costed["as filled"]["entry_style"]) == {PASSIVE, AGGRESSIVE}
    assert set(costed["optimistic"]["entry_style"]) == {PASSIVE}
    assert set(costed["pessimistic"]["entry_style"]) == {AGGRESSIVE}


def test_resting_never_costs_more_than_crossing():
    costed = resting.books(book())
    assert (costed["optimistic"]["new_cost_r"].mean()
            < costed["pessimistic"]["new_cost_r"].mean())


def test_the_pessimistic_end_is_the_one_a_conclusion_may_quote(caplog):
    """Both ends are printed, and the optimistic one is never printed alone."""
    with caplog.at_level(logging.INFO, logger="analysis.resting"):
        resting._report({"ceiling": resting.ceiling(*[resting.books(book())[name] for name in
                                                      ("as filled", "optimistic", "pessimistic")]),
                         "discrimination": None, "fill_rate": None})
    assert "all passive, filled as modelled" in caplog.text
    assert "all passive, every one adversely selected" in caplog.text
    assert "No conclusion is drawn from the optimistic end" in caplog.text


# --- the ceiling --------------------------------------------------------------

def test_the_saving_is_the_difference_between_the_two_means():
    costed = resting.books(book())
    sizes = resting.ceiling(costed["as filled"], costed["optimistic"], costed["pessimistic"])
    assert sizes["saving"] == pytest.approx(sizes["optimistic"]["mean"] - sizes["current"]["mean"])


def test_a_lever_big_enough_to_flip_the_sign_is_seen_to_flip_it():
    """The whole module says "not enough". It must be able to say "enough".

    A book whose gross R is comfortably positive has an optimistic end above zero,
    and `flips_the_sign` has to come back True -- otherwise every "NO" this module
    prints could mean "the arithmetic cannot see a YES".
    """
    costed = resting.books(book(gross=0.5))
    sizes = resting.ceiling(costed["as filled"], costed["optimistic"], costed["pessimistic"])
    assert sizes["optimistic"]["mean"] > 0
    assert sizes["flips_the_sign"] is True


def test_a_lever_too_small_does_not_claim_to_flip_it():
    costed = resting.books(book(gross=-0.5))
    sizes = resting.ceiling(costed["as filled"], costed["optimistic"], costed["pessimistic"])
    assert sizes["optimistic"]["mean"] < 0
    assert sizes["flips_the_sign"] is False


def test_an_empty_book_says_nothing_rather_than_raising():
    empty = book().iloc[:0]
    assert resting.ceiling(empty, empty, empty) is None


def test_the_claim_count_comes_from_config_not_from_a_literal():
    from core.config import CONFIG
    assert resting.CLAIMS == CONFIG["power"]["claims_per_resting_test"]


# --- the resting limit, which is the only decidable version -------------------

def bars_from(lows, closes=None, opens=None):
    index = pd.date_range("2024-03-05 14:30", periods=len(lows), freq="5min", tz="UTC")
    closes = closes if closes is not None else [100.0] * len(lows)
    opens = opens if opens is not None else closes
    return pd.DataFrame({"open": opens, "high": [max(c, o) + 1 for c, o in zip(closes, opens)],
                         "low": lows, "close": closes, "volume": 1e6, "vwap": closes,
                         "trade_count": 10.0}, index=index)


class FakeCache:
    def __init__(self, bars):
        self.bars = bars
        self.root = "test"

    def load(self, key):
        return self.bars, {}


def one_signal(direction="LONG", setup="pullback"):
    frame = book(rows=1)
    frame["direction"] = direction
    frame["setup"] = setup
    frame["entry_timestamp"] = pd.Timestamp("2024-03-05 14:30", tz="UTC")
    return frame


def test_a_long_rests_one_tick_below_the_close_and_a_short_above_it():
    bars = bars_from([99.0, 99.0, 99.0])
    tick = tick_floor(100.0, bars.index[0])
    long_rate = resting.fill_rate(one_signal("LONG"), symbols=["SPY"], cache=FakeCache(bars))
    short_rate = resting.fill_rate(one_signal("SHORT"), symbols=["SPY"], cache=FakeCache(bars))
    assert long_rate["limit"].iloc[0] == pytest.approx(100.0 - tick)
    assert short_rate["limit"].iloc[0] == pytest.approx(100.0 + tick)


def test_a_price_that_never_comes_back_is_a_non_fill():
    """The low never reaches the bid, so the signal is simply lost."""
    bars = bars_from([100.5, 101.0, 102.0])
    rate = resting.fill_rate(one_signal("LONG"), symbols=["SPY"], cache=FakeCache(bars))
    assert rate["filled"].iloc[0] is False or not rate["filled"].iloc[0]


def test_a_price_that_comes_back_is_a_fill():
    bars = bars_from([100.5, 99.0, 101.0])
    rate = resting.fill_rate(one_signal("LONG"), symbols=["SPY"], cache=FakeCache(bars))
    assert bool(rate["filled"].iloc[0])


def test_an_order_already_executable_at_the_next_open_is_named_as_such():
    """It crosses whatever we intended, so it is the share no offset can reach."""
    bars = bars_from([98.0, 98.0], opens=[98.5, 98.5])
    rate = resting.fill_rate(one_signal("LONG"), symbols=["SPY"], cache=FakeCache(bars))
    assert bool(rate["marketable"].iloc[0])


def test_a_breakout_is_not_asked_whether_a_resting_bid_would_fill():
    """Its entry is above the close by construction, so resting is not a small
    change to it -- it is a different hypothesis, and silently measuring one as
    the other is how a report comes to describe a strategy nobody ran."""
    bars = bars_from([99.0, 99.0])
    rate = resting.fill_rate(one_signal("LONG", setup="breakout"),
                             symbols=["SPY"], cache=FakeCache(bars))
    assert rate.empty
    assert "breakout" not in resting.ENTERS_AT_THE_CLOSE


def test_a_symbol_with_no_bars_is_skipped_not_guessed_at():
    rate = resting.fill_rate(one_signal("LONG"), symbols=["SPY"], cache=FakeCache(None))
    assert rate.empty


# --- the gross side, which is a description -----------------------------------

def test_the_gross_difference_is_read_on_both_sides_of_the_mirror():
    frame = resting.books(book(rows=40))["as filled"]
    gross = resting.discrimination(frame)
    assert set(gross["mirror"]) == {"LONG", "SHORT"}
    assert gross["gap"] is not None
    assert reads_as_beta(gross["mirror"]) in (True, False, None)


def test_a_frame_without_a_style_column_is_not_described():
    """An uncosted book has no styles to compare, and says so."""
    assert "entry_style" not in book()
    assert resting.discrimination(book()) is None
