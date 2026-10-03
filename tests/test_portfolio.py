"""The account, not the average share — and the books that have to balance.

A portfolio simulation is mostly bookkeeping, and bookkeeping fails quietly:
the first version of this left seventeen positions open for years because a bar
that both filled a trade and stopped it applied the two events in the wrong
order, and the equity curve carried their mark instead of their result. It read
-27.9% against a realised -0.3% and nothing in the output said so. So the
invariant is a test, and so is the bar that caused it.
"""
import pandas as pd
import pytest

from analysis.portfolio import Book, prices_from, simulate, with_costs

NOON = pd.Timestamp("2024-03-15 16:00", tz="UTC")          # midday in New York
LATER = NOON + pd.Timedelta(minutes=30)
START = 100_000.0


def flat(price=100.0):
    return lambda symbol, when: price


def row(symbol="AAPL", direction="LONG", entry=100.0, stop=99.0, exit_price=102.0,
        at=NOON, fill=NOON, out=LATER, cost=0.0, outcome="TARGET_2"):
    return {"symbol": symbol, "direction": direction, "setup": "pullback",
            "signal_entry": entry, "stop_loss": stop, "target_2": entry + 2 * (entry - stop),
            "exit": exit_price, "outcome": outcome, "entry_timestamp": at,
            "fill_timestamp": fill, "exit_timestamp": out, "new_cost_per_share": cost}


# ---------------------------------------------------------------- the books

def test_a_long_that_rises_is_worth_what_it_made():
    book = Book(START, flat())
    book.place(row(), 10, NOON)
    book.fill("AAPL", NOON)
    book.close("AAPL", LATER)
    assert book.closed[0]["profit"] == pytest.approx(10 * (102.0 - 100.0))
    assert book.balance(START, LATER)["realised"] == pytest.approx(20.0)


def test_a_short_that_falls_is_also_a_profit():
    book = Book(START, flat())
    book.place(row(direction="SHORT", exit_price=98.0), 10, NOON)
    book.fill("AAPL", NOON)
    book.close("AAPL", LATER)
    assert book.closed[0]["profit"] == pytest.approx(20.0)


def test_the_cost_comes_out_of_the_profit_not_out_of_nowhere():
    book = Book(START, flat())
    book.place(row(cost=0.05), 10, NOON)
    book.fill("AAPL", NOON)
    book.close("AAPL", LATER)
    assert book.closed[0]["profit"] == pytest.approx(20.0 - 10 * 0.05)
    assert book.balance(START, LATER)["equity"] == pytest.approx(START + 19.5)


def test_the_books_must_balance_and_say_so_when_they_do_not():
    book = Book(START, flat())
    book.place(row(), 10, NOON)
    book.fill("AAPL", NOON)
    book.close("AAPL", LATER)
    book.cash += 1_000                       # money from nowhere
    with pytest.raises(AssertionError, match="do not balance"):
        book.balance(START, LATER)


def test_a_position_left_open_cannot_be_reconciled_and_is_refused():
    # The exact failure the first version hid: equity carried a mark instead of
    # a result, and the number simply came out worse than it was.
    book = Book(START, flat())
    book.place(row(), 10, NOON)
    book.fill("AAPL", NOON)
    with pytest.raises(AssertionError, match="still"):
        book.balance(START, LATER)


# ---------------------------------------------------------------- the bar that does both

def test_a_bar_that_fills_a_trade_and_stops_it_still_closes_the_position():
    # analysis/fills.py allows exactly this, so the two events share a
    # timestamp. Applying the close first found nothing to close and then
    # opened a position that never shut.
    one = row(exit_price=99.0, fill=NOON, out=NOON, outcome="STOP")
    book, taken, refusals = simulate(pd.DataFrame([one]), flat(), equity=START)
    assert len(book.closed) == 1 and not book.open
    assert book.closed[0]["profit"] < 0


def test_a_signal_that_never_filled_frees_the_name_again():
    missed = row(fill=pd.NaT, outcome="NO_FILL")
    book, taken, refusals = simulate(pd.DataFrame([missed]), flat(), equity=START)
    assert not book.open and not book.orders and not book.closed
    assert book.balance(START, LATER)["realised"] == 0


def test_a_refusal_is_recorded_with_the_rule_that_refused_it():
    # Two decisions in the same name a minute apart: the second is the same
    # trade queued, and the gate says so.
    first = row(at=NOON)
    again = row(at=NOON + pd.Timedelta(minutes=1), fill=NOON + pd.Timedelta(minutes=1))
    book, taken, refusals = simulate(pd.DataFrame([first, again]), flat(), equity=START)
    assert len(refusals) == 1
    assert refusals["rule"].iloc[0] in ("overtrading", "duplicate_position", "open_order")


# ---------------------------------------------------------------- the inputs

def test_costs_are_joined_to_the_trade_they_belong_to():
    # `priced` keeps only the filled rows and renumbers them, so joining on
    # position attaches each cost to the wrong trade.
    frame = pd.DataFrame([row(symbol="AAPL"), row(symbol="MSFT"), row(symbol="NVDA")])
    costed = pd.DataFrame([{"symbol": "NVDA", "entry_timestamp": NOON,
                            "new_cost_per_share": 0.07}])
    joined = with_costs(frame, costed)
    costs = dict(zip(joined["symbol"], joined["new_cost_per_share"]))
    assert costs["NVDA"] == pytest.approx(0.07)
    assert costs["AAPL"] == 0 and costs["MSFT"] == 0


def test_a_price_is_the_last_one_at_or_before_the_moment_asked_about():
    index = pd.DatetimeIndex([NOON, NOON + pd.Timedelta(minutes=5)])
    price = prices_from({"AAPL": {"index": index, "close": [10.0, 11.0]}})
    assert price("AAPL", NOON + pd.Timedelta(minutes=1)) == 10.0
    assert price("AAPL", NOON + pd.Timedelta(minutes=5)) == 11.0
    assert price("AAPL", NOON - pd.Timedelta(minutes=1)) is None
    assert price("NOPE", NOON) is None
