"""The date formats real exports use, and the two that are refused. Task `p5p`.

`docs/real-exports-survey.md` listed five formats found in the twenty-nine real
files and supported by nothing: `19-12-2022` (DEGIRO), `18.01.2025`
(CoinTracking) and `12.04.2024` (XTB); `20230522` (Interactive Brokers' flex);
`02-Apr-2025` (Saxo); `May 5, 2020, 10:10:57 PM` (Revolut); and `23/12/24`
(InvestEngine). Plus two stamps that carried a UTC offset.

Three of those carry exactly the ambiguity `engine/dates.py` was built for --
a dash and a dot are no less ambiguous than a slash -- so they go through the
same machinery rather than into the format list, which would have been the same
silent wrong day with a dash. The unambiguous ones are read. The two-digit year
is refused by name, because it has THREE readings and one of them is in another
year. The offset is dropped and said so.
"""
import datetime as dt

import pytest

from engine.dates import (AMBIGUOUS, DAY_FIRST, MONTH_FIRST, about_the_offset,
                          no_year, offset_in, order_in, slashed,
                          two_digit_year, without_offset)
from engine.record import LIVE, Unusable, _moment, read


def at(cell, order=DAY_FIRST):
    problems = []
    got = _moment(cell, "the time", 1, problems, order)
    return got, problems


def rows(first, second=None):
    return [{"symbol": "NOTREAL", "entry_at": first,
             "exit_at": second if second is not None else first,
             "direction": "long", "entry_price": 1.5, "exit_price": 1.6,
             "size": 1}]


# --- the unambiguous ones are read --------------------------------------


@pytest.mark.parametrize("cell,when", [
    # Interactive Brokers' flex trades.
    ("20230522", dt.datetime(2023, 5, 22)),
    # Saxo Bank.
    ("02-Apr-2025", dt.datetime(2025, 4, 2)),
    ("02-Apr-2025 09:30:00", dt.datetime(2025, 4, 2, 9, 30)),
    # Revolut, with a twelve-hour clock.
    ("May 5, 2020, 10:10:57 PM", dt.datetime(2020, 5, 5, 22, 10, 57)),
    # And what already worked, unchanged.
    ("2024-03-05 10:15:40", dt.datetime(2024, 3, 5, 10, 15, 40)),
])
def test_a_format_with_no_second_reading_is_read(cell, when):
    got, problems = at(cell)
    assert problems == []
    assert got == when


def test_a_month_name_is_not_a_day():
    """`02-Apr-2025` is one date in every convention, so it needs no asking."""
    assert slashed(["02-Apr-2025"]) is False
    assert at("02-Apr-2025")[0].month == 4


# --- a dash and a dot are as ambiguous as a slash -----------------------


@pytest.mark.parametrize("cell", ["19-12-2022", "18.01.2025", "05/06/2022"])
def test_two_numbers_and_a_year_are_ambiguous_whatever_separates_them(cell):
    assert slashed([cell]) is True


def test_the_same_evidence_settles_a_dash_as_settles_a_slash():
    assert order_in(["19-12-2022"]) == (DAY_FIRST, "19-12-2022")
    assert order_in(["12.19.2022"]) == (MONTH_FIRST, "12.19.2022")
    assert order_in(["05-06-2022"]) == ("either", None)


def test_a_dotted_date_is_read_the_way_the_file_settles_it():
    record = read(rows("18.01.2025 15:18:55", "18.01.2025 16:00:00"), LIVE, 1)
    assert record.trades[0].entry_at == dt.datetime(2025, 1, 18, 15, 18, 55)


def test_a_dashed_file_that_settles_nothing_is_refused_like_a_slashed_one():
    """The point of putting them through one machinery: adding `%d-%m-%Y` to
    the format list on its own would have read this file day-first in silence,
    which is the bug `p5k` existed to end."""
    with pytest.raises(Unusable) as refused:
        read(rows("05-06-2022 10:00", "05-06-2022 11:00"), LIVE, 1)
    assert str(refused.value.problems[0]) == AMBIGUOUS


def test_the_question_does_not_claim_the_dates_have_slashes_in_them():
    flat = " ".join(AMBIGUOUS.split())
    assert "two numbers and a year" in flat
    assert "03-02-2026" in flat and "03.02.2026" in flat


# --- a two-digit year has three readings and is refused -----------------


def test_a_two_digit_year_is_not_evidence_and_is_not_read():
    assert two_digit_year(["23/12/24 15:18:12"]) == "23/12/24 15:18:12"
    assert order_in(["23/12/24"]) == ("either", None)
    assert slashed(["23/12/24"]) is False


def test_the_refusal_says_why_and_what_to_do():
    said = " ".join(no_year("23/12/24").split())
    assert "two-digit year" in said
    assert "not even in the same year" in said
    assert "four-digit years" in said


def test_a_file_of_two_digit_years_is_refused_by_name():
    with pytest.raises(Unusable) as refused:
        read(rows("23/12/24 10:00", "23/12/24 11:00"), LIVE, 1)
    assert "two-digit year" in str(refused.value.problems[0])


# --- an offset is dropped, and said so ----------------------------------


@pytest.mark.parametrize("cell,when", [
    ("2024-04-18T18:09:12Z", dt.datetime(2024, 4, 18, 18, 9, 12)),
    ("2023-06-02 16:06:47-04:00", dt.datetime(2023, 6, 2, 16, 6, 47)),
    ("2023-06-02 16:06:47+0530", dt.datetime(2023, 6, 2, 16, 6, 47)),
])
def test_a_stamp_with_an_offset_keeps_its_clock_and_loses_the_offset(cell, when):
    got, problems = at(cell)
    assert problems == []
    assert got == when
    assert got.tzinfo is None


def test_the_offset_is_taken_off_by_us_and_not_by_the_standard_library():
    """`fromisoformat` learned `Z` in Python 3.11. The check runs on 3.10, the
    Mac runs 3.13 and the browser runs Pyodide 3.14, so leaving it to the
    library means the engine reading a file differently depending on where it
    runs. It is stripped here instead, which is the same everywhere."""
    assert without_offset("2024-04-18 18:09:12Z") == "2024-04-18 18:09:12"
    assert without_offset("2024-04-18 18:09:12.259Z") == "2024-04-18 18:09:12.259"
    assert without_offset("2024-04-18 18:09:12-04:00") == "2024-04-18 18:09:12"


def test_a_year_is_not_an_offset():
    """The bug in the first version of this: `[+-]\\d{2}:?\\d{2}$` matched the
    `-2025` of `02-Apr-2025` and left `02-Apr`. An offset follows a clock."""
    assert without_offset("02-Apr-2025") == "02-Apr-2025"
    assert without_offset("19-12-2022") == "19-12-2022"
    assert offset_in(["02-Apr-2025"]) is None


def test_the_record_says_the_offset_was_dropped_and_why():
    record = read(rows("2024-04-18T10:00:00-04:00", "2024-04-18T11:00:00-04:00"),
                  LIVE, 1)
    said = " ".join(" ".join(str(one) for one in record.notes).split())
    assert "carry a UTC offset" in said
    assert "reads a file's clock as the file's own" in said
    # And the day boundary clause is the reason this is not a loss.
    assert "three different hours" in said


def test_a_file_with_no_offset_says_nothing_about_offsets():
    record = read(rows("2024-04-18 10:00:00", "2024-04-18 11:00:00"), LIVE, 1)
    assert not any("offset" in str(one) for one in record.notes)


def test_what_an_offset_sentence_says():
    said = " ".join(about_the_offset("2023-06-02 16:06:47-04:00").split())
    assert "-04:00" in said
