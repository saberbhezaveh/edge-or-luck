"""Measuring the spread our own signals traded at, without a network.

The network is the point of the script, so it is the one thing these tests do
not exercise: everything that handles an answer takes the fetcher as an
argument, and the tests hand it one that cannot fail in interesting ways by
accident.
"""
import pandas as pd
import pytest

from data.spread_sample import describe, draw, filled_signals, legs_of, measure

STAMPS = pd.date_range("2026-06-01 14:30", periods=4, freq="1h", tz="UTC")


def signals(count=4, filled=None):
    filled = [True] * count if filled is None else filled
    return pd.DataFrame({
        "symbol": ["AAPL", "MSFT", "AAPL", "MSFT"][:count],
        "direction": ["LONG", "SHORT", "LONG", "SHORT"][:count],
        "outcome": ["TARGET_2", "STOP", "TIME_EXIT", "NO_FILL"][:count],
        "signal_entry": [100.0, 200.0, 300.0, 400.0][:count],
        "exit": [101.0, 199.0, 301.0, None][:count],
        "fill_timestamp": [stamp if ok else pd.NaT for stamp, ok in zip(STAMPS, filled)],
        "exit_timestamp": list(STAMPS + pd.Timedelta("1h"))[:count],
    })


PRICES = {"AAPL": 100.0, "MSFT": 200.0}       # what the QUOTE says, raw


def quote(spread=0.01, prices=None):
    prices = PRICES if prices is None else prices

    def answer(symbol, when):
        bid = prices[symbol]
        return {"bid": bid, "ask": bid + spread, "spread": spread,
                "mid": bid + spread / 2, "bid_size": 300.0, "ask_size": 300.0,
                "as_of": when}

    return answer


# ---------------------------------------------------------------- what is sampled

def test_a_signal_that_never_filled_is_not_in_the_sample(tmp_path):
    # It paid nothing, so it has no spread to measure and would dilute the one
    # we are trying to see.
    frame = signals(filled=[True, False, True, False])
    frame.to_parquet(tmp_path / "x.parquet", index=False)
    kept = filled_signals(tmp_path)
    assert len(kept) == 2 and kept["fill_timestamp"].notna().all()


def test_an_empty_sweep_folder_says_so_rather_than_returning_nothing(tmp_path):
    assert filled_signals(tmp_path) is None


def test_the_same_seed_draws_the_same_trades():
    frame = signals()
    assert list(draw(frame, 2, 7)["symbol"]) == list(draw(frame, 2, 7)["symbol"])


def test_a_larger_draw_contains_the_smaller_one():
    # The claim config makes: a later, bigger sample can be compared with this
    # one because it is the same sample plus more, not a different sample that
    # happens to be bigger.
    many = pd.DataFrame({"symbol": [f"S{i}" for i in range(500)],
                         "fill_timestamp": pd.date_range("2024-01-01", periods=500, tz="UTC")})
    assert set(draw(many, 20, 7)["symbol"]) <= set(draw(many, 100, 7)["symbol"])


def test_asking_for_more_than_there_is_returns_everything_once():
    frame = signals()
    assert len(draw(frame, 99, 7)) == len(frame)


# ---------------------------------------------------------------- which quotes are asked for

def test_each_trade_asks_about_both_the_way_in_and_the_way_out():
    legs = legs_of(signals(2))
    assert len(legs) == 4
    assert set(legs["leg"]) == {"entry", "exit"}


def test_a_leg_with_no_timestamp_is_not_asked_about():
    frame = signals(2)
    frame.loc[0, "exit_timestamp"] = pd.NaT
    assert len(legs_of(frame)) == 3


def test_the_moment_asked_about_is_inside_the_bar_and_never_its_edge():
    # The bar does not say when in itself the trade happened, and its open is
    # not a neutral guess: at 09:30 the open stamp is twelve milliseconds after
    # the bell, where the book has not refilled and the quote is ten times
    # wider than it is a minute later.
    legs = legs_of(signals(4), bar_minutes=5)
    inside = legs["when"] - legs["bar_open"]
    assert (inside >= pd.Timedelta(0)).all()
    assert (inside < pd.Timedelta(minutes=5)).all()
    assert (inside > pd.Timedelta(0)).all()               # never the open itself


def test_the_same_seed_asks_about_the_same_moments():
    first = legs_of(signals(4), bar_minutes=5, seed=3)["when"]
    again = legs_of(signals(4), bar_minutes=5, seed=3)["when"]
    assert list(first) == list(again)
    other = legs_of(signals(4), bar_minutes=5, seed=4)["when"]
    assert list(first) != list(other)


def test_the_bar_is_kept_so_a_result_can_be_read_by_time_of_day():
    legs = legs_of(signals(1), bar_minutes=5)
    assert (legs["bar_open"].dt.second == 0).all()
    assert legs["offset_seconds"].between(0, 300).all()


