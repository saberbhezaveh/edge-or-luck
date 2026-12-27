"""Official US releases: the chance that the next monthly figure is lower, the same, higher.

Everything fixed in `docs/preregistration-econ.md` and `econ_plan.py`.

    python -m analysis.directory.econ          # the backtest on the stored copy
"""
from __future__ import annotations

import json
import math
import random
import statistics
from pathlib import Path

from . import econ_plan as P


def phi(x: float) -> float:
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def prev_month(key: str) -> str:
    y, m = int(key[:4]), int(key[5:])
    return "{}-{:02d}".format(y - 1, 12) if m == 1 else "{}-{:02d}".format(y, m - 1)


def figures(name: str, rows: list) -> dict:
    """month -> the monthly figure: CPI change in per cent, or unemployment change in points."""
    value = dict((k, v) for k, v in rows)
    out = {}
    for k in sorted(value):
        b = prev_month(k)
        if b not in value:
            continue
        if name == "cpi":
            out[k] = round(100 * (value[k] / value[b] - 1), 1)
        else:
            out[k] = round(value[k] - value[b], 1)
    return out


def next_month(key: str) -> str:
    y, m = int(key[:4]), int(key[5:])
    return "{}-01".format(y + 1) if m == 12 else "{}-{:02d}".format(y, m + 1)


def predict(name: str, hist: list, window: int, lam: float):
    """mu for the next figure from the earlier ones (oldest first)."""
    if name == "cpi":
        return lam * hist[-1] + (1 - lam) * sum(hist[-window:]) / len(hist[-window:])
    return lam * hist[-1]


def spread(name: str, hist: list, window: int, lam: float):
    """Sample standard deviation of the last `window` errors of the rule, or None."""
    errs = []
    for i in range(max(1, len(hist) - window), len(hist)):
        errs.append(hist[i] - predict(name, hist[:i], window, lam))
    if len(errs) < 3:
        return None
    return max(statistics.stdev(errs), P.SIGMA_FLOOR)


def chances(name: str, hist: list, window: int, lam: float):
    """(lower, same, higher) for the figure after `hist`, or None if too little history."""
    sigma = spread(name, hist, window, lam)
    if sigma is None:
        return None
    mu = predict(name, hist, window, lam)
    prev = hist[-1] if name == "cpi" else 0.0
    higher = 1 - phi((prev + P.STEP - mu) / sigma)
    lower = phi((prev - P.STEP - mu) / sigma)
    return (lower, 1 - lower - higher, higher)


def outcome(name: str, prev: float, new: float) -> int:
    """0 lower, 1 same, 2 higher."""
    delta = (new - prev) if name == "cpi" else new
    return 2 if delta >= P.STEP else 0 if delta <= -P.STEP else 1


def brier(probs, o: int) -> float:
    return sum((p - (1.0 if i == o else 0.0)) ** 2 for i, p in enumerate(probs))


def walk(name: str, fig: dict, window: int, lam: float, years) -> list:
    """(month, chances, outcome index) for each month whose figure is forecast from the earlier ones."""
    months = sorted(fig)
    out = []
    for i, k in enumerate(months):
        if int(k[:4]) not in years or i < 4 or prev_month(k) != months[i - 1]:
            continue
        hist = [fig[m] for m in months[:i]]
        p = chances(name, hist, window, lam)
        if p is None:
            continue
        out.append((k, p, outcome(name, fig[months[i - 1]], fig[k])))
    return out


def bootstrap_ci(diffs: list) -> tuple:
    rnd = random.Random(P.SEED)
    n = len(diffs)
    means = sorted(sum(diffs[rnd.randrange(n)] for _ in range(n)) / n for _ in range(P.BOOTSTRAP))
    return means[int(0.025 * P.BOOTSTRAP)], means[int(0.975 * P.BOOTSTRAP) - 1]


def mean_brier(rows: list) -> float:
    return sum(brier(p, o) for _, p, o in rows) / len(rows)


def wilson(k: int, n: int) -> tuple:
    p, z = k / n, 1.96
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


def backtest_series(name: str, rows: list) -> dict:
    fig = figures(name, rows)
    grid = {}
    for w in P.WINDOWS:
        for lam in P.LAMBDAS:
            grid["{}|{}".format(w, lam)] = mean_brier(walk(name, fig, w, lam, set(P.TRAIN)))
    best = min(grid, key=lambda s: (grid[s], s))
    w, lam = best.split("|")
    w, lam = int(w), float(lam)
    train = walk(name, fig, w, lam, set(P.TRAIN))
    freq = [sum(1 for _, _, o in train if o == i) / len(train) for i in range(3)]
    test = walk(name, fig, w, lam, set(P.TEST))
    third = (1 / 3,) * 3
    diffs = [brier(p, o) - brier(freq, o) for _, p, o in test]
    lo, hi = bootstrap_ci(diffs)
    bins = []
    pairs = [(p[i], 1 if o == i else 0) for _, p, o in test for i in range(3)]
    for b in range(10):
        inbin = [(p, y) for p, y in pairs if min(int(p * 10), 9) == b]
        if not inbin:
            bins.append({"low": b / 10, "n": 0})
            continue
        n, k = len(inbin), sum(y for _, y in inbin)
        mp = sum(p for p, _ in inbin) / n
        wl, wh = wilson(k, n)
        bins.append({"low": b / 10, "n": n, "mean_chance": mp, "share": k / n, "wilson": [wl, wh],
                     "reading": "too few" if n < 30 else "below its chance" if wh < mp else
                     "above its chance" if wl > mp else "no difference"})
    return {"best": [w, lam], "grid": {k: round(v, 5) for k, v in sorted(grid.items())},
            "n_train": len(train), "n_test": len(test), "freq_train": freq,
            "brier_model": mean_brier(test), "brier_b": sum(brier(freq, o) for _, _, o in test) / len(test),
            "brier_third": sum(brier(third, o) for _, _, o in test) / len(test),
            "gap_vs_b": sum(diffs) / len(diffs), "ci": [lo, hi], "passes": hi < 0,
            "most_likely_hit": sum(1 for _, p, o in test if max(range(3), key=lambda i: p[i]) == o) / len(test),
            "test_freq": [sum(1 for _, _, o in test if o == i) / len(test) for i in range(3)],
            "calibration": bins}


def backtest(data: dict) -> dict:
    return {name: backtest_series(name, data[sid]) for name, sid in P.SERIES.items()}


def main(argv=None) -> int:
    from . import econ_data
    res = backtest(econ_data.load())
    Path(P.BACKTEST).write_text(json.dumps(res, indent=1, sort_keys=True))
    for name, r in res.items():
        print(name, {k: v for k, v in r.items() if k not in ("grid", "calibration")})
    return 0 if all(r["passes"] for r in res.values()) else 1


if __name__ == "__main__":
    raise SystemExit(main())
