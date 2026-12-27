"""Season forecasts: simulate the rest of a league season, score it on past ones.

Everything fixed in `docs/preregistration-season.md` and `season_plan.py`.
"""
from __future__ import annotations

import json
import random
from pathlib import Path

import numpy as np

from . import football as F
from . import football_plan as FP
from . import season_plan as P


def table(rows: list) -> dict:
    """team -> [points, goal difference, goals scored, played] from played rows."""
    t: dict = {}
    for r in rows:
        if r["ft"] is None:
            continue
        h, a = r["ft"]
        for team, gf, ga in ((r["home"], h, a), (r["away"], a, h)):
            x = t.setdefault(team, [0, 0, 0, 0])
            x[0] += 3 if gf > ga else (1 if gf == ga else 0)
            x[1] += gf - ga
            x[2] += gf
            x[3] += 1
    return t


def _key(points, gd, gf):
    """Larger is better: points, then goal difference, then goals scored."""
    return points * 1_000_000 + (gd + 500) * 1_000 + gf


def order(t: dict) -> list:
    """Teams from first to last: points, goal difference, goals scored, name."""
    return sorted(t, key=lambda n: (-_key(*t[n][:3]), n))


def outcomes(final_order: list) -> dict:
    """The truth for each question: team -> 0/1."""
    n = len(final_order)
    out = {q: {} for q in P.QUESTIONS}
    for i, team in enumerate(final_order):
        out["first"][team] = 1 if i == 0 else 0
        out["top4"][team] = 1 if i < P.TOP else 0
        out["bottom3"][team] = 1 if i >= n - P.BOTTOM else 0
    return out


def simulate(played: list, remaining: list, rates: list, teams: list, n: int = None,
             seed: int = None) -> dict:
    """Chances by question and team. `rates` holds (expected home goals, expected
    away goals) for each remaining match, in the same order as `remaining`."""
    n = n or P.SIMULATIONS
    rng = np.random.default_rng(P.SEED if seed is None else seed)
    idx = {t: i for i, t in enumerate(teams)}
    base = table(played)
    pts = np.zeros((n, len(teams)))
    gd = np.zeros((n, len(teams)))
    gf = np.zeros((n, len(teams)))
    for t, (p, d, g, _) in base.items():
        if t in idx:
            pts[:, idx[t]], gd[:, idx[t]], gf[:, idx[t]] = p, d, g
    for r, (xh, xa) in zip(remaining, rates):
        h = rng.poisson(xh, n)
        a = rng.poisson(xa, n)
        i, j = idx[r["home"]], idx[r["away"]]
        pts[:, i] += np.where(h > a, 3, np.where(h == a, 1, 0))
        pts[:, j] += np.where(a > h, 3, np.where(h == a, 1, 0))
        gd[:, i] += h - a
        gd[:, j] += a - h
        gf[:, i] += h
        gf[:, j] += a
    # the name breaks the last tie: a tiny fixed order by column
    score = _key(pts, gd, gf) * 100 - np.arange(len(teams))
    rank = np.argsort(np.argsort(-score, axis=1), axis=1)       # 0 = first
    t = len(teams)
    return {"first": dict(zip(teams, (rank == 0).mean(axis=0).tolist())),
            "top4": dict(zip(teams, (rank < P.TOP).mean(axis=0).tolist())),
            "bottom3": dict(zip(teams, (rank >= t - P.BOTTOM).mean(axis=0).tolist())),
            "expected_points": dict(zip(teams, pts.mean(axis=0).round(2).tolist()))}


def split(rows: list, season: str, fraction: float = None):
    """The played part and the remaining part of a season at its snapshot day."""
    mine = sorted([r for r in rows if r["season"] == season], key=lambda r: (r["date"], r["home"]))
    cut = max(1, int(len(mine) * (P.SNAPSHOT_FRACTION if fraction is None else fraction)))
    day = mine[cut - 1]["date"]
    return day, [r for r in mine if r["date"] <= day], [r for r in mine if r["date"] > day]


def complete(rows: list, season: str) -> bool:
    mine = [r for r in rows if r["season"] == season]
    teams = {r["home"] for r in mine} | {r["away"] for r in mine}
    return bool(mine) and len(mine) == len(teams) * (len(teams) - 1) and all(r["ft"] for r in mine)


