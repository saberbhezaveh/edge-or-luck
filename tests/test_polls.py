import json
import re
from pathlib import Path

from analysis.directory import polls as Q, polls_plan as P

DOC = re.sub(r"\s+", " ", Path(P.DOC).read_text())

HEAD = ("poll_id,question_id,race_id,cycle,location,type_simple,race,pollster,polldate,time_to_election,"
        "cand1_party,cand2_party,margin_poll,margin_actual\n")


def test_the_doc_agrees_with_the_constants():
    assert "`HORIZON` (14)" in DOC and P.HORIZON == 14
    assert "`HORIZON + WINDOW` (44)" in DOC and P.WINDOW == 30
    assert "`HALF_LIFE` 10 days" in DOC and P.HALF_LIFE == 10
    assert "`MIN_POLLS` (3)" in DOC and P.MIN_POLLS == 3
    assert "fewer than 30 training races" in DOC and P.FEWEST_TYPE == 30
    assert "2000 to 2014" in DOC and P.TRAIN == range(2000, 2015)
    assert "2016, 2018, 2020, 2022" in DOC and P.TEST == (2016, 2018, 2020, 2022)
    assert "2000 resamples" in DOC and P.BOOTSTRAP == 2000 and "seed 20261227" in DOC and P.SEED == 20261227
    assert "at least 30 resolved" in DOC and P.FEWEST_LIVE == 30
    assert "CC BY 4.0" in DOC and "CC BY 4.0" in P.CREDIT
    assert set(P.TYPES) == {"Pres-G", "Sen-G", "Gov-G", "House-G"}


def test_parse_signs_margins_to_the_democrat_and_skips_the_rest():
    text = (HEAD + "1,1,1,2016,PA,Sen-G,2016_Sen-G_PA,X,2016-10-01,35,DEM,REP,4,2\n"
            "2,2,1,2016,PA,Sen-G,2016_Sen-G_PA,Y,2016-10-02,34,REP,DEM,-6,-2\n"
            "3,3,2,2016,PA,Sen-G,2016_Sen-G_PA,Z,2016-10-02,34,DEM,IND,3,1\n"
            "4,4,3,2016,PA,Pres-P,2016_Pres-P_PA,Z,2016-10-02,34,DEM,REP,3,1\n")
    a, b = Q.parse(text)
    assert (a["margin"], a["actual"]) == (4, 2) and (b["margin"], b["actual"]) == (6, 2)


def _polls(race, cycle, margins, actual, typ="Sen-G", days=20):
    return [{"race": race, "cycle": cycle, "type": typ, "location": "XX", "pollster": "p", "date": "d",
             "days": days + i, "margin": m, "actual": actual} for i, m in enumerate(margins)]


def test_snapshot_window_weights_and_minimum():
    polls = _polls("a", 2016, [10, 10, 10], 5) + _polls("b", 2016, [1, 1], 5) + \
        _polls("c", 2016, [2, 2, 2], 5, days=60) + _polls("d", 2016, [4, 4, 4], 5, days=5)
    s = Q.snapshot(polls)
    assert set(s) == {"a"} and abs(s["a"]["average"] - 10) < 1e-9 and s["a"]["n"] == 3
    weighted = Q.snapshot(_polls("e", 2016, [0, 10, 10], 5, days=14))["e"]["average"]
    assert 6 < weighted < 10                                       # the newest (0) counts most


def test_phi_and_sigma_and_chance():
    assert abs(Q.phi(0) - 0.5) < 1e-12 and 0.84 < Q.phi(1) < 0.85
    races = {}
    for i in range(40):
        races["r{}".format(i)] = {"type": "Sen-G", "cycle": 2010, "n": 3, "average": 4.0, "actual": 4.0 + (3 if i % 2 else -3)}
    sig = Q.sigmas(races)
    assert abs(sig["Sen-G"] - 3) < 1e-9 and sig["Pres-G"] == sig["pooled"]
    hi = Q.chance({"type": "Sen-G", "average": 9}, sig)
    lo = Q.chance({"type": "Sen-G", "average": 1}, sig)
    assert hi > lo > 0.5


def test_wilson():
    lo, hi = Q.wilson(50, 100)
    assert 0.40 < lo < 0.41 and 0.59 < hi < 0.60


def test_the_stored_backtest_followed_the_gate():
    res = json.loads(Path(P.BACKTEST).read_text())
    assert res["passes"] == (res["ci"][1] < 0)
    assert res["n_test"] > 200 and res["brier_model"] < res["brier_half"]
    assert "known weakness" in DOC
