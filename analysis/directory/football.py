"""Football: read results (openfootball, public domain), forecast, backtest.

Everything fixed in `docs/preregistration-football.md` and `football_plan.py`.
Only matches of earlier days are used for a match (no look-ahead).
"""
from __future__ import annotations

import json
import math
import random
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path

from . import football_plan as P

OUTCOMES = ("home", "draw", "away")


def season_name(y: int) -> str:
    return f"{y}-{str(y + 1)[2:]}"


def seasons_to(today: date) -> list[str]:
    last = today.year if today.month >= 7 else today.year - 1
    return [season_name(y) for y in range(P.FIRST_SEASON, last + 1)]


def fetch(league: str, season: str) -> list[dict]:
    url = P.RAW.format(season=season, league=league)
    with urllib.request.urlopen(url, timeout=30) as r:
        raw = json.load(r)
    out = []
    for m in raw.get("matches", []):
        sc = m.get("score")
        # A played match has {"ft": [h, a], ...}. Anything else (nothing, or a bare
        # [0, 0] placeholder) is a match without a result.
        ft = sc.get("ft") if isinstance(sc, dict) else None
        out.append({
            "date": m["date"], "home": m["team1"], "away": m["team2"],
            "ft": list(ft) if ft else None, "season": season, "league": league,
        })
    return out


_STOP = frozenset("""fc afc bc calcio cf sc ac as ss us ssc sv fsv tsg vfl vfb sk rc rcd ud cd ca osc
og ogc sco ec de 1. 04 05 96 98 09 1899 1900 1901 1904 1907 1909 1912 1913 1919 1920 1846 1848
1860""".split())


def club_key(name: str) -> str:
    """A club's name without the legal tags and numbers that change between seasons."""
    import re
    import unicodedata
    t = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    return " ".join(x for x in re.split(r"[^a-z0-9.]+", t) if x and x not in _STOP)


def canonical(data: dict) -> dict:
    """One name per club in each league: the name used in its latest season.

    Names that differ only by tags (`Atalanta` / `Atalanta BC`) are one club. Two
    names that appear in the same season are never merged. Pure and deterministic:
    the same data always gives the same names."""
    out = {}
    for lg, rows in data.items():
        seasons: dict = {}
        for r in rows:
            for t in (r["home"], r["away"]):
                seasons.setdefault(t, set()).add(r["season"])
        groups: dict = {}
        for t in seasons:
            groups.setdefault(club_key(t), []).append(t)
        rename = {}
        for names in groups.values():
            if len(names) < 2:
                continue
            seen = [s for t in names for s in seasons[t]]
            if len(seen) != len(set(seen)):
                continue                    # two names in one season: not the same club
            newest = max(names, key=lambda t: max(seasons[t]))
            for t in names:
                rename[t] = newest
        out[lg] = [dict(r, home=rename.get(r["home"], r["home"]),
                        away=rename.get(r["away"], r["away"])) for r in rows]
    return out


def refresh(path: str = P.STORE, today: date | None = None) -> dict:
    today = today or date.today()
    data = {}
    for lg in P.LEAGUES:
        rows = []
        for s in seasons_to(today):
            try:
                rows += fetch(lg, s)
            except urllib.error.HTTPError as err:
                if err.code != 404:
                    raise           # only a file that does not exist is skipped, nothing else
        data[lg] = rows
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps(data, separators=(",", ":"), sort_keys=True))
    return canonical(data)


def load(path: str = P.STORE) -> dict:
    return canonical(json.loads(Path(path).read_text()))


def stale(rows: list, today: date) -> bool:
    """True if the data is missing results: some match dated more than
    STALE_AFTER_DAYS ago still has no score. A break in the calendar is not stale."""
    return bool(overdue(rows, today))


def overdue(rows: list, today: date) -> list:
    """Matches dated more than STALE_AFTER_DAYS ago, with no score, whose status
    does not say they were called off."""
    limit = (today - timedelta(days=P.STALE_AFTER_DAYS)).isoformat()
    current = season_name(today.year if today.month >= 7 else today.year - 1)
    return [r for r in rows if r["season"] == current and r["ft"] is None
            and r["date"] < limit and r.get("status") not in P.EXCUSED_STATUSES]


def _days(a: str, b: str) -> int:
    return (date.fromisoformat(a) - date.fromisoformat(b)).days


def _poisson(lam: float) -> list[float]:
    p = [math.exp(-lam)]
    for g in range(1, P.MAX_GOALS + 1):
        p.append(p[-1] * lam / g)
    return p


def result_probs(lh: float, la: float) -> tuple[float, float, float]:
    ph, pa = _poisson(lh), _poisson(la)
    h = d = a = 0.0
    for i, x in enumerate(ph):
        for j, y in enumerate(pa):
            v = x * y
            if i > j:
                h += v
            elif i == j:
                d += v
            else:
                a += v
    s = h + d + a
    return h / s, d / s, a / s


