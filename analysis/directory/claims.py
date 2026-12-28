"""Weekly initial claims, higher or lower than the week before: the model and its backtest.

Planned in `docs/preregistration-claims.md`. Run once; the result is kept in
`data/econ/claims-backtest.json` and nothing is tuned afterwards.
"""
from __future__ import annotations

import json
import math
import random
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Mapping, Optional

from . import claims_plan as P

FIRST_EVIDENCE_YEAR = 1987


def weeks_of(rows: list) -> dict:
    return {date.fromisoformat(k): v for k, v in rows}


def _same_day(year: int, d: date) -> date:
    try:
        return date(year, d.month, d.day)
    except ValueError:                      # 29 February
        return date(year, d.month, 28)


def change_up(fig: Mapping, week: date) -> Optional[bool]:
    """Was the week higher than the week before it? None if either is missing or they are equal."""
    a, b = fig.get(week), fig.get(week - timedelta(days=7))
    if a is None or b is None or a == b:
        return None
    return a > b


def evidence_years(fig: Mapping, d: date, years: int) -> list:
    """[(year, higher?)] for the same week of the `years` most recent earlier years (not 2020/2021,
    1987 or later) in which the week and the week before it are both there and differ."""
    pool = [y for y in range(d.year - 1, FIRST_EVIDENCE_YEAR - 1, -1) if y not in P.EXCLUDED_YEARS][:years]
    out = []
    for y in pool:
        target = _same_day(y, d)
        # the week ending nearest to the same month and day
        best = None
        for k in range(-3, 4):
            w = target + timedelta(days=k)
            if w in fig and (best is None or abs(k) < abs((best - target).days)):
                best = w
        if best is None:
            continue
        up = change_up(fig, best)
        if up is not None:
            out.append((y, up))
    return out


def evidence(fig: Mapping, d: date, years: int) -> tuple:
    """(higher, counted)."""
    got = evidence_years(fig, d, years)
    return sum(1 for _, up in got if up), len(got)


def chance_higher(fig: Mapping, d: date, years: int, pseudo: float) -> float:
    u, n = evidence(fig, d, years)
    return (u + pseudo) / (n + 2 * pseudo)


def walk(fig: Mapping, years: int, pseudo: float, in_years) -> list:
    """(week, chance of higher, outcome 1/0) for each scored week of the given years."""
    out = []
    for d in sorted(fig):
        if d.year not in in_years:
            continue
        up = change_up(fig, d)
        if up is None:
            continue
        out.append((d, chance_higher(fig, d, years, pseudo), 1 if up else 0))
    return out


def brier(p: float, o: int) -> float:
    return (p - o) ** 2


def mean_brier(rows: list) -> float:
    return sum(brier(p, o) for _, p, o in rows) / len(rows)


def bootstrap_ci(diffs: list) -> tuple:
    rnd = random.Random(P.SEED)
    n = len(diffs)
    means = sorted(sum(diffs[rnd.randrange(n)] for _ in range(n)) / n for _ in range(P.BOOTSTRAP))
    return means[int(0.025 * P.BOOTSTRAP)], means[int(0.975 * P.BOOTSTRAP) - 1]


def wilson(k: int, n: int) -> tuple:
    p, z = k / n, 1.96
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


def backtest(rows: list) -> dict:
    fig = weeks_of(rows)
    grid = {}
    for y in P.YEARS:
        for a in P.PSEUDO:
            grid["{}|{}".format(y, a)] = mean_brier(walk(fig, y, a, set(P.TRAIN)))
    best = min(grid, key=lambda s: (grid[s], int(s.split("|")[0]), float(s.split("|")[1])))
    y, a = int(best.split("|")[0]), float(best.split("|")[1])
    train = walk(fig, y, a, set(P.TRAIN))
    base = sum(o for _, _, o in train) / len(train)
    test = walk(fig, y, a, set(P.TEST))
    diffs = [brier(p, o) - brier(base, o) for _, p, o in test]
    lo, hi = bootstrap_ci(diffs)
    bins = []
    for b in range(10):
        inbin = [(p, o) for _, p, o in test if min(int(p * 10), 9) == b]
        if not inbin:
            bins.append({"low": b / 10, "n": 0})
            continue
        n, k = len(inbin), sum(o for _, o in inbin)
        mp = sum(p for p, _ in inbin) / n
        wl, wh = wilson(k, n)
        bins.append({"low": b / 10, "n": n, "mean_chance": mp, "share": k / n, "wilson": [wl, wh],
                     "reading": "too few" if n < 30 else "below its chance" if wh < mp else
                     "above its chance" if wl > mp else "no difference"})
    return {"best": [y, a], "grid": {k: round(v, 5) for k, v in sorted(grid.items())},
            "n_train": len(train), "n_test": len(test), "base_rate_train": base,
            "brier_model": mean_brier(test), "brier_b": sum(brier(base, o) for _, _, o in test) / len(test),
            "brier_half": sum(brier(0.5, o) for _, _, o in test) / len(test),
            "gap_vs_b": sum(diffs) / len(diffs), "ci": [lo, hi], "passes": hi < 0,
            "hit": sum(1 for _, p, o in test if (p > 0.5) == bool(o) and p != 0.5) / len(test),
            "test_share_up": sum(o for _, _, o in test) / len(test), "calibration": bins}


def main(argv=None) -> int:
    from . import claims_data
    res = backtest(claims_data.load())
    Path(P.BACKTEST).write_text(json.dumps(res, indent=1, sort_keys=True))
    print({k: v for k, v in res.items() if k not in ("grid", "calibration")})
    return 0 if res["passes"] else 1


if __name__ == "__main__":
    sys.exit(main())
