"""Which way round a slashed date is, and the wrong number it used to be.

Task `p5k`. Found by probing the reader with the awkward files `p5j` said were
coming, not by reading it: `_TIME_FORMATS` held BOTH slashed orders, day first,
and took whichever parsed. So `03/02/2026` out of a US broker's export -- 2
March -- was read as 3 February, every time, silently.

It is not cosmetic. The day is what the clustered error groups by, so moving a
record's trades into other months moves the one quantity `G2` is about, and
nothing on the sheet said a word about having made a choice at all.
"""
import datetime as dt
import json
from pathlib import Path

import pytest

from engine.browser import look_at_csv, sheet_from_fills, sheet_from_mapping
from engine.dates import (AMBIGUOUS, BOTH, DAY_FIRST, EITHER, FORMATS,
                          MONTH_FIRST, READ_AS, order_in, slashed)
from engine.record import LIVE, Unusable, _moment, read, settled_order

COLUMNS = ("symbol", "entry_at", "exit_at", "direction", "entry_price",
           "exit_price", "size")


def row(entry="2026-03-02 10:05", exit="2026-03-02 11:16", **rest):
    one = {"symbol": "NOTREAL", "entry_at": entry, "exit_at": exit,
           "direction": "long", "entry_price": 40.51, "exit_price": 40.95,
           "size": 100}
    one.update(rest)
    return one


def csv_of(*pairs):
    lines = [",".join(COLUMNS)]
    for entry, exit in pairs:
        lines.append("NOTREAL,{},{},long,40.51,40.95,100".format(entry, exit))
    return "\n".join(lines) + "\n"


MAPPING = {name: name for name in COLUMNS}


# --- the hazard, demonstrated -------------------------------------------


def test_one_cell_is_two_different_days_depending_on_the_order():
    """The whole of the bug in two lines. 03/02/2026 is not one date."""
    problems = []
    day = _moment("03/02/2026 10:05", "the entry time", 1, problems, DAY_FIRST)
    month = _moment("03/02/2026 10:05", "the entry time", 1, problems, MONTH_FIRST)
    assert problems == []
    # Day first: the third of February. Month first: the second of March.
    assert day == dt.datetime(2026, 2, 3, 10, 5)
    assert month == dt.datetime(2026, 3, 2, 10, 5)
    assert day.month != month.month


# --- reading the order off the file -------------------------------------


def test_a_day_above_twelve_settles_the_whole_file():
    order, evidence = order_in(["03/02/2026", "13/03/2026"])
    assert order == DAY_FIRST
    assert evidence == "13/03/2026"


def test_a_month_above_twelve_settles_it_the_other_way():
    order, evidence = order_in(["03/02/2026", "03/13/2026"])
    assert order == MONTH_FIRST
    assert evidence == "03/13/2026"


def test_a_file_in_which_nothing_settles_it_says_so():
    assert order_in(["03/02/2026", "04/05/2026"]) == (EITHER, None)


def test_a_file_that_cannot_be_in_one_order_is_named_as_such():
    order, evidence = order_in(["13/03/2026", "03/13/2026"])
    assert order == BOTH
    assert evidence == ("13/03/2026", "03/13/2026")


def test_a_broken_cell_is_not_evidence_of_anything():
    """`13/40/2025` is not a date in either order. Reading it as evidence of
    BOTH turned one broken cell into a lecture about conventions -- and, worse,
    stopped the reader before it had collected the file's other problems."""
    assert order_in(["13/40/2025"]) == (EITHER, None)
    assert slashed(["13/40/2025"]) is False
    assert slashed(["13/03/2025"]) is True


def test_an_iso_date_is_no_question_at_all():
    assert slashed(["2026-03-02 10:05"]) is False
    assert settled_order(["2026-03-02 10:05"]) == (EITHER, None, None)


# --- what the reader does with it ---------------------------------------


def test_a_file_that_does_not_settle_the_order_is_refused_and_told_why():
    with pytest.raises(Unusable) as refused:
        read([row("03/02/2026 10:05", "03/02/2026 11:16")], LIVE, 1)
    assert str(refused.value.problems[0]) == AMBIGUOUS


def test_a_file_that_settles_it_is_read_that_way_and_says_which():
    record = read([row("03/02/2026 10:05", "03/02/2026 11:16"),
                   row("13/03/2026 10:05", "13/03/2026 11:16")], LIVE, 1)
    assert record.trades[0].entry_at == dt.datetime(2026, 2, 3, 10, 5)
    said = " ".join(str(record.notes[0]).split())
    assert "read as day/month/year" in said
    # The evidence is in the sentence, so the reading can be checked rather
    # than believed.
    assert "13/03/2026" in said


def test_the_submitter_can_settle_what_the_file_cannot():
    record = read([row("03/02/2026 10:05", "03/02/2026 11:16")], LIVE, 1,
                  date_order=MONTH_FIRST)
    assert record.trades[0].entry_at == dt.datetime(2026, 3, 2, 10, 5)
    said = " ".join(str(record.notes[0]).split())
    assert "read as month/day/year" in said
    assert "Nothing in the file settles which" in said


def test_the_file_beats_the_answer_when_the_two_disagree():
    """A submitter who picks the order one of their own dates rules out has
    mis-clicked, and reading it the way they clicked would be reading it wrong
    on purpose."""
    record = read([row("03/13/2026 10:05", "03/13/2026 11:16")], LIVE, 1,
                  date_order=DAY_FIRST)
    assert record.trades[0].entry_at == dt.datetime(2026, 3, 13, 10, 5)
    assert "read as month/day/year" in " ".join(str(record.notes[0]).split())


