"""The table the sheet reads a record through, and the pandas it replaced.

`engine/table.py` exists so the inspection engine carries no pandas into a
browser. It is only worth having if it answers the way pandas did on the cases
the sheet actually meets -- a column that is all missing, a count that should
not count a missing value, a subtraction with a gap in it. Those are pinned
here, because each one is a place where a reasonable-looking rewrite silently
changes a number on a customer's sheet.
"""
import math

import pytest

from engine.table import NAN, Column, Table, missing


def test_a_missing_value_is_anything_not_equal_to_itself():
    assert missing(None) and missing(NAN) and missing(float("nan"))
    assert not missing(0) and not missing("") and not missing(False)


def test_sum_and_mean_skip_the_missing_ones_as_skipna_did():
    column = Column([1.0, NAN, 3.0])
    assert column.sum() == 4.0
    assert column.mean() == 2.0


def test_a_column_with_nothing_in_it_sums_to_zero_and_averages_to_nothing():
    """What pandas returns, and what c1 and c2 are written against: a record
    nothing could price has no cost, and no average cost."""
    empty = Column([NAN, NAN])
    assert empty.sum() == 0
    assert math.isnan(empty.mean())
    assert math.isnan(Column([]).mean())


def test_distinct_does_not_count_a_gap_as_a_value():
    assert Column(["A", "B", None, "A"]).nunique() == 2


def test_subtracting_two_columns_keeps_the_gaps():
    gross, net = Column([5.0, 7.0, NAN]), Column([1.0, NAN, 1.0])
    out = gross - net
    assert out[0] == 4.0
    assert math.isnan(out[1]) and math.isnan(out[2])
    assert out.mean() == 4.0, "and the mean still skips them"


def test_rows_are_selected_by_a_column_matching_a_value():
    table = Table([{"direction": "LONG", "x": 1}, {"direction": "SHORT", "x": 2},
                   {"direction": "LONG", "x": 3}])
    assert [row["x"] for row in table.where("direction", "LONG")] == [1, 3]
    assert len(table.where("direction", "NEITHER")) == 0


def test_a_column_that_is_not_there_reads_as_missing_rather_than_raising():
    """A record without stop prices has no stop column on some rows. The sheet
    asks for it anyway and expects gaps, not an exception."""
    table = Table([{"a": 1}, {"b": 2}])
    assert "a" in table and "c" not in table
    assert math.isnan(table["a"].mean()) is False
    assert table["c"].nunique() == 0
