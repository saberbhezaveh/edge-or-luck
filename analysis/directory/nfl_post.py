"""Say the day's NFL post: a forecast one day, a result the next.

    python -m analysis.directory.nfl_post

Run after the daily workflow `football` has put the pages up. The words are fixed
here (approved by the owner, 2026-12-27) and nothing is written freely. At most one
NFL post a day (UTC); the kind alternates with the last one said; a kind with
nothing to say yields to the other; a day with nothing says nothing. Dev.to gets
none. A dry run unless `DIRECTORY_POST` is `live`.
"""
from __future__ import annotations

import datetime as dt
import sys
from typing import Mapping

from . import nfl_live as L
from . import nfl_plan as P
from . import links, post, posts, publish_study

SITE = "https://qoirot.com/"
AHEAD = (1, 6)
PREFIX = {"forecast": "npost-", "result": "nresult-"}
BLUESKY = 300


def page_url(f: Mapping) -> str:
    return "{}nfl/{}.html".format(SITE, f["id"])


def _pct(p: float) -> str:
    return L._pct(p)


def _fav(f: Mapping) -> str:
    return "home" if f["p_home"] >= 0.5 else "away"


def forecast_text(f: Mapping, scored: int, where: str, bluesky: bool = False) -> str:
    h, a = L.nick(f["home"]), L.nick(f["away"])
    lines = ["FORECAST \u00b7 NFL \u00b7 {}".format(L._day(f)), "{} at {}".format(a, h),
             "Our chances: {} {} \u00b7 {} {}".format(h, _pct(f["p_home"]), a, _pct(1 - f["p_home"]))]
    if f["market"] is not None:
        lines.append("Betting line, for comparison: {} {}".format(h, _pct(f["market"])))
    lines += ["Made before the game, never edited.",
              "Skill or luck? {} of {} scored.".format(scored, P.FEWEST_LIVE),
              "Full analysis" if bluesky else "Sources and full analysis: {}".format(where),
              "A statistical forecast, not betting advice."]
    text = "\n".join(lines)
    if bluesky and len(text) > BLUESKY:            # a fixed order of what yields first
        lines.remove("Made before the game, never edited.")
        text = "\n".join(lines)
    return text


def _said_line(f: Mapping) -> str:
    side = _fav(f)
    name = L.nick(f[side])
    p = f["p_home"] if side == "home" else 1 - f["p_home"]
    won = f["result"]["outcome"]
    if won == side:
        end = "It happened."
    elif won == "tie":
        end = "It did not happen: it ended in a tie."
    else:
        end = "It did not happen: the {} won.".format(L.nick(f[won]))
    return "We said: {} {}. {}".format(name, _pct(p), end)


def result_text(f: Mapping, scored: int, where: str, bluesky: bool = False, earlier: str = "") -> str:
    r = f["result"]
    score = "Score for this game: {:.2f} (lower is better)".format(r["brier"])
    if r["brier_market"] is not None:
        score += "; betting line: {:.2f}".format(r["brier_market"])
    lines = ["RESULT \u00b7 NFL",
             "{} {}-{} {}".format(L.nick(f["away"]), r["ft"][1], r["ft"][0], L.nick(f["home"])),
             _said_line(f), score, "Skill or luck? {} of {} scored.".format(scored, P.FEWEST_LIVE)]
    if earlier:
        lines.append("Forecast post" if bluesky else "Forecast post: {}".format(earlier))
    lines.append("Details" if bluesky else "Details: {}".format(where))
    return "\n".join(lines)