def test_each_leg_carries_the_price_it_traded_at():
    # Needed for both units: cents on their own cannot be turned into bps.
    legs = legs_of(signals(1))
    assert set(legs["price"]) == {100.0, 101.0}


# ---------------------------------------------------------------- answers, including the ones that fail

def test_a_quote_that_cannot_be_read_is_recorded_with_a_reason():
    # Dropped rows would leave a sample of the names that were easy to read.
    measured = measure(legs_of(signals(1)), lambda symbol, when: None,
                       sleep=lambda seconds: None)
    assert len(measured) == 2
    assert measured["why_missing"].notna().all() and measured["spread"].isna().all()


def test_a_fetcher_that_raises_is_retried_and_then_given_up_on():
    tries = []

    def angry(symbol, when):
        tries.append(symbol)
        raise TimeoutError("nope")

    measured = measure(legs_of(signals(1)), angry, sleep=lambda seconds: None, attempts=3)
    assert len(tries) == 3 * len(measured)
    assert measured["why_missing"].str.startswith("TimeoutError").all()


def test_a_fetcher_that_succeeds_is_not_retried():
    tries = []

    def once(symbol, when):
        tries.append(symbol)
        return quote()(symbol, when)

    measure(legs_of(signals(1)), once, sleep=lambda seconds: None, attempts=3)
    assert len(tries) == 2


def test_a_spread_tighter_than_the_tick_is_kept_but_marked():
    measured = measure(legs_of(signals(1)), quote(spread=0.0001),
                       sleep=lambda seconds: None)
    assert measured["spread"].notna().all()                  # kept, so it can be counted
    assert measured["why_missing"].notna().all()             # but not believed
    assert describe(measured) is None                        # and not described


# ---------------------------------------------------------------- the two units

def test_the_same_spread_is_a_different_cost_at_a_different_price():
    # The whole argument for replacing a flat rate. A penny is a penny in cents
    # and is not a constant in basis points.
    measured = measure(legs_of(signals(2)), quote(), sleep=lambda seconds: None)
    good = describe(measured)
    assert good["spread"].nunique() == 1
    assert good["bps"].nunique() > 1
    cheapest = good.loc[good["mid"].idxmin(), "bps"]
    dearest = good.loc[good["mid"].idxmax(), "bps"]
    assert cheapest > dearest


def test_the_cost_is_measured_against_the_quote_not_against_the_bar():
    # The cached bars are adjusted for splits and dividends; a quote is raw. A
    # raw spread over an adjusted price is two different prices for the same
    # share, and it overstated every dividend payer in the first sample.
    measured = measure(legs_of(signals(1)), quote(prices={"AAPL": 200.0}),
                       sleep=lambda seconds: None)
    good = describe(measured)
    assert (good["price"] < good["mid"] / 1.5).all()          # the bar says 100, the quote 200
    assert good["bps"].nunique() == 1                         # one quote, one cost
    assert good["bps"].iloc[0] == pytest.approx(1e4 * 0.01 / 200.005)
    assert (good["adjustment_ratio"] < 1).all()               # and the gap is recorded


def test_a_penny_wide_quote_is_not_called_impossible():
    # 0.01 in binary floating point is not 0.01. The first version of this
    # threw away 488 of 2,000 measured quotes, every one of them a penny, and
    # so measured only the wide ones.
    measured = measure(legs_of(signals(1)), quote(spread=164.31 - 164.30),
                       sleep=lambda seconds: None)
    assert measured["why_missing"].isna().all()


def test_a_locked_market_is_named_rather_than_called_nonsense():
    measured = measure(legs_of(signals(1)), quote(spread=0.0), sleep=lambda seconds: None)
    assert measured["why_missing"].str.contains("locked").all()


def test_the_half_spread_is_what_a_leg_pays():
    good = describe(measure(legs_of(signals(1)), quote(), sleep=lambda seconds: None))
    assert (good["half_spread_bps"] == good["bps"] / 2).all()


def test_the_width_is_also_reported_in_ticks_of_the_day():
    good = describe(measure(legs_of(signals(1)), quote(spread=0.01),
                            sleep=lambda seconds: None))
    # ONE tick, not two. This line read `2.0  # a penny, in half-pennies, in
    # 2026` and was asserting the bug: the half-penny increment was adopted for
    # November 2025 and then exempted by the SEC until the first business day of
    # November 2026, so a 2026 quote is still measured in pennies. Checked on
    # the SEC's own pages, 2026-10-08.
    assert good["ticks_wide"].iloc[0] == pytest.approx(1.0)
    from analysis.costs import tick_floor
    assert tick_floor(100.0, good["when"].iloc[0]) == pytest.approx(0.01)
