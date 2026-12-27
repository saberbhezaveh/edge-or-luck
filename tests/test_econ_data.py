import json
import re
from pathlib import Path

import pytest

from analysis.directory import econ_data as D, econ_plan as P

DOC = re.sub(r"\s+", " ", Path(P.DOC).read_text())

ANSWER = {"status": "REQUEST_SUCCEEDED", "message": [], "Results": {"series": [
    {"seriesID": "CUSR0000SA0", "data": [
        {"year": "2020", "period": "M02", "value": "259.050"},
        {"year": "2020", "period": "M01", "value": "258.2"},
        {"year": "2020", "period": "M13", "value": "255.0"},
        {"year": "2020", "period": "M03", "value": "-"}]}]}}


def test_the_doc_agrees_with_the_constants():
    assert "`CUSR0000SA0`" in DOC and "`LNS14000000`" in DOC
    assert P.SERIES == {"cpi": "CUSR0000SA0", "unemployment": "LNS14000000"}
    assert "`W` in (6, 12, 24)" in DOC and P.WINDOWS == (6, 12, 24)
    assert "`L` in (0, 0.25, 0.5)" in DOC and P.LAMBDAS == (0.0, 0.25, 0.5)
    assert "`SIGMA_FLOOR` (0.05)" in DOC and P.SIGMA_FLOOR == 0.05
    assert "1999 to 2005" in DOC and P.BURN_IN == range(1999, 2006)
    assert "2006 to 2015" in DOC and P.TRAIN == range(2006, 2016)
    assert "2016 to 2025" in DOC and P.TEST == range(2016, 2026)
    assert "2000 resamples" in DOC and P.BOOTSTRAP == 2000 and "seed 20261227" in DOC and P.SEED == 20261227
    assert "at least 30 resolved" in DOC and P.FEWEST_LIVE == 30
    assert "U.S. Bureau of Labor Statistics" in P.CREDIT and "never covers" in DOC.lower()


def test_parse_keeps_months_only_and_sorted():
    assert D.parse(ANSWER) == {"CUSR0000SA0": [["2020-01", 258.2], ["2020-02", 259.05]]}


def test_a_refusal_raises():
    with pytest.raises(D.Refused):
        D.parse({"status": "REQUEST_NOT_PROCESSED", "message": ["daily threshold reached"]})


def test_merge_replaces_months_and_keeps_the_rest():
    old = {"a": [["2020-01", 1.0], ["2020-02", 2.0]]}
    new = {"a": [["2020-02", 2.5], ["2020-03", 3.0]], "b": [["2020-01", 9.0]]}
    assert D.merge(old, new) == {"a": [["2020-01", 1.0], ["2020-02", 2.5], ["2020-03", 3.0]],
                                 "b": [["2020-01", 9.0]]}


def test_history_asks_in_chunks_of_ten_years():
    calls = []

    class Reply:
        def __init__(self, body):
            self.body = body
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return json.dumps(self.body).encode()

    def opener(req, timeout=0):
        b = json.loads(req.data)
        calls.append((b["startyear"], b["endyear"]))
        return Reply({"status": "REQUEST_SUCCEEDED", "Results": {"series": [
            {"seriesID": "X", "data": [{"year": b["startyear"], "period": "M01", "value": "1"}]}]}})
    from datetime import date
    out = D.history(date(2026, 12, 27), opener)
    assert calls == [("1999", "2008"), ("2009", "2018"), ("2019", "2026")]
    assert [r[0] for r in out["X"]] == ["1999-01", "2009-01", "2019-01"]