def rates_for(history: list, day: str, remaining: list, half_life: float, k: float,
              equal: bool = False) -> list:
    """Expected goals of each remaining match, ratings frozen at `day`."""
    lg = F.League(half_life, k)
    for r in sorted(history, key=lambda r: r["date"]):
        if r["ft"] is not None and r["date"] <= day:
            lg.add(r["date"], r["home"], r["away"], r["ft"])
    mh, ma = lg.averages()
    lg._mh, lg._ma = mh, ma
    out = []
    for r in remaining:
        if equal:
            out.append((mh, ma))
            continue
        ah, dh = lg.strength(r["home"], day, mh, ma, True)
        aa, da = lg.strength(r["away"], day, ma, mh, False)
        out.append((mh * ah * da, ma * aa * dh))
    return out


def brier(prob: dict, truth: dict) -> float:
    return sum((prob[t] - truth[t]) ** 2 for t in truth) / len(truth)


def uniform(teams: list) -> dict:
    t = len(teams)
    return {"first": {x: 1 / t for x in teams}, "top4": {x: P.TOP / t for x in teams},
            "bottom3": {x: P.BOTTOM / t for x in teams}}


def one_season(rows: list, season: str, half_life: float, k: float, n: int = None) -> dict:
    """The model, baseline A and baseline B, scored on one finished league-season."""
    day, played, remaining = split(rows, season)
    history = [r for r in rows if r["date"] <= day]
    teams = sorted({r["home"] for r in played + remaining} | {r["away"] for r in played + remaining})
    truth = outcomes(order(table([r for r in rows if r["season"] == season])))
    ours = simulate(played, remaining, rates_for(history, day, remaining, half_life, k), teams, n)
    flat = simulate(played, remaining, rates_for(history, day, remaining, half_life, k, equal=True),
                    teams, n)
    base = uniform(teams)
    out = {"day": day, "teams": len(teams), "left": len(remaining)}
    for q in P.QUESTIONS:
        out[q] = {"model": brier(ours[q], truth[q]), "A": brier(base[q], truth[q]),
                  "B": brier(flat[q], truth[q])}
    return out


def bootstrap(diffs: list) -> tuple:
    rnd = random.Random(P.SEED)
    n = len(diffs)
    means = sorted(sum(diffs[rnd.randrange(n)] for _ in range(n)) / n for _ in range(P.BOOTSTRAP))
    return means[int(0.025 * P.BOOTSTRAP)], means[int(0.975 * P.BOOTSTRAP) - 1]


def backtest(data: dict, half_life: float, k: float, n: int = None) -> dict:
    cells = {}
    for lg, rows in data.items():
        for season in P.TEST_SEASONS:
            if complete(rows, season):
                cells["{} {}".format(lg, season)] = one_season(rows, season, half_life, k, n)
    names = sorted(cells)

    def mean(which, q=None):
        qs = P.QUESTIONS if q is None else (q,)
        return sum(cells[c][x][which] for c in names for x in qs) / (len(names) * len(qs))

    diffs = [sum(cells[c][q]["model"] - cells[c][q]["B"] for q in P.QUESTIONS) / len(P.QUESTIONS)
             for c in names]
    lo, hi = bootstrap(diffs)
    res = {"cells": cells, "n_cells": len(names),
           "brier_model": mean("model"), "brier_A": mean("A"), "brier_B": mean("B"),
           "by_question": {q: {w: mean(w, q) for w in ("model", "A", "B")} for q in P.QUESTIONS},
           "gap_vs_B": sum(diffs) / len(diffs), "ci": [lo, hi], "passes": hi < 0,
           "half_life": half_life, "k": k, "simulations": n or P.SIMULATIONS}
    return res


def main(argv=None) -> int:
    data = F.load()
    cfg = json.loads(Path(FP.STORE).parent.joinpath("backtest.json").read_text())
    hl, k = cfg["best"]
    res = backtest(data, hl, k)
    Path(P.BACKTEST).write_text(json.dumps(res, indent=1, sort_keys=True))
    print(json.dumps({k_: v for k_, v in res.items() if k_ != "cells"}, indent=1))
    return 0 if res["passes"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
