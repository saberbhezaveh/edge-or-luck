"""Say the day's football post: a forecast one day, a result the next.

    python -m analysis.directory.football_post

Run after the daily workflow `football` has put the pages up. The words are fixed
here (approved by the owner, 2026-12-27) and nothing is written freely. At most
one football post a day (UTC); the kind alternates with the last one that was
said; a kind with nothing to say yields to the other; a day with nothing says
nothing. A dry run unless `DIRECTORY_POST` is `live`. Dev.to gets no football
post of its own (a weekly summary is a separate job).
"""
from __future__ import annotations

import datetime as dt
import sys
from typing import Mapping

from . import football_live as L
from . import football_plan as P
from . import links, post, posts, publish_study

SITE = "https://qoirot.com/"
LEAGUES = {"en.1": "Premier League", "de.1": "Bundesliga", "es.1": "La Liga",
           "it.1": "Serie A", "fr.1": "Ligue 1"}
AHEAD = (1, 6)                  # a forecast is said for a match 1 to 6 days ahead
PREFIX = {"forecast": "fpost-", "result": "fresult-"}
BLUESKY = 300


def page_url(f: Mapping) -> str:
    return "{}football/{}.html".format(SITE, f["id"])


def _day(f: Mapping) -> str:
    d = dt.date.fromisoformat(f["date"])
    return "{} {} {}".format(d.strftime("%a"), d.day, d.strftime("%b"))


def _short(name: str, cap: int = None) -> str:
    n = L._short(name)
    return n if not cap or len(n) <= cap else n[:cap].rstrip()


def _scored(kept) -> int:
    return L.scoreboard(kept)["scored"]


def forecast_text(f: Mapping, scored: int, where: str, bluesky: bool = False) -> str:
    home, away = _short(f["home"]), _short(f["away"])
    chances = "Our chances: {} {} \u00b7 draw {} \u00b7 {} {}".format(
        home, L._pct(f["probs"][0]), L._pct(f["probs"][1]), away, L._pct(f["probs"][2]))
    lines = ["FORECAST \u00b7 {} \u00b7 {}".format(LEAGUES[f["league"]], _day(f)),
             "{} vs {}".format(home, away), chances,
             "Made before the match, never edited.",
             "Skill or luck? {} of {} scored.".format(scored, P.FEWEST_LIVE),
             "Full analysis" if bluesky else "Sources and full analysis: {}".format(where),
             "A statistical forecast, not betting advice."]
    text = "\n".join(lines)
    if bluesky and len(text) > BLUESKY:         # a fixed order of what yields first
        del lines[3]
        text = "\n".join(lines)
    return text


def _said_line(f: Mapping) -> str:
    fav = L._favourite(f)
    name = [_short(f["home"]), "draw", _short(f["away"])][fav]
    happened = F_OUT.index(f["result"]["outcome"])
    ending = "It happened." if fav == happened else \
        "It did not happen: it ended {}.".format(
            ["a home win", "a draw", "an away win"][happened])
    return "We said: {} {}. {}".format(name, L._pct(f["probs"][fav]), ending)


F_OUT = ("home", "draw", "away")


def result_text(f: Mapping, scored: int, where: str, bluesky: bool = False,
                earlier: str = "") -> str:
    """`earlier` is the address of the forecast post on this platform, if it has one."""
    r = f["result"]
    lines = ["RESULT \u00b7 {}".format(LEAGUES[f["league"]]),
             "{} {}-{} {}".format(_short(f["home"]), r["ft"][0], r["ft"][1], _short(f["away"])),
             _said_line(f),
             "Score for this match: {:.2f} (lower is better)".format(r["brier"]),
             "Skill or luck? {} of {} scored.".format(scored, P.FEWEST_LIVE)]
    if earlier:
        lines.append("Forecast post" if bluesky else "Forecast post: {}".format(earlier))
    lines.append("Details" if bluesky else "Details: {}".format(where))
    return "\n".join(lines)


class Post:
    """One post, forecast or result, in the shape `publish_study.say` wants."""
    POLL = ()
    SKIP = ("devto",)
    NO_LINKS = True

    def __init__(self, kind: str, f: Mapping, scored: int, earlier: Mapping = None):
        """`earlier`: platform -> address of the forecast post (for a result post)."""
        self.kind, self.f, self.scored = kind, f, scored
        self.earlier = dict(earlier or {}) if kind == "result" else {}
        self.ID = PREFIX[kind] + f["id"]
        self.MARKER = "FORECAST" if kind == "forecast" else "RESULT"
        links_ = [(("Full analysis" if kind == "forecast" else "Details"), page_url(f))]
        if self.earlier.get("bluesky"):
            links_.append(("Forecast post", self.earlier["bluesky"]))
        self.BLUESKY_LINKS = tuple(links_)

    def article_url(self) -> str:
        return page_url(self.f)

    def cover_url(self) -> str:
        path = L.chart_path(self.f) if self.kind == "forecast" else L.result_path(self.f)
        return "{}data/directory/charts/{}/chart.png".format(posts.RAW, path.parent.name)

    def images(self, result=None):
        path = L.chart_path(self.f) if self.kind == "forecast" else L.result_path(self.f)
        home, away = _short(self.f["home"]), _short(self.f["away"])
        if self.kind == "forecast":
            alt = "Our forecast for {} vs {}: {}, draw {}, {}.".format(
                home, away, L._pct(self.f["probs"][0]), L._pct(self.f["probs"][1]),
                L._pct(self.f["probs"][2]))
        else:
            r = self.f["result"]
            alt = "Result: {} {}-{} {}. {}".format(home, r["ft"][0], r["ft"][1], away,
                                                    _said_line(self.f))
        return [(self.ID, path.read_bytes(), alt)]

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
    """(kind, utc date) of the latest football post that was said, or None."""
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
    """The post for today, or None."""
    last = _last(held)
    if last and last[1] >= today:
        return None                                 # one a day
    n = _scored(kept)
    lo, hi = AHEAD
    forecasts = sorted(
        [f for f in kept if f["result"] is None and not _said(held, PREFIX["forecast"] + f["id"])
         and lo <= (dt.date.fromisoformat(f["date"]) - today).days <= hi],
        key=lambda f: (-max(f["probs"]), f["id"]))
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
            return Post(kind, f, n, _forecast_posts(held, f) if kind == "result" else None)
    return None


def _forecast_posts(held: Mapping, f: Mapping) -> dict:
    """Where the forecast of this match was said, platform by platform."""
    said = (held.get("runs") or {}).get(PREFIX["forecast"] + f["id"]) or {}
    return {p: rec["url"] for p, rec in said.items() if rec.get("id") and rec.get("url")}


def main(argv=None) -> int:
    from analysis.directory import visibility
    if not visibility.SPORTS_PUBLIC:
        print("sports forecasts are not said")
        return 0
    today = dt.datetime.now(dt.timezone.utc).date()
    kept = L.load()
    held = links.load()
    one = pick(kept, held, today)
    if one is None:
        print("no football post today")
        return 0
    print("{}: due".format(one.ID))
    publish_study.say(None, live=post.is_live(), study=one)
    return 0


if __name__ == "__main__":
    sys.exit(main())
