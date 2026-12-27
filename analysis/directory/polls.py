"""Poll-based chances for two-party races, scored on past elections.

Everything fixed in `docs/preregistration-polls.md` and `polls_plan.py`.

    python -m analysis.directory.polls
"""
from __future__ import annotations

import csv
import io
import json
import math
import random
import urllib.request
from pathlib import Path

from . import polls_plan as P


def parse(text: str) -> list:
    """Two-party (DEM vs REP) polls of the types in scope, margins as Democrat minus Republican."""
    out = []
    for r in csv.DictReader(io.StringIO(text)):
        if r["type_simple"] not in P.TYPES:
            continue
        parties = (r["cand1_party"], r["cand2_party"])
        if sorted(parties) != ["DEM", "REP"]:
            continue
        try:
            sign = 1 if parties[0] == "DEM" else -1
            margin, actual = sign * float(r["margin_poll"]), sign * float(r["margin_actual"])
            days = int(r["time_to_election"])
        except ValueError:
            continue
        out.append({"race": r["race"], "cycle": int(r["cycle"]), "type": r["type_simple"],
                    "location": r["location"], "pollster": r["pollster"], "date": r["polldate"],
                    "days": days, "margin": round(margin, 3), "actual": round(actual, 3)})
    return out


def fetch(opener=urllib.request.urlopen) -> list:
    req = urllib.request.Request(P.SOURCE, headers={"User-Agent": "qoirot-forecasts"})
    with opener(req, timeout=60) as reply:
        return parse(reply.read().decode("utf-8"))


def load(path: str = None) -> list:
    return json.loads(Path(path or P.RESULTS).read_text())


def phi(x: float) -> float:
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def snapshot(polls: list) -> dict:
    """race -> {type, cycle, average, n, actual} for races forecast `HORIZON` days out."""
    by: dict = {}
    for p in polls:
        if P.HORIZON <= p["days"] <= P.HORIZON + P.WINDOW:
            by.setdefault(p["race"], []).append(p)
    out = {}
    for race, ps in by.items():
        if len(ps) < P.MIN_POLLS:
            continue
        w = [0.5 ** ((p["days"] - P.HORIZON) / P.HALF_LIFE) for p in ps]
        out[race] = {"type": ps[0]["type"], "cycle": ps[0]["cycle"], "n": len(ps),
                     "average": sum(wi * p["margin"] for wi, p in zip(w, ps)) / sum(w),
                     "actual": ps[0]["actual"]}
    return out


def sigmas(races: dict) -> dict:
    """RMS error of the poll average by type, from training races; pooled for thin types."""
    train = [r for r in races.values() if r["cycle"] in P.TRAIN]
    pooled = math.sqrt(sum((r["actual"] - r["average"]) ** 2 for r in train) / len(train))
    out = {"pooled": pooled}
    for t in P.TYPES:
        mine = [r for r in train if r["type"] == t]
        out[t] = (math.sqrt(sum((r["actual"] - r["average"]) ** 2 for r in mine) / len(mine))
                  if len(mine) >= P.FEWEST_TYPE else pooled)
        out["n_" + t] = len(mine)
    return out


def chance(r: dict, sig: dict) -> float:
    return phi(r["average"] / sig[r["type"]])


def wilson(k: int, n: int) -> tuple:
    p, z = k / n, 1.96
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


def bootstrap_ci(diffs: list) -> tuple:
    rnd = random.Random(P.SEED)
    n = len(diffs)
    means = sorted(sum(diffs[rnd.randrange(n)] for _ in range(n)) / n for _ in range(P.BOOTSTRAP))
    return means[int(0.025 * P.BOOTSTRAP)], means[int(0.975 * P.BOOTSTRAP) - 1]


def backtest(polls: list) -> dict:
    races = snapshot(polls)
    sig = sigmas(races)
    train = [r for r in races.values() if r["cycle"] in P.TRAIN]
    led = [(r["average"] > 0) == (r["actual"] > 0) for r in train if r["average"] != 0]
    p_lead = sum(led) / len(led)
    test = [r for r in races.values() if r["cycle"] in P.TEST]

    def base_b(r):
        return 0.5 if r["average"] == 0 else (p_lead if r["average"] > 0 else 1 - p_lead)
    rows = [(chance(r, sig), base_b(r), 1.0 if r["actual"] > 0 else 0.0, r) for r in test]
    sq = lambda p, y: (p - y) ** 2                                      # noqa: E731
    diffs = [sq(p, y) - sq(b, y) for p, b, y, _ in rows]
    lo, hi = bootstrap_ci(diffs)
    bins = []
    for i in range(10):
        inbin = [(p, y) for p, _, y, _ in rows if min(int(p * 10), 9) == i]
        if not inbin:
            bins.append({"low": i / 10, "n": 0})
            continue
        k, n = sum(y for _, y in inbin), len(inbin)
        wl, wh = wilson(int(k), n)
        mp = sum(p for p, _ in inbin) / n
        bins.append({"low": i / 10, "n": n, "mean_chance": mp, "share_dem": k / n,
                     "wilson": [wl, wh],
                     "reading": "too few" if n < P.FEWEST_TYPE else
                     "below its chance" if wh < mp else "above its chance" if wl > mp else "no difference"})
    by_type = {}
    for t in P.TYPES:
        mine = [(p, b, y) for p, b, y, r in rows if r["type"] == t]
        if mine:
            by_type[t] = {"n": len(mine), "brier_model": sum(sq(p, y) for p, _, y in mine) / len(mine),
                          "brier_b": sum(sq(b, y) for _, b, y in mine) / len(mine)}
    err = [r["actual"] - r["average"] for r in test]
    return {"n_train": len(train), "n_test": len(rows), "sigma": sig, "p_leader_wins": p_lead,
            "brier_model": sum(sq(p, y) for p, _, y, _ in rows) / len(rows),
            "brier_half": sum(sq(0.5, y) for _, _, y, _ in rows) / len(rows),
            "brier_b": sum(sq(b, y) for _, b, y, _ in rows) / len(rows),
            "gap_vs_b": sum(diffs) / len(diffs), "ci": [lo, hi], "passes": hi < 0,
            "hard_call_correct": sum((p > 0.5) == (y == 1.0) for p, _, y, _ in rows) / len(rows),
            "test_error_mean": sum(err) / len(err),
            "test_error_rms": math.sqrt(sum(e * e for e in err) / len(err)),
            "by_type": by_type, "calibration": bins,
            "by_cycle": {str(c): sum(1 for r in test if r["cycle"] == c) for c in P.TEST}}


def main(argv=None) -> int:
    polls = fetch()
    Path(P.RESULTS).parent.mkdir(parents=True, exist_ok=True)
    Path(P.RESULTS).write_text(json.dumps(polls, separators=(",", ":")))
    res = backtest(polls)
    Path(P.BACKTEST).write_text(json.dumps(res, indent=1, sort_keys=True))
    print(json.dumps({k: v for k, v in res.items() if k != "calibration"}, indent=1))
    return 0 if res["passes"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
