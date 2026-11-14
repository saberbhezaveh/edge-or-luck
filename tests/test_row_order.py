"""A file with a date and no clock, and the order nobody stated. Task `p5o`.

`p5n` measured twenty-nine real exports and found that of the four the reader
got as far as naming, ALL FOUR were stopped by the time of day. The files
people have are transaction statements: one row per side, one date, no clock.
`p5k` was right that using the row order is a decision of ours that moves every
number -- so it is pre-registered
(`docs/preregistration-row-order.md`, written before a record was read this
way), disclosed on every sheet, and measured against the reverse
(`docs/row-order-result.md`: one record of twenty-five moved, and that one was
refused a grade).
"""
import datetime as dt
import json

import pytest

from engine.browser import look_at_csv, sheet_from_fills
from engine.mapping import fills_missing, obvious_fills
from engine.pairing import (BACKWARD, FIFO, FORWARD, NO_CLOCK, ROW_ORDER,
                            about_the_reversal, as_record, only_a_date,
                            read_fills, reversed_within_dates)
from engine.record import LIVE

COLUMNS = {"symbol": "Symbol", "date": "Date", "side": "Action",
           "size": "Quantity", "price": "Price"}


def fill(date, side, price, size="100"):
    return {"symbol": "NOTREAL", "date": date, "side": side, "size": size,
            "price": price}


def a_statement(*rows):
    lines = ["Date,Action,Symbol,Quantity,Price"]
    for one in rows:
        lines.append("{},{},NOTREAL,{},{}".format(
            one["date"], one["side"], one["size"], one["price"]))
    return "\n".join(lines) + "\n"


# --- a date is a stamp, and a time alone is not -------------------------


def test_a_date_with_no_clock_is_read_rather_than_refused():
    rows = [fill("2026-03-02", "Buy", "40.51"),
            fill("2026-03-02", "Sell", "40.95")]
    assert only_a_date(rows) is True
    fills, notes = read_fills(rows)
    assert len(fills) == 2
    assert fills[0].at == dt.datetime(2026, 3, 2)


def test_the_lookup_takes_a_date_column_on_its_own():
    guess = obvious_fills(["Symbol", "Trade Date", "Buy/Sell", "Quantity",
                           "Trade Price"])
    assert fills_missing(guess) == ()
    assert guess.columns["date"] == "Trade Date"


def test_a_clock_with_no_day_places_nothing():
    guess = obvious_fills(["Symbol", "Trade Time", "Buy/Sell", "Quantity",
                           "Trade Price"])
    assert "at" in fills_missing(guess)


def test_a_file_of_iso_dates_is_read_like_one_of_slashed_dates():
    """The bug the first version of this task had: the flag for `only a date`
    was given the same name as the date-order disclosure, so a file of ISO
    dates lost it and was refused for an empty time, while a file of slashed
    dates worked by accident."""
    for date in ("2026-03-02", "13/03/2026"):
        fills, _ = read_fills([fill(date, "Buy", "40.51"),
                               fill(date, "Sell", "40.95")])
        assert len(fills) == 2, date


# --- the reversal -------------------------------------------------------


def test_reversing_turns_each_date_round_and_leaves_the_dates_in_place():
    rows = [fill("2026-03-02", "Buy", "1"), fill("2026-03-02", "Sell", "2"),
            fill("2026-03-03", "Buy", "3"), fill("2026-03-03", "Sell", "4"),
            fill("2026-03-03", "Buy", "5")]
    fills, _ = read_fills(rows)
    turned = reversed_within_dates(fills)
    assert [one.price for one in turned] == [2.0, 1.0, 5.0, 4.0, 3.0]
    # The dates themselves stay where they are.
    assert [one.at.date() for one in turned] == [one.at.date() for one in fills]


def test_the_two_orders_really_do_pair_differently():
    """A date with a buy, a buy and a sell: which lot the sell closes depends
    on the order, and so does the trade that comes out of it."""
    rows = [fill("2026-03-02", "Buy", "10"), fill("2026-03-02", "Buy", "20"),
            fill("2026-03-02", "Sell", "30")]
    forward = as_record(rows, LIVE, 1, FIFO, None, False, None, None, FORWARD)
    backward = as_record(rows, LIVE, 1, FIFO, None, False, None, None, BACKWARD)
    assert [t.entry_price for t in forward.trades] == [10.0]
    assert [t.entry_price for t in backward.trades] == [30.0]


