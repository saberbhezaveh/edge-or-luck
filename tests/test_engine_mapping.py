"""Column mapping, and the proof that no number passes through the model.

The rule this task exists to enforce is one sentence: a language model may guess
which column is which, the submitter confirms the guess, and no price, size or
date ever reaches the model or comes back from it. Three tests here are the
proof rather than a check of behaviour:

  * `test_the_prompt_is_a_function_of_the_headers_alone` builds two files with
    the same columns and wildly different contents, and asserts the prompt is
    byte-identical. A prompt that cannot see a value cannot leak one.
  * `test_whatever_the_model_answers_the_value_is_one_of_our_own_header_objects`
    checks IDENTITY, not equality: the string that comes out of `read_answer` is
    the header object from the list we passed in. The headers here are built
    character by character so they are not interned, which makes `is` a real
    test and not an accident of Python's string table.
  * `test_the_mapping_supplies_a_key_and_never_a_value` asserts the same for the
    applied rows: every value is the object that was in the submitted row.
"""
import datetime as dt
import json

import pytest

from engine.mapping import (ASKED, FILLS, GUESSED, LOOKED_UP, ROUND_TRIP, UNREADABLE,
                            WANTED, Guess, NotConfirmed, Unmappable, apply, confirm,
                            headers_of, obvious, question, read_answer, shape, told,
                            why_not_readable)
from engine.record import COLUMNS, LIVE, PER_TRADE, read


def fresh(text):
    """A string equal to `text` and not the same object as the literal."""
    return "".join(character for character in text)


MT = [fresh(name) for name in ("Ticket", "Symbol", "Type", "Volume", "Open Time",
                               "Price", "S / L", "Close Time", "Close", "Profit")]

IBKR = ["Symbol", "Quantity", "Date/Time", "Action", "Avg Entry Price",
        "Avg Exit Price", "Realized P/L"]


def metatrader_rows(count=3):
    out = []
    for i in range(count):
        out.append({
            "Ticket": 100000 + i,
            "Symbol": "EURUSD",
            "Type": "buy" if i % 2 == 0 else "sell",
            "Volume": 1.0,
            "Open Time": "2025-03-1{} 10:30".format(i + 2),
            "Price": 1.08420,
            "S / L": 1.08000,
            "Close Time": "2025-03-1{} 15:45".format(i + 2),
            "Close": 1.08610,
            "Profit": 19.0,
        })
    return out


# --- what leaves the file ------------------------------------------------


def test_only_the_column_names_leave_the_file():
    rows = metatrader_rows()
    found = headers_of(rows)
    assert list(found) == MT
    flattened = " ".join(str(value) for value in found)
    for value in ("1.08420", "EURUSD", "100000", "2025-03-12"):
        assert value not in flattened


def test_headers_are_collected_across_rows_not_only_the_first():
    rows = [{"a": 1}, {"a": 2, "b": 3}]
    assert headers_of(rows) == ("a", "b")


def test_the_prompt_is_a_function_of_the_headers_alone():
    """Two files, same columns, nothing else alike. One prompt."""
    quiet = metatrader_rows()
    loud = [dict(row, **{"Price": 999999.123456, "Symbol": "UNMISTAKABLE",
                         "Close Time": "1999-12-31 23:59", "Volume": 424242})
            for row in quiet]
    assert question(headers_of(quiet)) == question(headers_of(loud))


def test_the_prompt_carries_the_columns_and_none_of_the_contents():
    rows = metatrader_rows()
    asked = question(headers_of(rows))
    for header in MT:
        assert header in asked
    for value in ("1.08420", "1.08610", "EURUSD", "100000", "2025-03-12", "19.0"):
        assert value not in asked


def test_the_prompt_can_be_narrowed_to_what_the_lookup_could_not_place():
    asked = question(MT, still_needed=("direction",))
    assert "direction --" in asked
    assert "entry_price --" not in asked


# --- what can come back --------------------------------------------------


