"""The season forecasts: the plan, the table, the simulation, the stored backtest."""
import json
import re
from pathlib import Path

import numpy as np
import pytest

from analysis.directory import season as S
from analysis.directory import season_plan as P

DOC = re.sub(r"\s+", " ", Path(P.DOC).read_text())


def _m(date, home, away, ft):
    return {"date": date, "home": home, "away": away, "ft": ft, "season": "s", "league": "x"}


def test_the_doc_agrees_with_the_constants():
    assert "`SIMULATIONS` times (20,000)" in DOC and P.SIMULATIONS == 20_000
    assert "seed 20261227" in DOC or "Seed fixed: 20261227" in DOC
    assert P.SEED == 20261227 and f"{P.BOOTSTRAP} resamples" in DOC
    assert "(one half)" in DOC and P.SNAPSHOT_FRACTION == 0.5
    assert f"at least {P.FEWEST_RESOLVED} resolved" in DOC
    assert f"fewer than ten matches left" in DOC and P.FEWEST_LEFT == 10
    assert P.CYCLE_START in DOC and P.QUESTIONS == ("first", "top4", "bottom3")
    assert "top four" in DOC and "bottom three" in DOC and P.TOP == 4 and P.BOTTOM == 3
    assert "2022-23 to 2025-26" in DOC and P.TEST_SEASONS[0] == "2022-23"


def test_the_table_and_its_order():
    rows = [_m("2026-01-01", "A", "B", [2, 0]), _m("2026-01-02", "C", "D", [1, 1]),
            _m("2026-01-03", "A", "C", [0, 0])]
    t = S.table(rows)
    assert t["A"] == [4, 2, 2, 2] and t["B"] == [0, -2, 0, 1] and t["C"] == [2, 0, 1, 2]
    assert S.order(t) == ["A", "C", "D", "B"]
    # equal on everything: the name decides
    assert S.order({"Z": [3, 0, 1, 1], "M": [3, 0, 1, 1]}) == ["M", "Z"]
    # goal difference beats goals scored, points beat both
    assert S.order({"X": [3, 1, 1, 1], "Y": [3, 2, 2, 1], "W": [4, -9, 0, 2]}) == ["W", "Y", "X"]


def test_outcomes():
    o = S.outcomes(list("ABCDEFGH"))
    assert o["first"]["A"] == 1 and sum(o["first"].values()) == 1
    assert sum(o["top4"].values()) == 4 and o["top4"]["D"] == 1 and o["top4"]["E"] == 0
    assert sum(o["bottom3"].values()) == 3 and o["bottom3"]["F"] == 1 and o["bottom3"]["E"] == 0


def _league():
    teams = ["T{}".format(i) for i in range(8)]
    rows = []
    for i, h in enumerate(teams):
        for j, a in enumerate(teams):
            if i != j:
                rows.append(_m("2026-0{}-{:02d}".format(1 + (i + j) % 5, 1 + i * 3 + j), h, a, None))
    return teams, rows


def test_the_simulation_fills_the_places_and_is_repeatable():
    teams, rows = _league()
    rates = [(1.4, 1.1)] * len(rows)
    out = S.simulate([], rows, rates, teams, n=2000)
    assert abs(sum(out["first"].values()) - 1) < 1e-9
    assert abs(sum(out["top4"].values()) - 4) < 1e-9
    assert abs(sum(out["bottom3"].values()) - 3) < 1e-9
    again = S.simulate([], rows, rates, teams, n=2000)
    assert out == again
    for t in teams:                       # equal teams: near one eighth each
        assert 0.05 < out["first"][t] < 0.25


def test_a_much_stronger_team_is_the_likely_champion():
    teams, rows = _league()
    rates = [((3.0 if r["home"] == "T0" else 1.0), (0.2 if r["home"] == "T0" else
             (3.0 if r["away"] == "T0" else 1.0))) for r in rows]
    out = S.simulate([], rows, rates, teams, n=2000)
    assert out["first"]["T0"] > 0.8 and out["bottom3"]["T0"] < 0.01


def test_a_team_that_is_already_ahead_stays_ahead_in_the_simulation():
    teams = ["A", "B", "C", "D"]
    played = [_m("2026-01-01", "A", "B", [5, 0]), _m("2026-01-02", "A", "C", [5, 0]),
              _m("2026-01-03", "A", "D", [5, 0])]
    out = S.simulate(played, [], [], teams, n=100)
    assert out["first"]["A"] == 1.0


def test_split_complete_uniform_and_brier():
    teams, rows = _league()
    for r in rows:
        r["ft"] = [1, 0]
    assert S.complete(rows, "s") and not S.complete(rows[:-1], "s")
    day, played, remaining = S.split(rows, "s")
    assert len(played) + len(remaining) == len(rows) and played and remaining
    assert all(r["date"] <= day for r in played) and all(r["date"] > day for r in remaining)
    u = S.uniform(teams)
    assert u["first"]["T0"] == 1 / 8 and u["top4"]["T0"] == 0.5 and u["bottom3"]["T0"] == 3 / 8
    assert S.brier({"a": 1.0, "b": 0.0}, {"a": 1, "b": 0}) == 0


def test_the_stored_backtest_followed_the_gate():
    res = json.loads(Path(P.BACKTEST).read_text())
    assert res["passes"] == (res["ci"][1] < 0)
    assert res["n_cells"] >= 10
    assert res["simulations"] == P.SIMULATIONS
    assert res["brier_model"] < res["brier_A"]