# --- what the sheet says ------------------------------------------------


def test_every_such_record_says_whose_assumption_the_order_is():
    record = as_record([fill("2026-03-02", "Buy", "40.51"),
                        fill("2026-03-02", "Sell", "40.95")],
                       LIVE, 1)
    said = " ".join(" ".join(str(one) for one in record.notes).split())
    assert "carried no time of day" in said
    assert "the order of the rows in the file was used" in said
    assert "nobody was asked" in said


def test_the_disclosure_carries_the_numbers_and_not_only_the_flag():
    """Amendment 1 to the pre-registration, and the measurement that caused
    it: the verdict almost never moves and the clustered t moves by a third in
    the middle record and tenfold at worst."""
    said = " ".join(about_the_reversal(False, 0.019, 0.181).split())
    assert "the verdict is the same" in said.lower()
    assert "0.019" in said and "0.181" in said
    moved = " ".join(about_the_reversal(True, 1.282, 0.599).split())
    assert "no grade is issued" in moved
    assert "1.282" in moved and "0.599" in moved
    assert "could not be measured either way" in about_the_reversal(False, None, None)


def test_the_sheet_of_a_dated_file_carries_both_sentences():
    text = a_statement(fill("2026-03-02", "Buy", "40.51"),
                       fill("2026-03-02", "Sell", "40.95"),
                       fill("2026-03-13", "Buy", "41.10"),
                       fill("2026-03-13", "Sell", "41.60"))
    answer = json.loads(sheet_from_fills(text, COLUMNS, 1, market="us_equity",
                                         spread_cents=1.0))
    assert answer["ok"] is True, answer
    flat = " ".join(answer["sheet"].split())
    assert "carried no time of day" in flat
    assert "with the rows reversed inside each date" in flat


def test_the_page_is_told_before_anything_is_measured():
    text = a_statement(fill("2026-03-02", "Buy", "40.51"),
                       fill("2026-03-02", "Sell", "40.95"))
    looked = json.loads(look_at_csv(text))
    assert looked["ok"] is True
    assert looked["missing"] == []
    assert NO_CLOCK in looked["says"]


def test_a_date_column_that_holds_times_keeps_them():
    """The regression the first version of this task had.

    `Date` holding `2026-03-02 10:05` is a stamp. Reading it as a date threw
    the clock away and then disclosed an assumption that was not being made.
    Two different questions: whether the file stamps with a date column, and
    whether those cells carry a time.
    """
    from engine.pairing import dates_instead, no_clock_in

    rows = [fill("2026-03-02 10:05", "Buy", "40.51"),
            fill("2026-03-02 11:16", "Sell", "40.95")]
    assert dates_instead(rows) is True
    assert only_a_date(rows) is False
    assert no_clock_in(["2026-03-02"]) is True
    assert no_clock_in(["2026-03-02 10:05"]) is False
    fills, notes = read_fills(rows)
    assert fills[0].at == dt.datetime(2026, 3, 2, 10, 5)
    assert not any("no time of day" in str(one) for one in notes)


def test_a_file_with_real_times_is_left_alone():
    """No reversal, no sentence: the clock gave the order and it is not ours."""
    text = ("symbol,at,side,size,price\n"
            "NOTREAL,2026-03-02 10:05,Buy,100,40.51\n"
            "NOTREAL,2026-03-02 11:16,Sell,100,40.95\n")
    columns = {"symbol": "symbol", "at": "at", "side": "side", "size": "size",
               "price": "price"}
    answer = json.loads(sheet_from_fills(text, columns, 1, market="us_equity",
                                         spread_cents=1.0))
    assert answer["ok"] is True
    flat = " ".join(answer["sheet"].split())
    assert "carried no time of day" not in flat
    assert "rows reversed" not in flat


def test_the_flag_is_one_of_the_reasons_a_grade_is_withheld():
    assert ROW_ORDER == "row order"
