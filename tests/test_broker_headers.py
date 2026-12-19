"""Real exports, and what the column lookup does with them. Task `p5j`.

`p5h` put an example record on the page, and `p5g` then measured a stranger
getting a sheet from it. Neither says anything about the hardest step in the
product: a file we have never seen, with a broker's own column names. The
example's headers are ours, so of course we recognise them.

`analysis/mapping_survey.py` holds header sets from five real exports, each
with its source, and this pins what the lookup does with every one of them. The
numbers in these tests are a MEASUREMENT: when one of them changes, something
about a real file changed with it, and the survey has to be re-run and the
change argued rather than the assertion edited.
"""
import json

import pytest

from analysis.mapping_survey import (IBKR_CONFIRM, IBKR_FLEX, MT4_RENAMED,
                                     MT4_REPORT, MT4_TAB, SCHWAB, SURVEYED,
                                     looked_at)
from engine.browser import (header_row, look_at_csv, rows_from_csv,
                            sheet_from_fills, sheet_from_mapping)
from engine.mapping import (FILLS, ROUND_TRIP, UNREADABLE,
                            obvious, repeated, shape, two_of_a_name)
from engine.pairing import NO_CLOCK
from engine.record import Unusable


# --- the measurement, pinned --------------------------------------------


@pytest.mark.parametrize("export,kind,missing", [
    (IBKR_FLEX, FILLS, ()),
    (IBKR_CONFIRM, FILLS, ()),
    # Both MetaTrader files use one name twice, so neither has a knowable
    # shape; the product refuses them earlier and asks for a rename.
    (MT4_REPORT, UNREADABLE, ("exit_price",)),
    (MT4_TAB, UNREADABLE, ("entry_at", "exit_at", "exit_price")),
    # A real fill export, correctly recognised as one, and stopped by the one
    # thing it genuinely does not carry.
    # Read since `p5o`: a date with no clock is ordered by the rows, said so
    # on the sheet, and checked against the reverse.
    (SCHWAB, FILLS, ()),
])
def test_what_the_lookup_makes_of_each_sourced_export(export, kind, missing):
    answer = looked_at(export)
    assert answer["shape"] == kind, answer["columns"]
    assert tuple(answer["missing"]) == missing, answer["columns"]


def test_three_of_five_sourced_exports_are_read_with_no_help_at_all():
    """The headline number, and it is not a good one.

    Before `p5j` it was one of five, and `p5j` made it two. `p5o` made it
    three by reading a date with no clock. It is written down because a survey
    whose result lives only in a commit message is a survey that gets quietly
    contradicted later.
    """
    read = [export for export in SURVEYED if not looked_at(export)["missing"]]
    assert len(read) == 3, [export.who for export in read]


def test_no_sourced_export_is_mapped_to_a_column_the_source_contradicts():
    """A refusal is survivable; a wrong column is not.

    Every export in the survey records what its own source says each of our
    columns is. The lookup is allowed to find nothing. It is not allowed to
    find the wrong thing.
    """
    for export in SURVEYED + (MT4_RENAMED,):
        assert looked_at(export)["wrong"] == {}, export.who


def test_doing_what_the_refusal_asks_is_enough():
    """MetaTrader is the platform most retail traders have used, and its
    statement is refused only for the repeated name. One rename, which the
    refusal names, and the whole file is read -- symbol, both times, both
    prices, the size, the direction and the stop."""
    answer = looked_at(MT4_RENAMED)
    assert answer["shape"] == ROUND_TRIP
    assert answer["missing"] == ()
    assert answer["columns"]["stop_price"] == "S/L"


# --- one name, two columns ----------------------------------------------


def two_prices():
    """A closed-position file of the shape MetaTrader writes."""
    return ("Item,Open Time,Close Time,Type,Price,Price,Size\n"
            "NOTREAL,2026-03-02 10:05,2026-03-02 11:16,Buy,40.51,40.95,100\n")


