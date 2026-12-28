import re
import sys
import types
from datetime import date, timedelta
from pathlib import Path

import pytest

from analysis.directory import oil_data as D, oil_plan as P

DOC = re.sub(r"\s+", " ", Path(P.DOC).read_text())


def _serial(d):
    return (d - D.EXCEL_EPOCH).days


def _rows(n=150, start=date(2000, 1, 7)):
    return [("Date", "Weekly stocks")] + [(_serial(start + timedelta(days=7 * i)), 300000.0 + i) for i in range(n)]


def test_the_doc_agrees_with_the_constants():
    assert "`Y` in (5, 10, 15)" in DOC and P.YEARS == (5, 10, 15)
    assert "`a` in (0.5, 1, 2)" in DOC and P.PSEUDO == (0.5, 1.0, 2.0)
    assert "Burn-in 1983 to 1999" in DOC and P.BURN_IN == range(1983, 2000)
    assert "training 2000 to 2014" in DOC and P.TRAIN == range(2000, 2015)
    assert "2015 to 2025" in DOC and P.TEST == range(2015, 2026)
    assert "2000 resamples" in DOC and P.BOOTSTRAP == 2000 and "seed 20261229" in DOC and P.SEED == 20261229
    assert "at least 30 scored" in DOC and P.FEWEST_LIVE == 30
    assert P.SOURCE in DOC and P.SERIES in DOC and "411.7 million" in DOC and P.CHECK_FIGURE == 411700
    assert P.CHECK_WEEK in DOC and "Energy Information Administration" in P.CREDIT
    assert "never covers" in DOC.lower() and "not a price" in DOC


def test_parse_keeps_dated_numbers_only():
    weeks = D.parse_rows(_rows())
    assert len(weeks) == 150 and weeks[0] == ["2000-01-07", 300000] and weeks[1][1] == 300001


def test_a_file_that_is_not_weekly_on_fridays_is_refused():
    with pytest.raises(D.Refused):
        D.parse_rows(_rows(150, date(2000, 1, 8)))                      # Saturdays
    with pytest.raises(D.Refused):
        D.parse_rows(_rows(10))


def test_check_and_save(tmp_path):
    assert "+0" in D.check([[P.CHECK_WEEK, 411700]])
    with pytest.raises(D.Refused):
        D.check([["2020-01-03", 1]])
    p = str(tmp_path / "o.json")
    D.save([["2000-01-07", 5]], p)
    assert D.load(p) == [["2000-01-07", 5]]


def test_the_book_is_read_from_the_data_sheet(monkeypatch):
    rows = _rows()

    class Sheet:
        nrows = len(rows)

        def cell_value(self, r, c):
            return rows[r][c]

    class Book:
        def sheet_names(self):
            return ["Contents", "Data 1"]

        def sheet_by_name(self, n):
            assert n == "Data 1"
            return Sheet()

    seen = {}
    fake = types.SimpleNamespace(open_workbook=lambda file_contents: seen.setdefault("c", file_contents) and Book())
    monkeypatch.setitem(sys.modules, "xlrd", fake)
    assert len(D.parse_book(b"xls")) == 150 and seen["c"] == b"xls"
