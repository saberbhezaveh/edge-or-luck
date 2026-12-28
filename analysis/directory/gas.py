"""Weekly natural gas storage: is the week's change above its usual change? The model and its backtest.

Planned in `docs/preregistration-gas.md`. Run once; the result is kept in
`data/econ/gas-backtest.json` and nothing is tuned afterwards.
"""
from __future__ import annotations

import json
import math
import random
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Mapping, Optional

from . import gas_plan as P


def weeks_of(rows: list) -> dict:
    return {date.fromisoformat(k): v for k, v in rows}


def _same_day(year: int, d: date) -> date:
    try:
        return date(year, d.month, d.day)
    except ValueError:                      # 29 February
        return date(year, d.month, 28)


def change(fig: Mapping, week: date) -> Optional[int]:
    a, b = fig.get(week), fig.get(week - timedelta(days=7))
    return None if a is None or b is None else a - b


def usual(fig: Mapping, d: date) -> Optional[float]:
    """The mean change of the same week of the 5 years before; None unless all 5 exist."""
    out = []
    for y in range(d.year - P.USUAL_YEARS, d.year):
        target = _same_day(y, d)
        best = None
        for k in range(-3, 4):
            w = target + timedelta(days=k)
            if w in fig and (best is None or abs(k) < abs((best - target).days)):
                best = w
        c = None if best is None else change(fig, best)
        if c is None:
            return None
        out.append(c)
    return sum(out) / len(out)


def deviation(fig: Mapping, week: date) -> Optional[float]:
    c, n = change(fig, week), None
    if c is None:
        return None
    n = usual(fig, week)
    return None if n is None else c - n


def outcome(fig: Mapping, week: date) -> Optional[int]:
    d = deviation(fig, week)
    return None if d is None or d == 0 else (1 if d > 0 else 0)


def predictor(fig: Mapping, last: date, means: int) -> Optional[float]:
    """The mean deviation of the `means` weeks ending with `last`."""
    ds = [deviation(fig, last - timedelta(days=7 * k)) for k in range(means)]
    return None if any(d is None for d in ds) else sum(ds) / means


def cases(fig: Mapping, means: int) -> list:
    """(week T, x, o) for every week whose predictor (at T - 14 days) and outcome exist."""
    out = []
    for t in sorted(fig):
        o = outcome(fig, t)
        x = predictor(fig, t - timedelta(days=P.LAG_DAYS), means)
        if o is not None and x is not None:
            out.append((t, x, o))
    return out


def chance_above(known: list, x: float, pseudo: float) -> float:
    if x == 0:
        return 0.5
    same = [o for _, cx, o in known if (cx > 0) == (x > 0) and cx != 0]
    return (sum(same) + pseudo) / (len(same) + 2 * pseudo)


def walk(fig: Mapping, means: int, pseudo: float, in_years) -> list:
    """(week, chance of above, outcome 1/0): the chance uses only cases published 14 days before the week."""
    allc = cases(fig, means)
    out = []
    for t, x, o in allc:
        if t.year not in in_years:
            continue
        known = [c for c in allc if c[0] <= t - timedelta(days=P.LAG_DAYS)]
        out.append((t, chance_above(known, x, pseudo), o))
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
    for m in P.MEANS:
        for a in P.PSEUDO:
            grid["{}|{}".format(m, a)] = mean_brier(walk(fig, m, a, set(P.TRAIN)))
    best = min(grid, key=lambda s: (grid[s], int(s.split("|")[0]), float(s.split("|")[1])))
    m, a = int(best.split("|")[0]), float(best.split("|")[1])
    train = walk(fig, m, a, set(P.TRAIN))
    base = sum(o for _, _, o in train) / len(train)
    test = walk(fig, m, a, set(P.TEST))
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
    return {"best": [m, a], "grid": {k: round(v, 5) for k, v in sorted(grid.items())},
            "n_train": len(train), "n_test": len(test), "base_rate_train": base,
            "brier_model": mean_brier(test), "brier_b": sum(brier(base, o) for _, _, o in test) / len(test),
            "brier_half": sum(brier(0.5, o) for _, _, o in test) / len(test),
            "gap_vs_b": sum(diffs) / len(diffs), "ci": [lo, hi], "passes": hi < 0,
            "hit": sum(1 for _, p, o in test if p != 0.5 and (p > 0.5) == bool(o)) / len(test),
            "test_share_above": sum(o for _, _, o in test) / len(test), "calibration": bins}


def main(argv=None) -> int:
    from . import gas_data
    res = backtest(gas_data.load())
    Path(P.BACKTEST).write_text(json.dumps(res, indent=1, sort_keys=True))
    print({k: v for k, v in res.items() if k not in ("grid", "calibration")})
    return 0 if res["passes"] else 1


if __name__ == "__main__":
    sys.exit(main())
