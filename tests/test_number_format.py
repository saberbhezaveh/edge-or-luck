"""A comma, a dollar sign, a total line, and a file that is not commas at all.

Task `p5l`, the rest of what the `p5k` probe found. One of them was the third
silent wrong number of the same family, and the worst of the three:

    float(str(value).replace(",", "").replace("$", ""))

That is how `engine.record._number` read every cell, so `40,5` out of any file
written the European way came back as **405**, and `40,51` as **4051**. A
hundredfold error in a price, through the reader every path uses -- the page,
the server, the real-record study -- with nothing said anywhere.

The others: `$40.51` and a total line at the foot of a statement were refused
with the text of a Python exception, a line above the header row was refused
with a sentence that was not true, and a file separated by semicolons -- which
is what a spreadsheet exports in every country that writes 40,5 -- looked like
a one-column file.
"""
import json
from pathlib import Path

import pytest

from engine.browser import (delimiter, look_at_csv, rows_from_csv,
                            sheet_from_mapping)
from engine.numbers import (AMBIGUOUS, COMMA, DOT, EITHER, NONE, WRITTEN_AS,
                            as_number, possible, separator_in)
from engine.record import LIVE, Unusable, read, settled_separator

COLUMNS = ("symbol", "entry_at", "exit_at", "direction", "entry_price",
           "exit_price", "size")
MAPPING = {name: name for name in COLUMNS}


def row(price="40.51", exit="40.95", size="100"):
    return {"symbol": "NOTREAL", "entry_at": "2026-03-02 10:05",
            "exit_at": "2026-03-02 11:16", "direction": "long",
            "entry_price": price, "exit_price": exit, "size": size}


def csv_of(*rows, sep=","):
    """A file, with any cell holding the separator quoted as a file must.

    A comma inside an unquoted cell of a comma-separated file is a column
    boundary, not a decimal point -- and the reader now says so, which is why
    this helper has to be right about it.
    """
    def cell(value):
        text = str(value)
        return '"{}"'.format(text) if sep in text else text

    lines = [sep.join(COLUMNS)]
    for one in rows:
        lines.append(sep.join(cell(one[name]) for name in COLUMNS))
    return "\n".join(lines) + "\n"


# --- the hazard, demonstrated -------------------------------------------


def test_a_comma_is_two_different_numbers():
    """`1,000` is a thousand under one reading and one under the other."""
    assert as_number("1,000", DOT) == 1000.0
    assert as_number("1,000", COMMA) == 1.0


def test_a_reader_told_dot_cannot_quietly_turn_a_decimal_comma_into_a_number():
    """The bug. `40,5` is forty and a half, and deleting the comma made it
    405 -- a hundredfold error, in silence."""
    with pytest.raises(ValueError):
        as_number("40,5", DOT)
    assert as_number("40,5", COMMA) == 40.5


def test_money_and_accounting_brackets_are_read_rather_than_refused():
    assert as_number("$40.51", DOT) == 40.51
    assert as_number("(40.51)", DOT) == -40.51
    assert as_number("-1,234,567.25", DOT) == -1234567.25
    assert as_number("1.000,50", COMMA) == 1000.5
    assert as_number("$1,000.50", DOT) == 1000.5


# --- what one cell allows, and what the file settles --------------------


@pytest.mark.parametrize("cell,allows", [
    ("40.51", {DOT}),                 # no grouping puts two digits in a group
    ("5312.25", {DOT}),
    ("1,234,567", {DOT}),             # two commas are grouping
    ("1.000,50", {COMMA}),            # both appear: the last one is the point
    ("1,000.50", {DOT}),
    ("0,100", {COMMA}),               # grouping never follows a lone zero
    ("1,000", {DOT, COMMA}),          # genuinely either
    ("100", {DOT, COMMA}),            # no separator, no evidence
    ("", {DOT, COMMA}),
])
def test_what_a_single_cell_allows(cell, allows):
    assert set(possible(cell)) == allows


def test_one_cell_can_settle_the_whole_file():
    assert separator_in(["1,000", "40.51"]) == (DOT, "40.51")
    assert separator_in(["1,000", "0,100"]) == (COMMA, "0,100")


def test_a_file_with_no_evidence_is_not_guessed_at():
    assert separator_in(["1,000", "2,000"]) == (EITHER, None)


def test_a_file_that_rules_out_both_readings_names_both_cells():
    """Both, because a submitter looking for the inconsistency needs both.
    Saxo Bank's own export does this inside ONE column (`p5n`)."""
    which, evidence = separator_in(["1,234,567", "40,5"])
    assert which == NONE
    assert evidence == ("1,234,567", "40,5")


def test_a_file_of_plain_numbers_asks_nothing_and_says_nothing():
    assert settled_separator(["100", "40"]) == (DOT, None, None)


# --- the reader ---------------------------------------------------------


def test_a_european_file_is_read_as_written_and_says_how():
    record = read([row("40,5", "40,95"), row("41,1", "41,6")], LIVE, 1)
    assert record.trades[0].entry_price == 40.5
    assert record.trades[0].exit_price == 40.95
    said = " ".join(str(record.notes[0]).split())
    assert "read as 1.000,50" in said
    assert "40,5" in said


def test_a_file_that_does_not_settle_it_is_refused_and_told_why():
    with pytest.raises(Unusable) as refused:
        read([row("1,000", "2,000")], LIVE, 1)
    assert str(refused.value.problems[0]) == AMBIGUOUS


