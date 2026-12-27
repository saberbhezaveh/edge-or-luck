"""The current season, read from football-data.org (free plan).

    python -m analysis.directory.football_current     # check the source, write counts only

The rows are used in memory. They are not written to the repository (see
`football_plan.LIVE_*`); `source-check.json` holds counts and club names only.
A club whose name matches no club of the history is reported and its matches
get no forecast (it has no history under that name); nothing is guessed.
"""
from __future__ import annotations

import json
import os
import urllib.request
from datetime import date
from pathlib import Path

from . import football as F
from . import football_plan as P


def season_year(today: date) -> int:
    return today.year if today.month >= 7 else today.year - 1


def fetch(league: str, year: int, token: str) -> list[dict]:
    url = P.LIVE_API.format(code=P.LIVE_CODES[league], year=year)
    req = urllib.request.Request(url, headers={"X-Auth-Token": token})
    with urllib.request.urlopen(req, timeout=30) as r:
        return rows_from(json.load(r), league, year)


def rows_from(raw: dict, league: str, year: int) -> list[dict]:
    """Our row format from the API's reply. A reply of another shape stops the run."""
    if "matches" not in raw:
        raise ValueError("the reply has no 'matches'")
    out = []
    for m in raw["matches"]:
        ft = None
        if m["status"] == "FINISHED":
            full = m["score"]["fullTime"]
            if isinstance(full.get("home"), int) and isinstance(full.get("away"), int):
                ft = [full["home"], full["away"]]
        out.append({"date": m["utcDate"][:10], "home": m["homeTeam"]["name"],
                    "away": m["awayTeam"]["name"], "ft": ft, "status": m["status"],
                    "season": F.season_name(year), "league": league})
    return out


def _history_keys(rows: list[dict], season: str) -> dict:
    keys = {}
    for r in rows:
        if r["season"] == season:
            continue
        for t in (r["home"], r["away"]):
            keys[F.club_key(t)] = t
    return keys


def rename(live: list[dict], history: list[dict], season: str) -> tuple[list[dict], list[str]]:
    """Give each club of the live rows the name it has in the history. Returns
    the rows and the names that matched nothing."""
    keys = _history_keys(history, season)
    unmatched = set()

    def name(t: str) -> str:
        t = P.ALIASES.get(t, t)
        k = F.club_key(t)
        if k in keys:
            return keys[k]
        unmatched.add(t)
        return t

    return [dict(r, home=name(r["home"]), away=name(r["away"])) for r in live], sorted(unmatched)


def merged(data: dict, today: date, fetcher=fetch, token: str = None) -> tuple[dict, dict]:
    """The history with the current season replaced by the live rows, and a report."""
    token = token or os.environ.get(P.LIVE_TOKEN_ENV)
    year, season = season_year(today), F.season_name(season_year(today))
    out, report = {}, {}
    for lg, rows in data.items():
        if not token:
            out[lg] = rows
            report[lg] = {"live": False, "why": "no token"}
            continue
        live = fetcher(lg, year, token)
        live, unmatched = rename(live, rows, season)
        out[lg] = [r for r in rows if r["season"] != season] + live
        played = [r["date"] for r in live if r["ft"] is not None]
        late = {}
        for r in F.overdue(out[lg], today):
            late[r.get("status", "none")] = late.get(r.get("status", "none"), 0) + 1
        report[lg] = {"live": True, "matches": len(live), "finished": len(played),
                      "last_finished": max(played) if played else None,
                      "stale": F.stale(out[lg], today), "overdue_by_status": late,
                      "unmatched_clubs": unmatched}
    return out, report


def main(argv=None) -> int:
    today = date.today()
    data = F.load()
    _, report = merged(data, today)
    Path(P.SOURCE_CHECK).write_text(json.dumps(
        {"checked": today.isoformat(), "credit": P.LIVE_CREDIT, "leagues": report},
        indent=1, sort_keys=True))
    print(json.dumps(report, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
