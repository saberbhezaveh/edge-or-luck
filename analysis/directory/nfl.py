"""NFL: an Elo rating, walk-forward, scored on past seasons.

Everything fixed in `docs/preregistration-nfl.md` and `nfl_plan.py`.

    python -m analysis.directory.nfl          # refresh the copy, run the backtest
"""
from __future__ import annotations

import csv
import io
import json
import math
import random
import urllib.request
from datetime import date
from pathlib import Path

from . import nfl_plan as P


def parse(text: str) -> list:
    """Rows of the nflverse games file as {season, date, week, type, home, away, ft, neutral, ml}."""
    out = []
    for r in csv.DictReader(io.StringIO(text)):
        def team(x):
            return P.CODES.get(x, x)

        def num(x):
            try:
                return int(float(x))
            except ValueError:
                return None
        h, a = num(r["home_score"]), num(r["away_score"])
        ml = [num(r.get("home_moneyline") or ""), num(r.get("away_moneyline") or "")]
        out.append({"id": r["game_id"], "season": int(r["season"]), "date": r["gameday"],
                    "week": int(r["week"]), "type": r["game_type"],
                    "home": team(r["home_team"]), "away": team(r["away_team"]),
                    "ft": [h, a] if h is not None and a is not None else None,
                    "neutral": r["location"] == "Neutral",
                    "ml": ml if None not in ml else None})
    return sorted(out, key=lambda g: (g["date"], g["id"]))


def fetch(opener=urllib.request.urlopen) -> list:
    req = urllib.request.Request(P.SOURCE, headers={"User-Agent": "qoirot-forecasts"})
    with opener(req, timeout=60) as reply:
        return parse(reply.read().decode("utf-8"))


def load(path: str = None) -> list:
    return json.loads(Path(path or P.RESULTS).read_text())


def keep_finished(rows: list, current: int) -> list:
    """The compact copy that is committed: finished seasons only."""
    return [g for g in rows if g["season"] < current]


def refresh(today: date = None, path: str = None, opener=urllib.request.urlopen) -> list:
    """Today's full list, and the compact copy of finished seasons updated on disk."""
    today = today or date.today()
    rows = fetch(opener)
    current = today.year if today.month >= 3 else today.year - 1
    Path(path or P.RESULTS).parent.mkdir(parents=True, exist_ok=True)
    Path(path or P.RESULTS).write_text(json.dumps(keep_finished(rows, current), separators=(",", ":")))
    return rows


class Elo:
    def __init__(self, k: float, hfa: float, mov: bool):
        self.k, self.hfa, self.mov = k, hfa, mov
        self.r: dict = {}
        self.season = None

    def rating(self, team: str) -> float:
        return self.r.get(team, P.START)

    def new_season(self, season: int) -> None:
        if self.season is not None and season != self.season:
            for t in self.r:
                self.r[t] = P.START + (1 - P.REGRESS) * (self.r[t] - P.START)
        self.season = season

    def edge(self, g: dict) -> float:
        return self.rating(g["home"]) + (0 if g["neutral"] else self.hfa) - self.rating(g["away"])

    def chance(self, g: dict) -> float:
        return 1 / (1 + 10 ** (-self.edge(g) / 400))

    def add(self, g: dict) -> None:
        """Move the ratings after a played game."""
        h, a = g["ft"]
        d = self.edge(g)
        p = 1 / (1 + 10 ** (-d / 400))
        result = 1.0 if h > a else 0.0 if h < a else 0.5
        mult = 1.0
        if self.mov and h != a:
            win_edge = d if h > a else -d
            mult = math.log(abs(h - a) + 1) * 2.2 / (0.001 * win_edge + 2.2)
        shift = self.k * mult * (result - p)
        self.r[g["home"]] = self.rating(g["home"]) + shift
        self.r[g["away"]] = self.rating(g["away"]) - shift


def result_of(g: dict) -> float:
    h, a = g["ft"]
    return 1.0 if h > a else 0.0 if h < a else 0.5


def walk(rows: list, k: float, hfa: float, mov: bool, seasons) -> list:
    """(game, chance before it, result) for every played game of `seasons`."""
    elo, out = Elo(k, hfa, mov), []
    for g in rows:
        if g["ft"] is None:
            continue
        elo.new_season(g["season"])
        if g["season"] in seasons:
            out.append((g, elo.chance(g), result_of(g)))
        elo.add(g)
    return out


def brier(p: float, y: float) -> float:
    return (p - y) ** 2


def mean_brier(scored: list) -> float:
    return sum(brier(p, y) for _, p, y in scored) / len(scored)


def market(g: dict):
    """The betting line's chance of a home win, margin removed, or None."""
    if not g["ml"]:
        return None

    def implied(m):
        return 100 / (m + 100) if m > 0 else -m / (-m + 100)
    ih, ia = implied(g["ml"][0]), implied(g["ml"][1])
    return ih / (ih + ia)


def bootstrap_ci(diffs: list) -> tuple:
    rnd = random.Random(P.SEED)
    n = len(diffs)
    means = sorted(sum(diffs[rnd.randrange(n)] for _ in range(n)) / n for _ in range(P.BOOTSTRAP))
    return means[int(0.025 * P.BOOTSTRAP)], means[int(0.975 * P.BOOTSTRAP) - 1]


def backtest(rows: list) -> dict:
    grid = {}
    for k in P.KS:
        for hfa in P.HFAS:
            for mov in P.MOVS:
                grid["{}|{}|{}".format(k, hfa, int(mov))] = mean_brier(
                    walk(rows, k, hfa, mov, set(P.TRAIN)))
    best = min(grid, key=lambda s: (grid[s], s))
    k, hfa, mov = best.split("|")
    k, hfa, mov = float(k), float(hfa), bool(int(mov))
    train = walk(rows, k, hfa, mov, set(P.TRAIN))
    base_b = sum(y for _, _, y in train) / len(train)
    test = walk(rows, k, hfa, mov, set(P.TEST))
    diffs = [brier(p, y) - brier(base_b, y) for _, p, y in test]
    lo, hi = bootstrap_ci(diffs)
    both = [(g, p, y) for g, p, y in test if market(g) is not None]
    res = {"grid": {s: round(v, 5) for s, v in sorted(grid.items())}, "best": [k, hfa, mov],
           "base_b": base_b, "n_test": len(test), "brier_model": mean_brier(test),
           "brier_half": sum(brier(0.5, y) for _, _, y in test) / len(test),
           "brier_base_b": sum(brier(base_b, y) for _, _, y in test) / len(test),
           "gap_vs_b": sum(diffs) / len(diffs), "ci": [lo, hi], "passes": hi < 0,
           "market": {"n": len(both),
                      "brier_market": sum(brier(market(g), y) for g, _, y in both) / len(both),
                      "brier_model": mean_brier(both)} if both else None,
           "by_season": {str(s): mean_brier([t for t in test if t[0]["season"] == s])
                         for s in P.TEST}}
    return res


def main(argv=None) -> int:
    rows = refresh()
    res = backtest(rows)
    Path(P.BACKTEST).write_text(json.dumps(res, indent=1, sort_keys=True))
    print(json.dumps({k: v for k, v in res.items() if k != "grid"}, indent=1))
    return 0 if res["passes"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