def test_the_submitter_can_settle_what_the_file_cannot():
    record = read([row("1,000", "2,000")], LIVE, 1, number_format=COMMA)
    assert record.trades[0].entry_price == 1.0
    said = " ".join(str(record.notes[0]).split())
    assert "Nothing in the file settles which" in said


def test_a_file_that_contradicts_itself_about_its_numbers_is_refused():
    with pytest.raises(Unusable) as refused:
        read([row("1,234,567", "40,5")], LIVE, 1)
    assert "cannot all be written the same way" in str(refused.value.problems[0])


# --- rows that are not trades -------------------------------------------


def test_a_total_line_is_named_and_is_never_dropped_quietly():
    """It used to reach the number reader and come back as `could not convert
    string to float`. And the alternative -- skipping it -- is not available
    either: the trade count sets the bar this record is measured against, so a
    row this report ignored is a row its submitter has to know about."""
    text = csv_of(row(), row()) + "Total,,,,,,200\n"
    answer = json.loads(sheet_from_mapping(text, MAPPING, 1,
                                           market="us_equity", spread_cents=1.0))
    assert answer["ok"] is False
    said = " ".join(answer["refused"][0].split())
    assert "row 3" in said
    assert "no times and no prices" in said
    assert "delete that line and send the file again" in said
    assert "float" not in said


def test_a_label_only_row_is_the_same_answer():
    text = csv_of(row()) + "Total\n"
    answer = json.loads(sheet_from_mapping(text, MAPPING, 1,
                                           market="us_equity", spread_cents=1.0))
    assert answer["ok"] is False
    assert "not a trade" in answer["refused"][0]


def test_a_clean_file_still_passes_through_untouched():
    answer = json.loads(sheet_from_mapping(csv_of(row(), row()), MAPPING, 1,
                                           market="us_equity", spread_cents=1.0))
    assert answer["ok"] is True


# --- a line above the header row ----------------------------------------


def test_a_line_above_the_header_is_named_for_what_it_is():
    """It was refused with `nothing in it looks like a fill`, which was not
    why -- and every row's extra cells were being dropped in silence to get
    there."""
    text = "Account 12345\n" + csv_of(row())
    looked = json.loads(look_at_csv(text))
    assert looked["ok"] is False
    said = " ".join(looked["refused"][0].split())
    assert "first line of this file has 1 column" in said
    assert "Delete whatever is above the row of column names" in said


def test_every_way_in_refuses_a_file_with_something_above_its_header():
    text = "Account 12345\n" + csv_of(row())
    assert json.loads(sheet_from_mapping(text, MAPPING, 1))["ok"] is False
    with pytest.raises(Unusable):
        rows_from_csv(text)


# --- what separates the columns -----------------------------------------


def test_the_separator_is_read_off_the_file_and_the_comma_wins_a_tie():
    assert delimiter("a,b,c\n1,2,3\n") == ","
    assert delimiter("a;b;c\n1;2;3\n") == ";"
    assert delimiter("a\tb\tc\n") == "\t"
    assert delimiter("a|b|c\n") == "|"
    assert delimiter("onecolumn\nvalue\n") == ","


def test_a_semicolon_file_written_the_european_way_goes_all_the_way_through():
    """The combination a European export actually is: semicolons between the
    columns and commas inside the numbers. Read as commas, it was a
    one-column file and the sheet said something untrue about why."""
    text = csv_of(row("40,5", "40,95"), row("41,1", "41,6"), sep=";")
    looked = json.loads(look_at_csv(text))
    assert looked["ok"] is True
    assert looked["rows"] == 2
    answer = json.loads(sheet_from_mapping(text, MAPPING, 1,
                                           market="us_equity", spread_cents=1.0))
    assert answer["ok"] is True
    assert "read as 1.000,50" in " ".join(answer["sheet"].split())


# --- the page -----------------------------------------------------------


def test_the_page_is_asked_to_ask_only_when_the_file_cannot_answer():
    cannot = json.loads(look_at_csv(csv_of(row("1,000", "2,000"))))
    assert cannot["ask_number_format"] is True
    assert AMBIGUOUS in cannot["says"]

    can = json.loads(look_at_csv(csv_of(row("40,5", "40,95"))))
    assert can["ask_number_format"] is False
    assert any("read as 1.000,50" in " ".join(one.split()) for one in can["says"])

    plain = json.loads(look_at_csv(csv_of(row())))
    assert plain["ask_number_format"] is False
    assert plain["says"] == []


def test_an_answer_from_the_page_reaches_the_reader():
    text = csv_of(row("1,000", "2,000"))
    without = json.loads(sheet_from_mapping(text, MAPPING, 1, market="us_equity",
                                            spread_cents=1.0))
    assert without["ok"] is False
    answered = json.loads(sheet_from_mapping(text, MAPPING, 1, market="us_equity",
                                             spread_cents=1.0,
                                             number_format=COMMA))
    assert answered["ok"] is True


def test_the_page_carries_the_question_and_takes_its_words_from_the_engine():
    page = (Path(__file__).resolve().parents[1] / "web" / "inspect.html").read_text(
        encoding="utf-8")
    assert 'id="number_format"' in page
    assert "ask_number_format" in page
    assert "from engine.numbers import WRITTEN_AS" in page
    for written in WRITTEN_AS.values():
        assert written not in page
