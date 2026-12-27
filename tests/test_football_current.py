"""The live source: its reply shape, name matching, no silent guesses."""
from datetime import date

import pytest

from analysis.directory import football as F
from analysis.directory import football_current as C
from analysis.directory import football_plan as P

TODAY = date(2026, 12, 27)


def _reply():
    return {"matches": [
        {"utcDate": "2026-12-20T15:00:00Z", "status": "FINISHED",
         "homeTeam": {"name": "Atalanta BC"}, "awayTeam": {"name": "Juventus FC"},
         "score": {"fullTime": {"home": 2, "away": 1}}},
        {"utcDate": "2027-01-03T15:00:00Z", "status": "TIMED",
         "homeTeam": {"name": "Udinese Calcio"}, "awayTeam": {"name": "Brand New Club"},
         "score": {"fullTime": {"home": None, "away": None}}},
        {"utcDate": "2026-12-21T15:00:00Z", "status": "POSTPONED",
         "homeTeam": {"name": "Atalanta BC"}, "awayTeam": {"name": "Udinese Calcio"},
         "score": {"fullTime": {"home": None, "away": None}}}]}


def _history():
    return [{"date": "2025-10-01", "home": "Atalanta", "away": "Juventus", "ft": [1, 0],
             "season": "2025-26", "league": "it.1"},
            {"date": "2025-10-02", "home": "Udinese Calcio", "away": "Atalanta", "ft": [0, 0],
             "season": "2025-26", "league": "it.1"}]


def test_rows_from_the_reply():
    rows = C.rows_from(_reply(), "it.1", 2026)
    assert rows[0]["ft"] == [2, 1] and rows[0]["season"] == "2026-27"
    assert rows[1]["ft"] is None and rows[2]["ft"] is None      # not finished: no result


def test_a_reply_of_another_shape_stops_the_run():
    with pytest.raises(ValueError):
        C.rows_from({"message": "bad"}, "it.1", 2026)
    with pytest.raises(KeyError):
        C.rows_from({"matches": [{"utcDate": "2026-12-20T15:00:00Z", "status": "FINISHED"}]},
                    "it.1", 2026)


def test_clubs_get_their_historic_name_and_unknown_ones_are_reported():
    rows, unmatched = C.rename(C.rows_from(_reply(), "it.1", 2026), _history(), "2026-27")
    assert rows[0]["home"] == "Atalanta" and rows[0]["away"] == "Juventus"
    assert unmatched == ["Brand New Club"]


def test_merge_replaces_only_the_current_season_and_reports():
    hist = _history() + [{"date": "2026-09-01", "home": "Old", "away": "Rows", "ft": None,
                          "season": "2026-27", "league": "it.1"}]
    out, rep = C.merged({"it.1": hist}, TODAY, fetcher=lambda lg, y, t: C.rows_from(_reply(), lg, y),
                        token="t")
    assert all(r["home"] != "Old" for r in out["it.1"])
    assert sum(1 for r in out["it.1"] if r["season"] == "2025-26") == 2
    assert rep["it.1"]["live"] and rep["it.1"]["finished"] == 1
    assert rep["it.1"]["unmatched_clubs"] == ["Brand New Club"]
    assert rep["it.1"]["stale"] is False        # the postponed match is called off, not overdue
    assert rep["it.1"]["overdue_by_status"] == {}


def test_without_a_token_nothing_is_live():
    out, rep = C.merged({"it.1": _history()}, TODAY, token="")
    assert out["it.1"] == _history() and rep["it.1"]["live"] is False


def test_the_plan_names_the_credit_and_the_five_codes():
    assert set(P.LIVE_CODES) == set(P.LEAGUES)
    assert P.LIVE_CREDIT.startswith("Football data provided by")


def test_an_overdue_match_that_is_not_called_off_makes_the_league_stale():
    reply = _reply()
    reply["matches"][2]["status"] = "TIMED"          # dated in the past, still "to be played"
    out, rep = C.merged({"it.1": _history()}, TODAY,
                        fetcher=lambda lg, y, t: C.rows_from(reply, lg, y), token="t")
    assert rep["it.1"]["stale"] is True and rep["it.1"]["overdue_by_status"] == {"TIMED": 1}