def test_a_reader_keeps_the_last_column_of_a_repeated_name():
    """The hazard itself, demonstrated rather than asserted about.

    This is why the guard exists: read under their names, the two Price columns
    become one, and the value that survives is the SECOND -- the closing price.
    A mapping pointing our entry price at it would have been reading the exit
    and calling it the entry.
    """
    from engine.browser import cells_from_csv
    row = cells_from_csv(two_prices())[0]
    assert row["Price"] == "40.95"


def test_a_file_with_two_columns_of_one_name_is_refused_not_read():
    answer = json.loads(look_at_csv(two_prices()))
    assert answer["ok"] is False
    said = " ".join(answer["refused"][0].split())
    assert "Price" in said
    assert "Rename one of each pair" in said


def test_the_refusal_says_the_thing_to_do_and_names_every_repeat():
    said = two_of_a_name(("Order", "Time", "Price", "Time", "Price"))
    flat = " ".join(said.split())
    assert "Time" in flat and "Price" in flat
    assert "guessing at a price" in flat
    assert "Open Price" in flat and "Close Price" in flat


def test_every_way_in_refuses_it_and_not_only_the_mapped_one():
    text = two_prices()
    columns = {"symbol": "Item", "entry_at": "Open Time", "exit_at": "Close Time",
               "direction": "Type", "entry_price": "Price", "exit_price": "Price",
               "size": "Size"}
    assert json.loads(sheet_from_mapping(text, columns, 1))["ok"] is False
    assert json.loads(sheet_from_fills(text, columns, 1))["ok"] is False
    with pytest.raises(Unusable):
        rows_from_csv("symbol,entry_price,entry_price\nNOTREAL,40.51,40.95\n")


def test_the_repeat_is_found_on_the_header_line_and_not_after_the_read():
    """Where the check has to live. Once rows exist the duplicate is gone."""
    assert header_row(two_prices())[4:6] == ("Price", "Price")
    assert repeated(header_row(two_prices())) == ("price",)


def test_a_shape_is_not_guessed_for_a_file_whose_names_repeat():
    assert shape(MT4_TAB.headers) == UNREADABLE
    assert obvious(MT4_TAB.headers).columns  # the lookup itself still answers


# --- a date, and no time of day -----------------------------------------


def schwab_like():
    """Schwab's Transactions columns, with values of our own invention."""
    return ("Date,Action,Symbol,Description,Quantity,Price,Fees & Comm,Amount\n"
            "03/02/2026,Buy,NOTREAL,NOT A REAL COMPANY,100,40.51,0.00,-4051.00\n"
            "03/02/2026,Sell,NOTREAL,NOT A REAL COMPANY,100,40.95,0.00,4095.00\n")


def test_a_fill_export_with_a_date_and_no_time_is_read_and_says_how():
    """`p5j` measured this file as refused for want of a time; `p5k` gave it
    a sentence instead of a shrug; `p5o` reads it. What is asserted here is
    the current answer -- and that it is still DISCLOSED rather than quiet."""
    answer = json.loads(look_at_csv(schwab_like()))
    assert answer["ok"] is True
    assert answer["kind"] == FILLS
    assert answer["missing"] == []
    assert NO_CLOCK in answer["says"]


def test_the_sentence_says_whose_assumption_the_row_order_is():
    flat = " ".join(NO_CLOCK.split())
    assert "no time of day" in flat
    assert "the order of the rows in the file was used" in flat
    # And that it is ours, not theirs.
    assert "nobody was asked" in flat


def test_a_round_trip_file_says_nothing_of_the_kind():
    good = ("symbol,entry_at,exit_at,direction,entry_price,exit_price,size\n"
            "NOTREAL,2026-03-02 10:05,2026-03-02 11:16,long,40.51,40.95,100\n")
    answer = json.loads(look_at_csv(good))
    assert answer["kind"] == ROUND_TRIP
    assert answer["says"] == []


# --- the page shows what the engine said --------------------------------


def test_the_page_renders_the_sentences_the_engine_put_on_the_file():
    from pathlib import Path
    page = (Path(__file__).resolve().parents[1] / "web" / "inspect.html").read_text(
        encoding="utf-8")
    assert 'id="said"' in page
    assert "looked.says" in page