class League:
    """Past matches of one league, played in date order."""

    def __init__(self, half_life: float, k: float):
        self.hl, self.k = half_life, k
        self.past: dict[str, list[tuple[str, float, float, bool]]] = {}
        self.n = 0
        self.gh = 0.0
        self.ga = 0.0

    def averages(self) -> tuple[float, float]:
        if self.n < P.FEWEST_LEAGUE_MATCHES:
            return P.HOME_DEFAULT, P.AWAY_DEFAULT
        return self.gh / self.n, self.ga / self.n

    def matches_of(self, team: str) -> int:
        return len(self.past.get(team, ()))

    def strength(self, team: str, day: str, mu_for: float, mu_against: float,
                 home: bool) -> tuple[float, float]:
        """(attack, defence) of a team at a date: weighted goals against what
        an average team would have scored or conceded in the same matches."""
        sf = se_f = sa = se_a = 0.0
        for d, gf, ga, was_home in self.past.get(team, ()):
            w = 0.5 ** (_days(day, d) / self.hl)
            # average team at that venue: home side scores mu_h, away side mu_a
            exp_f, exp_a = (self._mh, self._ma) if was_home else (self._ma, self._mh)
            sf += w * gf
            se_f += w * exp_f
            sa += w * ga
            se_a += w * exp_a
        m, k = P.M, self.k
        return (sf + k * m) / (se_f + k * m), (sa + k * m) / (se_a + k * m)

    def forecast(self, day: str, home: str, away: str) -> tuple[float, float, float]:
        self._mh, self._ma = self.averages()
        ah, dh = self.strength(home, day, self._mh, self._ma, True)
        aa, da = self.strength(away, day, self._ma, self._mh, False)
        return result_probs(self._mh * ah * da, self._ma * aa * dh)

    def add(self, day: str, home: str, away: str, ft) -> None:
        gh, ga = ft
        self.past.setdefault(home, []).append((day, gh, ga, True))
        self.past.setdefault(away, []).append((day, ga, gh, False))
        self.n += 1
        self.gh += gh
        self.ga += ga


def outcome(ft) -> int:
    return 0 if ft[0] > ft[1] else (1 if ft[0] == ft[1] else 2)


def brier(p, o: int) -> float:
    return sum((p[i] - (1.0 if i == o else 0.0)) ** 2 for i in range(3))


def logscore(p, o: int) -> float:
    return -math.log(max(p[o], 1e-12))


def walk(rows: list[dict], half_life: float, k: float):
    """Yield (row, probs) for every played match, each forecast from earlier days only."""
    lg = League(half_life, k)
    rows = sorted(rows, key=lambda r: r["date"])
    i = 0
    while i < len(rows):
        j = i
        while j < len(rows) and rows[j]["date"] == rows[i]["date"]:
            j += 1
        day = rows[i]["date"]
        batch = rows[i:j]
        for r in batch:
            if r["ft"] is None:
                continue
            ok = (lg.matches_of(r["home"]) >= P.FEWEST_TEAM_MATCHES and
                  lg.matches_of(r["away"]) >= P.FEWEST_TEAM_MATCHES)
            yield r, (lg.forecast(day, r["home"], r["away"]) if ok else None)
        for r in batch:                 # a day's results enter only after the whole day
            if r["ft"] is not None:
                lg.add(day, r["home"], r["away"], r["ft"])
        i = j


def frequencies(data: dict, seasons) -> tuple[float, float, float]:
    c = [0, 0, 0]
    for rows in data.values():
        for r in rows:
            if r["season"] in seasons and r["ft"]:
                c[outcome(r["ft"])] += 1
    t = sum(c)
    return tuple(x / t for x in c)


def scores(data: dict, seasons, half_life, k, base_b) -> list[tuple[float, float, float, float]]:
    """Per scored match: (model Brier, A Brier, B Brier, model log score)."""
    out = []
    third = (1 / 3, 1 / 3, 1 / 3)
    for rows in data.values():
        for r, p in walk(rows, half_life, k):
            if p is None or r["season"] not in seasons:
                continue
            o = outcome(r["ft"])
            out.append((brier(p, o), brier(third, o), brier(base_b, o), logscore(p, o)))
    return out


def bootstrap_ci(diffs: list[float]) -> tuple[float, float]:
    rnd = random.Random(P.SEED)
    n = len(diffs)
    means = sorted(sum(diffs[rnd.randrange(n)] for _ in range(n)) / n for _ in range(P.BOOTSTRAP))
    return means[int(0.025 * P.BOOTSTRAP)], means[int(0.975 * P.BOOTSTRAP) - 1]


def backtest(data: dict) -> dict:
    base_b = frequencies(data, P.TRAIN)
    grid = {}
    for hl in P.HALF_LIVES:
        for k in P.KS:
            s = scores(data, P.TRAIN, hl, k, base_b)
            grid[(hl, k)] = sum(x[0] for x in s) / len(s)
    best = min(grid, key=grid.get)
    t = scores(data, P.TEST, best[0], best[1], base_b)
    n = len(t)
    diffs = [x[0] - x[2] for x in t]
    lo, hi = bootstrap_ci(diffs)
    return {
        "best": best, "grid": {f"{a}/{b}": v for (a, b), v in grid.items()},
        "n_test": n,
        "brier_model": sum(x[0] for x in t) / n,
        "brier_third": sum(x[1] for x in t) / n,
        "brier_base_b": sum(x[2] for x in t) / n,
        "log_model": sum(x[3] for x in t) / n,
        "diff_vs_b": sum(diffs) / n, "ci": (lo, hi),
        "base_b": base_b,
        "passes": hi < 0,
    }


def main(argv=None) -> int:
    import sys
    args = (argv if argv is not None else sys.argv[1:]) or ["backtest"]
    if args[0] == "refresh":
        data = refresh()
        print({k: len(v) for k, v in data.items()})
        return 0
    data = load()
    res = backtest(data)
    Path("data/football/backtest.json").write_text(json.dumps(res, indent=1, sort_keys=True, default=list))
    print(json.dumps(res, indent=1, default=list))
    return 0 if res["passes"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