ANSWERS = [
    '{"symbol": "Symbol", "entry_price": "Price"}',
    '{"symbol": "symbol", "entry_price": "  price  "}',          # sloppy case
    '{"symbol": "Symbol", "entry_price": "1.08420"}',            # a VALUE
    '{"symbol": "Symbol", "size": 1.0}',                         # a number
    '{"symbol": "Symbol", "entry_price": "Entry Price"}',        # not in the file
    '{"symbol": "Symbol", "profit": "Profit"}',                  # not a quantity
    '{"entry_price": "Price", "exit_price": "Price"}',            # one column twice
    '{"symbol": null}',
    '["Symbol", "Price"]',
    'Sure! Here is the mapping: {"symbol": "Symbol"}',
    '',
    '{}',
]


@pytest.mark.parametrize("answer", ANSWERS)
def test_whatever_the_model_answers_the_value_is_one_of_our_own_header_objects(answer):
    """The proof. Either the answer is refused, or every value it produced is
    the header object we handed in -- identity, not equality."""
    try:
        guess = read_answer(answer, MT)
    except Unmappable as refused:
        assert str(refused)                      # a sentence, not a trace
        return
    for name, header in guess.columns.items():
        assert name in WANTED
        assert any(header is ours for ours in MT), (name, header)


def test_a_value_from_the_file_is_refused_in_the_sentence_that_names_it():
    with pytest.raises(Unmappable, match="no such column"):
        read_answer('{"entry_price": "1.08420"}', MT)


def test_a_quantity_this_engine_does_not_read_is_refused():
    with pytest.raises(Unmappable, match="not a quantity"):
        read_answer('{"profit": "Profit"}', MT)


def test_one_column_cannot_be_two_quantities():
    with pytest.raises(Unmappable, match="cannot be two quantities"):
        read_answer('{"entry_price": "Price", "exit_price": "Price"}', MT)


def test_an_answer_that_is_not_json_names_no_column():
    with pytest.raises(Unmappable, match="not JSON"):
        read_answer("the second one, probably", MT)


# --- the lookup, which needs no model at all -----------------------------


def test_a_metatrader_export_is_recognised_without_a_model():
    guess = obvious(MT)
    assert guess.source == LOOKED_UP
    assert guess.columns["symbol"] == "Symbol"
    assert guess.columns["size"] == "Volume"
    assert guess.columns["entry_at"] == "Open Time"
    assert guess.columns["exit_at"] == "Close Time"
    assert guess.columns["entry_price"] == "Price"
    assert guess.columns["exit_price"] == "Close"
    assert guess.columns["stop_price"] == "S / L"
    assert guess.columns["direction"] == "Type"
    assert guess.complete


def test_the_lookup_never_claims_one_column_for_two_quantities():
    guess = obvious(IBKR)
    assert len(set(guess.columns.values())) == len(guess.columns)


def test_what_the_lookup_could_not_place_is_named_rather_than_guessed():
    guess = obvious(["Instrument", "Qty", "Opened", "Closed"])
    assert set(guess.missing) == {"direction", "entry_price", "exit_price"}
    assert not guess.complete


def test_columns_nothing_was_mapped_to_are_listed_and_not_read():
    guess = obvious(MT)
    assert "Profit" in guess.unused(MT)
    assert "Ticket" in guess.unused(MT)


# --- nothing is applied unconfirmed --------------------------------------


def test_a_mapping_nobody_checked_is_not_applied():
    with pytest.raises(NotConfirmed, match="nobody checked"):
        apply(metatrader_rows(), obvious(MT))


def test_an_incomplete_mapping_is_refused_with_the_names_of_what_is_missing():
    guess = confirm(obvious(["Instrument", "Qty", "Opened", "Closed"]))
    with pytest.raises(Unmappable) as refused:
        apply([{"Instrument": "AAPL"}], guess)
    for name in ("direction", "entry_price", "exit_price"):
        assert name in str(refused.value)