class Post:
    POLL = ()
    SKIP = ("devto",)
    NO_LINKS = True

    def __init__(self, kind: str, f: Mapping, scored: int, earlier: Mapping = None):
        self.kind, self.f, self.scored = kind, f, scored
        self.earlier = dict(earlier or {}) if kind == "result" else {}
        self.ID = PREFIX[kind] + f["id"]
        self.MARKER = "FORECAST" if kind == "forecast" else "RESULT"
        links_ = [(("Full analysis" if kind == "forecast" else "Details"), page_url(f))]
        if self.earlier.get("bluesky"):
            links_.append(("Forecast post", self.earlier["bluesky"]))
        self.BLUESKY_LINKS = tuple(links_)

    def _path(self):
        return L.chart_path(self.f) if self.kind == "forecast" else L.result_path(self.f)

    def article_url(self) -> str:
        return page_url(self.f)

    def cover_url(self) -> str:
        return "{}data/directory/charts/{}/chart.png".format(posts.RAW, self._path().parent.name)

    def images(self, result=None):
        h, a = L.nick(self.f["home"]), L.nick(self.f["away"])
        if self.kind == "forecast":
            alt = "Our forecast for {} at {}: {} {}, {} {}.".format(
                a, h, h, _pct(self.f["p_home"]), a, _pct(1 - self.f["p_home"]))
        else:
            r = self.f["result"]
            alt = "Result: {} {}-{} {}. {}".format(a, r["ft"][1], r["ft"][0], h, _said_line(self.f))
        return [(self.ID, self._path().read_bytes(), alt)]

    def texts(self, result=None) -> Mapping:
        where = page_url(self.f)
        if self.kind == "forecast":
            def make(blue=False, plat=""):
                return forecast_text(self.f, self.scored, where, bluesky=blue)
        else:
            def make(blue=False, plat=""):
                return result_text(self.f, self.scored, where, bluesky=blue,
                                   earlier=self.earlier.get(plat, ""))
        return {"telegram": make(plat="telegram"), "mastodon": make(plat="mastodon"),
                "bluesky": make(True, "bluesky"), "devto": (self.ID, make())}


def _said(held: Mapping, pid: str) -> bool:
    return any(links.record(held, pid, p).get("id") for p in links.PLATFORMS)


def _last(held: Mapping):
    latest = None
    for pid, said in (held.get("runs") or {}).items():
        for kind, prefix in PREFIX.items():
            if pid.startswith(prefix):
                for rec in said.values():
                    at = rec.get("posted_at")
                    if rec.get("id") and at and (latest is None or at > latest[0]):
                        latest = (at, kind)
    return (latest[1], dt.date.fromisoformat(latest[0][:10])) if latest else None


def pick(kept: list, held: Mapping, today: dt.date):
    last = _last(held)
    if last and last[1] >= today:
        return None
    n = L.scoreboard(kept)["scored"]
    lo, hi = AHEAD
    forecasts = sorted(
        [f for f in kept if f["result"] is None and L.chart_path(f).exists()
         and not _said(held, PREFIX["forecast"] + f["id"])
         and lo <= (dt.date.fromisoformat(f["date"]) - today).days <= hi],
        key=lambda f: (-max(f["p_home"], 1 - f["p_home"]), f["id"]))
    results = sorted(
        [f for f in kept if f["result"] and L.result_path(f).exists()
         and _said(held, PREFIX["forecast"] + f["id"])
         and not _said(held, PREFIX["result"] + f["id"])],
        key=lambda f: (f["date"], f["id"]))
    want = "result" if last and last[0] == "forecast" else "forecast"
    pool = {"forecast": forecasts, "result": results}
    for kind in (want, "forecast" if want == "result" else "result"):
        if pool[kind]:
            f = pool[kind][0]
            said = (held.get("runs") or {}).get(PREFIX["forecast"] + f["id"]) or {}
            earlier = {p: r["url"] for p, r in said.items() if r.get("id") and r.get("url")}
            return Post(kind, f, n, earlier if kind == "result" else None)
    return None


def main(argv=None) -> int:
    from analysis.directory import visibility
    if not visibility.SPORTS_PUBLIC:
        print("sports forecasts are not said")
        return 0
    today = dt.datetime.now(dt.timezone.utc).date()
    one = pick(L.load(), links.load(), today)
    if one is None:
        print("no NFL post today")
        return 0
    print("{}: due".format(one.ID))
    publish_study.say(None, live=post.is_live(), study=one)
    return 0


if __name__ == "__main__":
    sys.exit(main())
