"""Simulated traders through the directory's inspection, as a control.

Written in `docs/preregistration-null-benchmark.md`. Nothing here touches the
network, and every trader is made from a seeded generator and nothing else.
"""
import datetime as dt
import json
import math
import random
import sys
from pathlib import Path
from typing import Callable, List, Mapping

from analysis.directory import null_plan as plan, polymarket
from engine.pairing import BUY, SELL, Fill

ROOT = Path(__file__).resolve().parents[2]


def _when(rng: random.Random) -> dt.datetime:
    return plan.START + dt.timedelta(minutes=rng.randrange(plan.SPREAD_DAYS * 1440))


def _hold(rng: random.Random, at: dt.datetime) -> dt.datetime:
    low, high = plan.HOLD_DAYS
    return at + dt.timedelta(days=rng.randint(low, high),
                             minutes=rng.randrange(1440))


def _position(rng, kind: str, number: int, fills: List[Fill]) -> None:
    low, high = plan.FAVOURITE_PRICE if kind == "favourites" else plan.PRICE
    price = round(rng.uniform(low, high), 3)
    chance = price
    if kind == "skilled":
        chance = min(price + plan.SKILL_EDGE, plan.HIGHEST_WIN)
    wins = rng.random() < chance
    at = _when(rng)
    end = _hold(rng, at)
    token = "p{}".format(number)
    fills.append(Fill(token, at, BUY, plan.SHARES, price))
    if kind == "disposition" and wins:
        # Sold halfway to settlement; a loser is never sold and never settles.
        fills.append(Fill(token, at + (end - at) / 2, SELL, plan.SHARES,
                          round(price + (1 - price) / 2, 3)))
    elif kind == "disposition":
        return
    else:
        fills.append(Fill(token, end, SELL, plan.SHARES, 1.0 if wins else 0.0))
    if kind == "both_sides":
        other = "q{}".format(number)
        fills.append(Fill(other, at, BUY, plan.SHARES, round(1 - price, 3)))
        fills.append(Fill(other, end, SELL, plan.SHARES, 0.0 if wins else 1.0))


def trader(rng: random.Random, kind: str, positions: int) -> List[Fill]:
    fills: List[Fill] = []
    for number in range(positions):
        _position(rng, kind, number, fills)
    return fills


def wilson(passed: int, of: int, z: float = plan.Z):
    """The 95% interval of a share."""
    if of == 0:
        return 0.0, 1.0
    p = passed / of
    d = 1 + z * z / of
    centre = (p + z * z / (2 * of)) / d
    half = z * math.sqrt(p * (1 - p) / of + z * z / (4 * of * of)) / d
    return max(0.0, centre - half), min(1.0, centre + half)


def run(per_kind: int = plan.PER_KIND, judge: Callable = polymarket.judge,
        seed: int = plan.SEED) -> Mapping:
    out = {"seed": seed, "per_kind": per_kind, "kinds": {}}
    for index, kind in enumerate(plan.KINDS):
        rng = random.Random("{}-{}".format(seed, kind))
        passed = ungraded = broke = 0
        for number in range(per_kind):
            size = plan.POSITIONS[number % len(plan.POSITIONS)]
            told = judge(trader(rng, kind, size))
            if told.get("broke"):
                broke += 1
            elif told.get("left_open_too_much"):
                ungraded += 1
            elif told.get("verdict") == "proven":
                passed += 1
        low, high = wilson(passed, per_kind)
        out["kinds"][kind] = {"traders": per_kind, "passed": passed,
                              "not_graded_for_open_volume": ungraded,
                              "could_not_be_read": broke,
                              "share": round(passed / per_kind, 4),
                              "low": round(low, 4), "high": round(high, 4)}
    out["may_publish"] = all(out["kinds"][k]["high"] <= plan.LARGEST_UPPER
                             for k in plan.RULED)
    return out


def main(argv=None) -> int:
    got = run()
    path = ROOT / plan.OUT
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(got, indent=1, sort_keys=True) + "\n",
                    encoding="utf-8")
    for kind, one in got["kinds"].items():
        print("{:12s} passed {:4d}/{}  share {:.3f}  (95%: {:.3f} to {:.3f})  "
              "not graded {}, unread {}".format(
                  kind, one["passed"], one["traders"], one["share"], one["low"],
                  one["high"], one["not_graded_for_open_volume"],
                  one["could_not_be_read"]))
    print("the rule allows publishing:", got["may_publish"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