def test_two_conventions_in_one_file_are_refused_rather_than_half_read():
    with pytest.raises(Unusable) as refused:
        read([row("13/03/2026 10:05", "13/03/2026 11:16"),
              row("03/13/2026 10:05", "03/13/2026 11:16")], LIVE, 1)
    said = " ".join(str(refused.value.problems[0]).split())
    assert "cannot all be in the same order" in said
    assert "13/03/2026" in said and "03/13/2026" in said


def test_the_date_question_does_not_swallow_the_file_s_other_problems():
    """The promise this broke the first time it was written."""
    rows = [row("03/02/2026 10:05", "03/02/2026 11:16", entry_price="not a price"),
            row("03/04/2026 10:05", "03/04/2026 11:16", size=-5)]
    with pytest.raises(Unusable) as refused:
        read(rows, LIVE, 1)
    said = [str(problem) for problem in refused.value.problems]
    assert len(said) == 3, said
    assert any(AMBIGUOUS == one for one in said)
    assert any("not a price" in one for one in said)
    assert any("not a size" in one for one in said)


# --- the fill path is read the same way ---------------------------------


def fills_csv(first="03/02/2026 10:05", second="03/02/2026 11:16"):
    return ("symbol,at,side,size,price\n"
            "NOTREAL,{},Buy,100,40.51\n"
            "NOTREAL,{},Sell,100,40.95\n".format(first, second))


def test_a_fill_file_whose_dates_could_be_either_is_refused_too():
    columns = {"symbol": "symbol", "at": "at", "side": "side", "size": "size",
               "price": "price"}
    answer = json.loads(sheet_from_fills(fills_csv(), columns, 1,
                                         market="us_equity", spread_cents=1.0))
    assert answer["ok"] is False
    assert AMBIGUOUS in answer["refused"]


def test_a_fill_file_that_settles_it_is_measured_and_discloses_the_reading():
    columns = {"symbol": "symbol", "at": "at", "side": "side", "size": "size",
               "price": "price"}
    text = fills_csv("13/03/2026 10:05", "13/03/2026 11:16")
    answer = json.loads(sheet_from_fills(text, columns, 1, market="us_equity",
                                         spread_cents=1.0))
    assert answer["ok"] is True
    assert any("read as day/month/year" in " ".join(line.split())
               for line in answer["says"] + [answer["sheet"]])


# --- the sheet, and the page --------------------------------------------


def test_the_reading_is_printed_on_the_sheet_and_not_only_decided():
    answer = json.loads(sheet_from_mapping(
        csv_of(("03/02/2026 10:05", "03/02/2026 11:16"),
               ("13/03/2026 10:05", "13/03/2026 11:16")),
        MAPPING, 1, market="us_equity", spread_cents=1.0))
    assert answer["ok"] is True
    flat = " ".join(answer["sheet"].split())
    assert "read as day/month/year" in flat


def test_the_page_is_asked_to_ask_only_when_the_file_cannot_answer():
    cannot = json.loads(look_at_csv(csv_of(("03/02/2026 10:05",
                                            "03/02/2026 11:16"))))
    assert cannot["ask_date_order"] is True
    assert AMBIGUOUS in cannot["says"]

    can = json.loads(look_at_csv(csv_of(("13/03/2026 10:05", "13/03/2026 11:16"))))
    assert can["ask_date_order"] is False
    assert any("read as day/month/year" in " ".join(one.split())
               for one in can["says"])

    iso = json.loads(look_at_csv(csv_of(("2026-03-02 10:05", "2026-03-02 11:16"))))
    assert iso["ask_date_order"] is False
    assert iso["says"] == []


def test_a_contradictory_file_is_refused_before_the_mapping_screen():
    answer = json.loads(look_at_csv(
        csv_of(("13/03/2026 10:05", "13/03/2026 11:16"),
               ("03/13/2026 10:05", "03/13/2026 11:16"))))
    assert answer["ok"] is False
    assert "cannot all be in the same order" in answer["refused"][0]


def test_an_answer_from_the_page_reaches_the_reader():
    text = csv_of(("03/02/2026 10:05", "03/02/2026 11:16"))
    without = json.loads(sheet_from_mapping(text, MAPPING, 1,
                                            market="us_equity", spread_cents=1.0))
    assert without["ok"] is False
    with_answer = json.loads(sheet_from_mapping(text, MAPPING, 1,
                                                market="us_equity",
                                                spread_cents=1.0,
                                                date_order=MONTH_FIRST))
    assert with_answer["ok"] is True
    assert "read as month/day/year" in " ".join(with_answer["sheet"].split())


def test_the_page_carries_the_question_and_takes_its_words_from_the_engine():
    page = (Path(__file__).resolve().parents[1] / "web" / "inspect.html").read_text(
        encoding="utf-8")
    assert 'id="date_order"' in page
    assert "ask_date_order" in page
    # Not a copy of the two orders in the page: they come from engine/dates.py,
    # so the words on the control and the words doing the reading cannot drift.
    assert "from engine.dates import READ_AS" in page
    for order in READ_AS:
        assert '"{}"'.format(order) not in page


def test_both_orders_offer_the_same_formats_apart_from_the_slashed_ones():
    """A reading is a restriction, not a different reader: an ISO date means
    one thing under either answer."""
    for order in (DAY_FIRST, MONTH_FIRST):
        assert set(FORMATS[order]) < set(FORMATS[EITHER])
    assert set(FORMATS[DAY_FIRST]) & set(FORMATS[MONTH_FIRST])