def test_the_submitter_naming_the_columns_is_confirmed_and_still_checked():
    guess = told({"symbol": "Symbol", "size": "Volume"}, MT)
    assert guess.confirmed and guess.source == ASKED
    with pytest.raises(Unmappable, match="no such column"):
        told({"symbol": "Nope"}, MT)


def test_a_correction_goes_through_the_same_gate_as_the_guess():
    guess = obvious(MT)
    with pytest.raises(Unmappable, match="no such column"):
        confirm(guess, {"entry_price": "Entry Price"}, headers=MT)


def test_a_correction_takes_the_column_over_rather_than_sharing_it():
    guess = obvious(MT)
    assert guess.columns["entry_price"] == "Price"
    fixed = confirm(guess, {"exit_price": "Price"}, headers=MT)
    assert fixed.columns["exit_price"] == "Price"
    assert "entry_price" not in fixed.columns
    assert "entry_price" in fixed.missing


# --- the values themselves -----------------------------------------------


def test_the_mapping_supplies_a_key_and_never_a_value():
    """Every value in the applied rows is the object that was in the file."""
    rows = metatrader_rows()
    applied = apply(rows, confirm(obvious(MT)))
    for source, mapped in zip(rows, applied):
        for value in mapped.values():
            assert any(value is held for held in source.values())


def test_a_column_present_in_the_header_but_missing_from_a_row_reads_as_empty():
    rows = [dict(row) for row in metatrader_rows()]
    del rows[1]["S / L"]
    applied = apply(rows, confirm(obvious(MT)))
    assert applied[1]["stop_price"] is None


# --- the whole path ------------------------------------------------------


def test_a_metatrader_export_becomes_a_record_the_engine_can_read():
    rows = metatrader_rows()
    guess = confirm(obvious(headers_of(rows)))
    record = read(apply(rows, guess), provenance=LIVE, variants_tried=40)
    assert len(record.trades) == 3
    assert record.stops == PER_TRADE
    assert record.trades[0].symbol == "EURUSD"
    assert record.trades[0].entry_price == pytest.approx(1.08420)
    assert record.trades[0].exit_at == dt.datetime(2025, 3, 12, 15, 45)
    assert record.trades[0].direction == "long"
    assert record.trades[1].direction == "short"


def test_a_file_the_lookup_half_knows_is_finished_by_a_confirmed_guess():
    """The intended path when the lookup falls short: ask about what is left,
    show the answer, apply only what was confirmed."""
    headers = ["Instrument", "Qty", "Opened", "Closed", "In", "Out", "Way"]
    rows = [{"Instrument": "ESZ5", "Qty": 2, "Opened": "2025-06-02 09:35",
             "Closed": "2025-06-02 11:05", "In": 5312.25, "Out": 5319.75,
             "Way": "long"}]
    half = obvious(headers)
    assert set(half.missing) == {"direction", "entry_price", "exit_price"}
    asked = question(headers, still_needed=half.missing)
    assert "5312.25" not in asked and "ESZ5" not in asked
    answered = read_answer(json.dumps({"direction": "Way", "entry_price": "In",
                                       "exit_price": "Out"}), headers)
    whole = confirm(Guess({**half.columns, **answered.columns}, GUESSED), headers=headers)
    record = read(apply(rows, whole), provenance=LIVE, variants_tried=12)
    assert record.trades[0].symbol == "ESZ5"
    assert record.trades[0].size == 2
    assert record.trades[0].exit_price == pytest.approx(5319.75)


# --- the real futures exports, header for header -------------------------
#
# Every header set below is the one the broker actually writes, recorded with
# its source in docs/broker-exports-futures.md. The point of testing against
# real headers rather than invented ones is that the invented ones always pass.

NINJATRADER = ["Trade number", "Instrument", "Account", "Strategy", "Market pos.",
               "Qty", "Entry price", "Exit price", "Entry time", "Exit time",
               "Entry name", "Exit name", "Profit", "Cum. net profit", "Commission",
               "MAE", "MFE", "ETD", "Bars"]

