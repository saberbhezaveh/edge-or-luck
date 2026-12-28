import re
from pathlib import Path

import pytest

from analysis.directory import claims_data as D, claims_plan as P

DOC = re.sub(r"\s+", " ", Path(P.DOC).read_text())
HEAD = '"st","rptdate","c1","c2","c3"'


def _rows(week, n, value=10):
    return ['"S{}","{}",1,2000-01-01,{}'.format(i, week, value) for i in range(n)]


def test_the_doc_agrees_with_the_constants():
    assert "`Y` in (5, 10, 15)" in DOC and P.YEARS == (5, 10, 15)
    assert "`a` in (0.5, 1, 2)" in DOC and P.PSEUDO == (0.5, 1.0, 2.0)
    assert "not 2020 or 2021" in DOC and P.EXCLUDED_YEARS == (2020, 2021)
    assert "Burn-in 1987 to 1999" in DOC and P.BURN_IN == range(1987, 2000)
    assert "training 2000 to 2014" in DOC and P.TRAIN == range(2000, 2015)
    assert "test 2015 to 2025" in DOC and P.TEST == range(2015, 2026)
    assert "2000 resamples" in DOC and P.BOOTSTRAP == 2000 and "seed 20261228" in DOC and P.SEED == 20261228
    assert "at least 30 resolved" in DOC and P.FEWEST_LIVE == 30
    assert "53 reporting jurisdictions" in DOC and P.JURISDICTIONS == 53
    assert "264,267" in DOC and P.CHECK_FIGURE == 264267 and P.CHECK_WEEK in DOC
    assert P.SOURCE in DOC and "Employment and Training Administration" in P.CREDIT


def test_parse_sums_complete_weeks_only():
    lines = [HEAD] + _rows("2020-01-04", 53) + _rows("2020-01-11", 52) + _rows("2020-01-18", 53, 20)
    assert D.parse(lines) == [["2020-01-04", 530], ["2020-01-18", 1060]]


def test_a_file_without_the_columns_is_refused():
    with pytest.raises(D.Refused):
        D.parse(['"a","b"', "1,2"])


def test_check_against_the_printed_figure():
    assert "264267" in D.check([[P.CHECK_WEEK, 264267]])
    with pytest.raises(D.Refused):
        D.check([["2020-01-04", 1]])


def test_save_and_load(tmp_path):
    p = str(tmp_path / "c.json")
    D.save([["2020-01-04", 5]], p)
    assert D.load(p) == [["2020-01-04", 5]]


def test_fetch_says_who_we_are():
    seen = {}

    class Reply:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return "\n".join([HEAD] + _rows("2020-01-04", 53)).encode()

    def opener(req, timeout):
        seen["ua"] = req.get_header("User-agent")
        return Reply()

    assert D.fetch(opener) == [["2020-01-04", 530]]
    assert "QOIROT research" in seen["ua"]
