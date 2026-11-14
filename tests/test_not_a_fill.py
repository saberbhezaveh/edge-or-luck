"""A transactions export has rows in it that are not trades. Task `p5m`.

`docs/number-format-decision.md` ended by naming this as unfinished, and
measuring it showed it was not a rough edge but a wall: a real Charles Schwab
Transactions file -- the US stock export, and US stocks are the market the page
offers first -- always has a dividend or a transfer in among the executions,
and ONE such row refused the whole file. The sentences it got were worse than
the refusal:

    row 3: the side is 'Qualified Dividend', and we could not tell whether that
    is a buy or a sell. Write buy or sell

Three of those per row, telling its owner to write `buy` on a dividend.
"""
import json

import pytest

from engine.browser import sheet_from_fills
from engine.pairing import read_fills
from engine.record import Unusable

COLUMNS = {"symbol": "Symbol", "at": "Date", "side": "Action",
           "size": "Quantity", "price": "Price"}


def traded(at, side, size="100", price="40.51"):
    return {"symbol": "NOTREAL", "at": at, "side": side, "size": size,
            "price": price}


def two_trades():
    return [traded("2026-03-02 10:05", "Buy"),
            traded("2026-03-02 11:16", "Sell", price="40.95")]


def transactions(*extra):
    """A transactions export: two round trips with other business in between."""
    rows = ["Date,Action,Symbol,Quantity,Price",
            "2026-03-02 10:05,Buy,NOTREAL,100,40.51",
            "2026-03-02 11:16,Sell,NOTREAL,100,40.95"]
    rows.extend(extra)
    rows.extend(["2026-03-13 10:05,Buy,NOTREAL,100,41.10",
                 "2026-03-13 11:16,Sell,NOTREAL,100,41.60"])
    return "\n".join(rows) + "\n"


# --- a row that is not an execution -------------------------------------


def test_a_row_with_no_price_and_no_size_is_not_an_execution():
    """No word list, and none wanted: an execution has a price and a size."""
    fills, notes = read_fills(two_trades() + [
        {"symbol": "NOTREAL", "at": "2026-03-05 00:00",
         "side": "Qualified Dividend", "size": "", "price": ""}])
    assert len(fills) == 2
    said = " ".join(str(notes[0]).split())
    assert "1 row in this file had neither a price nor a size" in said


def test_the_rows_left_out_are_counted_and_the_count_is_on_the_sheet():
    """Not dropped quietly. The trade count sets the bar this record is
    measured against, so a row this report left out is a row its submitter has
    to know about."""
    answer = json.loads(sheet_from_fills(
        transactions("2026-03-05 00:00,Qualified Dividend,NOTREAL,,",
                     "2026-03-06 00:00,MoneyLink Transfer,,,"),
        COLUMNS, 1, market="us_equity", spread_cents=1.0))
    assert answer["ok"] is True, answer
    flat = " ".join(answer["sheet"].split())
    assert "2 rows in this file had neither a price nor a size" in flat
    assert "do not count toward the trades on this sheet" in flat


def test_the_file_that_used_to_be_refused_outright_now_produces_a_sheet():
    answer = json.loads(sheet_from_fills(
        transactions("2026-03-05 00:00,Qualified Dividend,NOTREAL,,"),
        COLUMNS, 1, market="us_equity", spread_cents=1.0))
    assert answer["ok"] is True
    # Two round trips, and the dividend is not one of them.
    assert "2 of 2 trades" in " ".join(answer["sheet"].split())


def test_a_row_with_a_price_but_no_size_is_still_a_problem():
    """Half a fill is not a dividend. It looks like an execution and it is
    broken, and saying so is the right answer."""
    with pytest.raises(Unusable) as refused:
        read_fills(two_trades() + [traded("2026-03-05 10:00", "Buy", size="")])
    assert any("the size is empty" in str(one) for one in refused.value.problems)


def test_a_file_of_nothing_but_non_executions_is_refused_not_emptied():
    with pytest.raises(Unusable) as refused:
        read_fills([{"symbol": "NOTREAL", "at": "2026-03-05 00:00",
                     "side": "Dividend", "size": "", "price": ""}])
    assert "none of the rows in this file is a fill" in str(refused.value)


# --- a word we do not know, on a row that does look like a fill ---------


def test_an_unknown_direction_is_refused_once_per_word_with_its_count():
    """It was once per ROW. A submitter with forty `Reinvest Shares` rows got
    forty identical sentences."""
    with pytest.raises(Unusable) as refused:
        read_fills(two_trades() + [
            traded("2026-03-05 10:00", "Reinvest Shares", size="3", price="40.00"),
            traded("2026-03-06 10:00", "Reinvest Shares", size="2", price="41.00")])
    said = [" ".join(str(one).split()) for one in refused.value.problems]
    assert len(said) == 1, said
    assert "2 rows in this file say the side is 'Reinvest Shares'" in said[0]
    assert "would reverse every one of them" in said[0]


def test_one_such_row_reads_as_one_row_and_not_as_a_plural():
    with pytest.raises(Unusable) as refused:
        read_fills(two_trades() + [
            traded("2026-03-05 10:00", "Reinvest Shares", size="3", price="40.00")])
    assert "1 row in this file says the side is" in str(refused.value.problems[0])


def test_each_unknown_word_gets_its_own_sentence():
    with pytest.raises(Unusable) as refused:
        read_fills(two_trades() + [
            traded("2026-03-05 10:00", "Reinvest Shares", size="3", price="40.00"),
            traded("2026-03-06 10:00", "Stock Split", size="9", price="41.00")])
    said = sorted(" ".join(str(one).split()) for one in refused.value.problems)
    assert len(said) == 2
    assert "'Reinvest Shares'" in said[0] or "'Reinvest Shares'" in said[1]
    assert "'Stock Split'" in said[0] or "'Stock Split'" in said[1]


def test_a_bid_or_an_ask_is_still_the_other_refusal():
    """Not an unknown word: one platform means bought by it and another means
    sold, and that sentence says so. It is per-row and stays per-row."""
    with pytest.raises(Unusable) as refused:
        read_fills(two_trades() + [traded("2026-03-05 10:00", "bid")])
    assert any("reverse every trade in your file" in str(one)
               for one in refused.value.problems)


def test_a_cancelled_row_is_still_its_own_disclosure():
    """The status rule was there first and is untouched: two kinds of row are
    left out for two different reasons, and the sheet says both."""
    fills, notes = read_fills([
        dict(two_trades()[0], status="Filled"),
        dict(two_trades()[1], status="Filled"),
        dict(traded("2026-03-05 10:00", "Buy"), status="Cancelled"),
        {"symbol": "NOTREAL", "at": "2026-03-06 00:00", "side": "Dividend",
         "size": "", "price": "", "status": "Filled"}])
    said = " ".join(" ".join(str(one).split()) for one in notes)
    assert "1 rows were not fills" in said or "1 row" in said
    assert "had neither a price nor a size" in said
    assert len(fills) == 2