TRADOVATE_ORDERS = ["Contract", "B/S", "Fill Time", "Filled Qty", "Avg Fill Price",
                    "Status"]

IBKR_EXECUTIONS = ["ClientAccountID", "Symbol", "Trade Date", "Trade Time",
                   "Quantity", "Trade Price", "Buy/Sell", "IB Commission",
                   "Open/Close Indicator"]

TOPSTEPX = ["ContractName", "Side", "Size", "ExecutePrice", "FilledAt",
            "PositionDisposition"]


def test_camel_case_headers_normalise_even_with_no_separator_at_all():
    """ContractName and ExecutePrice carry no space, hyphen or underscore. Without
    splitting the case they normalise to one word and match nothing."""
    guess = obvious(TOPSTEPX)
    assert guess.columns["symbol"] == "ContractName"
    assert guess.columns["size"] == "Size"
    assert guess.columns["direction"] == "Side"


def test_the_ninjatrader_closed_position_export_is_read_whole():
    guess = obvious(NINJATRADER)
    assert guess.complete
    assert guess.columns["symbol"] == "Instrument"
    assert guess.columns["direction"] == "Market pos."
    assert guess.columns["size"] == "Qty"
    assert guess.columns["entry_at"] == "Entry time"
    assert guess.columns["exit_at"] == "Exit time"
    assert guess.columns["entry_price"] == "Entry price"
    assert guess.columns["exit_price"] == "Exit price"
    assert shape(NINJATRADER) == ROUND_TRIP


@pytest.mark.parametrize("headers,name", [
    (TRADOVATE_ORDERS, "Tradovate orders"),
    (IBKR_EXECUTIONS, "IBKR executions"),
    (TOPSTEPX, "TopstepX"),
])
def test_a_fill_level_export_is_named_as_such_and_not_half_read(headers, name):
    """A fill is not a trade. Pairing fills is a decision that moves the
    per-trade numbers, so an export of fills is identified and sent down the
    pairing path rather than read as closed positions with the exit missing."""
    assert shape(headers) == FILLS, name
    said = why_not_readable(shape(headers))
    assert "A fill is not a trade" in said
    assert "we will not make it silently" in said
    # p5d: it used to end "export the closed-position report instead", which
    # was true until p5e read these files and is a sentence about a product we
    # no longer have. A page may not send somebody away from a door that opens.
    assert "instead" not in said
    assert "It is read" in said and "first in, first out" in said


def test_a_single_fill_time_is_never_mapped_to_an_entry_or_an_exit():
    """The trap this avoids: `Fill Time` placed as entry_at would leave a record
    of positions that were opened and never closed, measured as if they had been."""
    for headers in (TRADOVATE_ORDERS, IBKR_EXECUTIONS, TOPSTEPX):
        guess = obvious(headers)
        for name in ("entry_at", "exit_at", "entry_price", "exit_price"):
            assert name not in guess.columns, (headers, name)


def test_a_file_with_neither_an_entry_pair_nor_a_fill_is_said_to_be_unreadable():
    assert shape(["Account", "Note", "Strategy"]) == UNREADABLE
    assert "nothing in it looks like a fill" in why_not_readable(UNREADABLE)


def test_the_ninjatrader_export_carries_the_commission_the_broker_charged():
    """The best thing in that export: the broker's own charge, per trade, in the
    file. The cost model needs that figure and otherwise has to be told it."""
    guess = obvious(NINJATRADER)
    assert guess.columns["commission"] == "Commission"
    assert "Commission" not in guess.unused(NINJATRADER)


def test_the_ibkr_commission_column_is_recognised_too():
    assert obvious(IBKR_EXECUTIONS).columns["commission"] == "IB Commission"


def test_a_bare_fees_column_is_not_taken_for_a_commission():
    """It could be the exchange's fee, which the model charges separately.
    Charging the wrong one twice is worse than asking the submitter."""
    assert "commission" not in obvious(["Symbol", "Fees", "Qty"]).columns
