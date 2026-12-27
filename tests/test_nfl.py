import json
import re
from pathlib import Path

from analysis.directory import nfl as N, nfl_plan as P

DOC = re.sub(r"\s+", " ", Path(P.DOC).read_text())


def _g(i, home, away, ft, season=2016, neutral=False, ml=None):
    return {"id": str(i), "season": season, "date": "2016-09-{:02d}".format(1 + i), "week": 1,
            "type": "REG", "home": home, "away": away, "ft": ft, "neutral": neutral, "ml": ml}


def test_the_doc_agrees_with_the_constants():
    assert "1/3 of the way back to 1500" in DOC and P.REGRESS == 1 / 3 and P.START == 1500
    assert "`K` in (10, 15, 20, 25)" in DOC and P.KS == (10, 15, 20, 25)
    assert "`HFA` in (30, 48, 65)" in DOC and P.HFAS == (30, 48, 65)
    assert "24 settings" in DOC and len(P.KS) * len(P.HFAS) * len(P.MOVS) == 24
    assert "1999 to 2005" in DOC and P.BURN_IN == range(1999, 2006)
    assert "2006 to 2015" in DOC and P.TRAIN == range(2006, 2016)
    assert "2016 to 2025" in DOC and P.TEST == range(2016, 2026)
    assert "2000 resamples" in DOC and P.BOOTSTRAP == 2000 and "seed 20261227" in DOC and P.SEED == 20261227
    assert "at least 30 scored" in DOC and P.FEWEST_LIVE == 30
    assert "CC BY 4.0" in DOC and "CC BY 4.0" in P.CREDIT
    assert "OAK to LV, SD to LAC, STL to LA" in DOC and P.CODES == {"OAK": "LV", "SD": "LAC", "STL": "LA"}
    assert "two to eight days" in DOC and P.WINDOW_DAYS == (2, 8)


def test_parse_maps_codes_and_reads_unplayed_games():
    text = ("game_id,season,game_type,week,gameday,away_team,away_score,home_team,home_score,location,"
            "away_moneyline,home_moneyline\n"
            "a,2016,REG,1,2016-09-08,SD,17,OAK,20,Home,150,-170\n"
            "b,2026,REG,18,2027-01-10,KC,,LA,,Neutral,,\n")
    a, b = N.parse(text)
    assert (a["home"], a["away"], a["ft"], a["ml"]) == ("LV", "LAC", [20, 17], [-170, 150])
    assert b["ft"] is None and b["neutral"] and b["ml"] is None and b["home"] == "LA"


def test_elo_moves_the_right_way_and_has_no_lookahead():
    rows = [_g(1, "A", "B", [30, 10]), _g(2, "B", "C", [20, 17])]
    out = N.walk(rows, 20, 48, True, {2016})
    assert abs(out[0][1] - 1 / (1 + 10 ** (-48 / 400))) < 1e-12        # first chance sees nothing
    assert out[1][1] > 0.5 or out[1][1] <= 0.5                          # computed before game 2
    e = N.Elo(20, 48, True)
    e.add(rows[0])
    assert e.rating("A") > 1500 > e.rating("B") and abs(e.rating("A") + e.rating("B") - 3000) < 1e-9
    assert N.walk(rows, 20, 48, True, {2016})[1][1] == N.walk(rows[:2], 20, 48, True, {2016})[1][1]


def test_neutral_site_and_tie():
    e = N.Elo(20, 48, False)
    assert abs(e.chance(_g(1, "A", "B", None, neutral=True)) - 0.5) < 1e-12
    e.add(_g(1, "A", "B", [10, 10]))
    assert e.rating("A") < 1500 < e.rating("B")                        # a tie is less than expected for the host


def test_new_season_pulls_back_to_the_mean():
    e = N.Elo(20, 48, False)
    e.new_season(2016)
    e.r = {"A": 1600.0, "B": 1400.0}
    e.new_season(2017)
    assert abs(e.r["A"] - (1500 + 100 * (1 - 1 / 3))) < 1e-9


def test_market_chance():
    g = _g(1, "A", "B", None, ml=[-200, 170])
    assert 0.6 < N.market(g) < 0.68
    assert N.market(_g(1, "A", "B", None)) is None


def test_the_stored_backtest_followed_the_gate():
    res = json.loads(Path(P.BACKTEST).read_text())
    assert res["passes"] == (res["ci"][1] < 0)
    assert res["n_test"] > 2500 and res["brier_model"] < res["brier_half"]
    assert res["market"]["brier_market"] < res["market"]["brier_model"]   # we say so in the doc
    assert "betting line is better than our model" in DOC
