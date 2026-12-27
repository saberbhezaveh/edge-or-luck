"""The football plan: the document, the constants and the model agree."""
import json
import re
from pathlib import Path

from analysis.directory import football as F
from analysis.directory import football_plan as P

DOC = re.sub(r"\s+", " ", Path(P.DOC).read_text())


def test_doc_lists_the_leagues_and_seasons():
    for lg in P.LEAGUES:
        assert f"`{lg}`" in DOC
    for part in (P.BURN_IN, P.TRAIN, P.TEST):
        assert f"{part[0]} to {part[-1]}" in DOC
    assert F.season_name(P.FIRST_SEASON) == "2014-15" and "2014-15" in DOC


def test_doc_agrees_with_the_constants():
    assert f"`M = {P.M}`" in DOC
    assert f"seed {P.SEED}" in DOC
    assert f"{P.BOOTSTRAP} resamples" in DOC
    assert "{" + ", ".join(str(x) for x in P.HALF_LIVES) + "}" in DOC
    assert "{" + ", ".join(str(x) for x in P.KS) + "}" in DOC
    assert f"at least {P.FEWEST_LIVE} scored live" in DOC
    assert f"at least {P.FEWEST_TEAM_MATCHES} earlier matches" in DOC
    assert f"{P.FEWEST_LEAGUE_MATCHES} earlier matches" in DOC
    assert f"{P.HOME_DEFAULT} and {P.AWAY_DEFAULT}" in DOC
    assert f"{P.MIN_HOURS_AHEAD} hours" in DOC


def test_the_splits_do_not_overlap_and_run_in_time():
    parts = [P.BURN_IN, P.TRAIN, P.TEST]
    flat = [s for p in parts for s in p]
    assert len(flat) == len(set(flat))
    assert flat == sorted(flat)


def test_probabilities_add_to_one_and_are_fair_for_equal_goals():
    h, d, a = F.result_probs(1.4, 1.4)
    assert abs(h + d + a - 1) < 1e-12
    assert abs(h - a) < 1e-12
    h2, _, a2 = F.result_probs(2.0, 0.8)
    assert h2 > a2


def _rows():
    rows = []
    teams = ["A", "B", "C", "D"]
    day = 0
    for rnd in range(30):
        for i, h in enumerate(teams):
            a = teams[(i + 1 + rnd) % 4]
            if a == h:
                continue
            day += 1
            rows.append({"date": f"2020-{1 + day // 28:02d}-{1 + day % 28:02d}", "home": h,
                         "away": a, "ft": [(i + rnd) % 3, rnd % 2], "season": "2019-20", "league": "x"})
    return rows


def test_a_forecast_does_not_use_the_future():
    rows = _rows()
    base = {(r["date"], r["home"], r["away"]): p for r, p in F.walk(rows, 365, 3) if p}
    changed = [dict(r) for r in rows]
    for r in changed[-10:]:
        r["ft"] = [9, 0]
    new = {(r["date"], r["home"], r["away"]): p for r, p in F.walk(changed, 365, 3) if p}
    early = [k for k in base if k[0] < changed[-10]["date"]]
    assert early
    for k in early:
        assert base[k] == new[k]


def test_the_same_day_does_not_leak():
    rows = _rows()
    day = rows[-1]["date"]
    same = [r for r in rows if r["date"] == day]
    other = [dict(r) for r in rows]
    for r in other:
        if r["date"] == day:
            r["ft"] = [8, 8]
    a = {(r["date"], r["home"]): p for r, p in F.walk(rows, 365, 3) if r["date"] == day}
    b = {(r["date"], r["home"]): p for r, p in F.walk(other, 365, 3) if r["date"] == day}
    assert same and a == b


def test_scoring_helpers():
    assert F.outcome([2, 1]) == 0 and F.outcome([1, 1]) == 1 and F.outcome([0, 3]) == 2
    assert abs(F.brier((1, 0, 0), 0)) < 1e-12
    assert abs(F.brier((1 / 3,) * 3, 1) - 2 / 3) < 1e-12


def test_the_stored_backtest_followed_the_gate():
    res = json.loads(Path("data/football/backtest.json").read_text())
    assert res["passes"] == (res["ci"][1] < 0)
    assert tuple(res["best"]) in {(h, k) for h in P.HALF_LIVES for k in P.KS}
    assert res["n_test"] > 1000


def _club_rows(*pairs):
    return {"x": [{"date": "2020-01-01", "home": h, "away": a, "ft": [1, 0], "season": se,
                   "league": "x"} for h, a, se in pairs]}


def test_names_that_differ_only_by_tags_are_one_club():
    data = _club_rows(("Atalanta", "Roma", "2019-20"), ("Atalanta BC", "Roma", "2020-21"))
    rows = F.canonical(data)["x"]
    assert {r["home"] for r in rows} == {"Atalanta BC"}
    assert F.club_key("Manchester United FC") == F.club_key("Manchester United")
    assert F.club_key("Bayer 04 Leverkusen") == F.club_key("Bayer Leverkusen")


def test_two_names_in_one_season_are_never_merged():
    data = _club_rows(("Parma FC", "Roma", "2020-21"), ("Parma Calcio 1913", "Inter", "2020-21"))
    rows = F.canonical(data)["x"]
    assert {r["home"] for r in rows} == {"Parma FC", "Parma Calcio 1913"}


def test_the_stored_data_has_no_split_clubs_left():
    data = F.load()
    for lg, rows in data.items():
        seasons = {}
        for r in rows:
            for t in (r["home"], r["away"]):
                seasons.setdefault(t, set()).add(r["season"])
        keys = {}
        for t in seasons:
            keys.setdefault(F.club_key(t), []).append(t)
        for k, names in keys.items():
            assert len(names) == 1, (lg, names)


def test_stale_means_a_missing_score_not_a_break():
    from datetime import date
    old = {"date": "2026-09-20", "home": "A", "away": "B", "ft": None, "season": "2026-27"}
    new = {"date": "2026-12-30", "home": "A", "away": "B", "ft": None, "season": "2026-27"}
    played = {"date": "2026-09-20", "home": "A", "away": "B", "ft": [1, 0], "season": "2026-27"}
    today = date(2026, 12, 27)
    assert F.stale([old], today)
    assert not F.stale([new], today) and not F.stale([played, new], today)


def test_the_plan_names_the_stale_rule():
    assert f"more than {P.STALE_AFTER_DAYS} days ago" in DOC


def test_a_match_of_an_old_season_that_was_never_played_is_not_stale():
    from datetime import date
    never = {"date": "2020-04-10", "home": "A", "away": "B", "ft": None, "season": "2019-20"}
    assert not F.stale([never], date(2026, 12, 27))
