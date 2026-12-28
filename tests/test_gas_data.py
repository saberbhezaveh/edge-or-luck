import pytest

from analysis.directory import gas_data as D, gas_plan as P
from tests.test_oil_data import _rows


def test_check_names_both_weeks():
    text = D.check([["2026-12-11", 3756], [P.CHECK_WEEK, 3655]])
    assert "3655" in text and "change -101 (EIA said -101)" in text
    with pytest.raises(D.Refused):
        D.check([[P.CHECK_WEEK, 3655]])


def test_the_second_address_is_tried_when_the_first_does_not_answer(monkeypatch):
    seen = []

    def opener(req, timeout):
        seen.append(req.full_url)
        if len(seen) == 1:
            raise OSError("404")
        raise OSError("also no")

    with pytest.raises(D.Refused) as e:
        D.fetch(opener)
    assert seen == list(P.SOURCES) and "NW2_EPG0" in str(e.value) and "WGTSTUS1" in str(e.value)


def test_a_good_file_is_read(monkeypatch):
    class Reply:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b"x"

    monkeypatch.setattr(D.O, "parse_book", lambda content: [["2000-01-07", 1]])
    assert D.fetch(lambda req, timeout: Reply()) == [["2000-01-07", 1]]
