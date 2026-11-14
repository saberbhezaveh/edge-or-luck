"""What twenty-nine real export files did to the reader. Task `p5n`.

`p5i` -- a stranger with their own file -- cannot happen: there is no stranger.
So the files came from somewhere that needs nobody: the sample exports that
`dickwolff/Export-To-Ghostfolio` keeps in its repository, one per broker or
exchange, twenty-nine of them. They are real files in real formats, which is
exactly what `docs/broker-headers-survey.md` said it did not have ("not one of
them is a file somebody exported").

THE FILES ARE NOT IN THIS REPOSITORY. Somebody else's files are read and not
redistributed, the same rule the third-party papers are under. What is here is
the header line of each one, with the shape its values had, and our own
invented values underneath -- enough to pin what the reader does with that
shape, and nothing of theirs.

    source: https://github.com/dickwolff/Export-To-Ghostfolio/tree/main/samples

The measurement, run 14 November 2026 and written up in
`docs/real-exports-survey.md`: **none of the twenty-nine produced a sheet.**
"""
import json

import pytest

from engine.browser import look_at_csv
from engine.mapping import looks_like_prose, nothing_we_know, repeated
from engine.numbers import contradictory, separator_in


# --- a blank header is not a name ---------------------------------------


def test_two_blank_headers_are_not_the_same_name_twice():
    """DEGIRO's export has blank header cells carrying the currency of the
    amount beside it; Directa's has an account line padded with commas. Both
    were refused with a sentence that named nothing at all:

        This file uses the same column name more than once: .
    """
    assert repeated(("Datum", "Tijd", "Mutatie", "", "Saldo", "")) == ()
    # And a real repeat is still caught.
    assert repeated(("Type", "Cur.", "Sell", "Cur.")) == ("cur",)


def test_a_file_with_blank_headers_gets_a_sentence_about_its_columns():
    degiro = ('Datum,Tijd,Product,ISIN,Omschrijving,FX,Mutatie,,Saldo,,Order Id\n'
              '19-12-2022,18:33,,,"Overboeking",,,EUR,"1,35",,\n')
    answer = json.loads(look_at_csv(degiro))
    assert answer["ok"] is False
    said = " ".join(answer["refused"][0].split())
    assert "the same column name more than once" not in said
    assert "could not read this file as a record of trades" in said


# --- the sentence that told nobody anything -----------------------------


def test_the_refusal_names_what_was_wanted_and_what_was_recognised():
    """Twenty of the twenty-nine got the old sentence, which said neither."""
    said = " ".join(nothing_we_know(("Date", "Action", "Symbol", "Quantity")).split())
    assert "As closed positions, one row a trade we found" in said
    assert "As single fills, one row an execution we found" in said
    assert "the price it filled at" in said        # what a fill still needs
    assert "This file's columns are: Date, Action, Symbol, Quantity" in said
    assert "point at it yourself" in said
    assert "no fault of the file" in said


def test_the_refusal_says_plainly_when_nothing_at_all_was_recognised():
    said = " ".join(nothing_we_know(("Account", "Note", "Strategy")).split())
    assert "none of those is in this file" in said


def test_a_first_line_that_reads_like_a_title_is_pointed_at():
    """Directa's: `Conto : CONTO COGNOME NOME` padded with commas to the width
    of the table, so the width check in `engine.browser` cannot see it."""
    assert looks_like_prose(("Conto : CONTO COGNOME NOME", "", "", "", ""))
    assert not looks_like_prose(("Date", "Action", "Symbol"))
    assert not looks_like_prose(("Date", ""))
    said = nothing_we_know(("Conto : CONTO COGNOME NOME",),
                           raw=("Conto : CONTO COGNOME NOME", "", "", ""))
    assert "does not look like a row of column names" in " ".join(said.split())


# --- one column, two conventions ----------------------------------------


def test_one_column_holding_both_conventions_is_refused_and_names_both_cells():
    """Saxo Bank's sample has `-2379,35` on a trade and `1.83` on a dividend,
    in the same Amount column. One of those is only a number if the comma is
    the decimal point; the other only if the dot is."""
    which, evidence = separator_in(["-0,64", "-2379,35", "1.83"])
    assert which == "none"
    assert evidence == ("-0,64", "1.83")
    said = " ".join(contradictory(evidence).split())
    assert "-0,64 and 1.83 rule out both readings" in said
    assert "send them separately" in said


# --- the shapes the real files had --------------------------------------
#
# Header lines copied from the sample exports named in each test; every value
# underneath is invented. None of these produced a sheet, and the reason is
# recorded in each name.


@pytest.mark.parametrize("who,header,row,missing", [
    # Interactive Brokers' flex trades: no symbol column at all (the instrument
    # is an ISIN), and a date with no time.
    ("ibkr-trades",
     '"Buy/Sell","TradeDate","ISIN","Quantity","TradePrice","IBCommission"',
     '"BUY","20230522","XX0000000000","7","282.7","-5"',
     # Read since `p5o` apart from the symbol: its instrument is an ISIN.
     ("symbol",)),
    # Schwab: the transactions file. Everything but the time of day.
    ("schwab",
     "Date,Action,Symbol,Description,Quantity,Price,Fees & Comm,Amount",
     "11/01/2023,Buy,NOTREAL,NOT A REAL CO,2,$420.10,,-$840.20",
     ()),
    # An order book: a side, a price, a volume, a status -- and the time is in
    # a column called `Last Trade Time`, which we do not know.
    ("investimental",
     "Order ID,Side,Symbol,Price,Volume,Fee,Status,Last Trade Time",
     "6750,Buy,NOTREAL,24.655,20,3.27,Active,2024-03-05 10:15:40",
     ("at",)),
])
def test_what_each_real_shape_was_missing(who, header, row, missing):
    answer = json.loads(look_at_csv(header + "\n" + row + "\n"))
    assert answer["ok"] is True, (who, answer)
    assert answer["kind"] == "fills", who
    assert tuple(answer["missing"]) == missing, (who, answer["columns"])


def test_the_time_of_day_was_the_wall_and_is_now_read_and_disclosed():
    """The finding this survey was for, and what was done about it.

    Of the four real exports the reader got as far as naming, EVERY one was
    stopped by the time of day. `p5o` faced that the way the pairing rule was
    faced -- the file's own row order, pre-registered, disclosed on the sheet,
    and measured against the reverse -- so the same file is now read, and says
    whose assumption the order is.
    """
    from engine.pairing import NO_CLOCK

    schwab = json.loads(look_at_csv(
        "Date,Action,Symbol,Quantity,Price\n"
        "11/01/2023,Buy,NOTREAL,2,$420.10\n"))
    assert schwab["missing"] == []
    assert NO_CLOCK in schwab["says"]
    assert "nobody was asked" in " ".join(NO_CLOCK.split())
