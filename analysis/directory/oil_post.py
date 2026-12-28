"""Say the weekly crude oil stocks posts: a forecast when it is made, a result when the week is scored.

    python -m analysis.directory.oil_post

Run after the daily workflow `oil` has put the pages up. The words are fixed here
(approved by the owner, 2026-12-28) and nothing is written freely. At most one forecast
post and one result post per run day; a week that is not scored (equal figures) has no
result post. Telegram gets the long text, Mastodon and Bluesky the short one; Dev.to gets
none. A dry run unless `DIRECTORY_POST` is `live`.
"""
from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path
from typing import Mapping

from . import oil_live as L
from . import oil_plan as P
from . import links, post, posts, publish_study

SITE = "https://qoirot.com/"
PREFIX = {"forecast": "opost-", "result": "oresult-"}
BLUESKY = 300


def page_url(f: Mapping) -> str:
    return "{}{}/{}.html".format(SITE, P.PAGE_DIR, f["id"])


def _pct(p: float) -> str:
    return "{:.0f}%".format(100 * p)


def _week(f: Mapping) -> str:
    d = date.fromisoformat(f["week_end"])
    return "{} {} {}".format(d.strftime("%a"), d.day, d.strftime("%b"))


def _base() -> float:
    return json.loads(Path(P.BACKTEST).read_text())["base_rate_train"]


def forecast_text(f: Mapping, scored: int, where: str, flavour: str) -> str:
    u, n = f["evidence"]
    if flavour == "telegram":
        return "\n".join([
            "FORECAST \u00b7 US crude oil stocks \u00b7 week ending {}".format(_week(f)), "",
            "Will US commercial crude oil stocks (excluding the Strategic Petroleum Reserve; barrels, not a price) be higher than the week before?",
            "", "Our chance of higher: {}".format(_pct(f["p_higher"])),
            "Past frequency: {} \u00b7 Always 50%: 50%".format(_pct(_base())),
            "Same week, last {} years: higher in {} of {}.".format(n, u, n), "",
            "Made before the figure was out, never edited.",
            "Skill or luck? {} of {} scored. The model knows the calendar, not the oil market.".format(scored, P.FEWEST_LIVE),
            "Sources and full analysis: {}".format(where),
            "Data: U.S. Energy Information Administration. Not advice."])
    return "\n".join([
        "FORECAST \u00b7 US crude oil stocks \u00b7 week ending {}".format(_week(f)),
        "Higher than the week before? Our chance: {} (past frequency {}, always 50%: 50%). Same week, last {} years: higher in {} of {}.".format(
            _pct(f["p_higher"]), _pct(_base()), n, u, n),
        "Made before the figure was out. {} of {} scored.".format(scored, P.FEWEST_LIVE),
        "Full analysis: {}".format(where) if flavour == "mastodon" else "Full analysis"])


def result_text(f: Mapping, scored: int, where: str, flavour: str, earlier: str = "") -> str:
    r = f["result"]
    if flavour == "telegram":
        lines = ["RESULT \u00b7 US crude oil stocks \u00b7 week ending {}".format(_week(f)), "",
                 "Stocks went from {} to {} million barrels: {}.".format(L._num(r["prev_figure"]), L._num(r["figure"]), r["outcome"]),
                 "Our chance of higher was {}. Score for this week: {:.3f} (lower is better; always 50%: {:.3f}).".format(
                     _pct(f["p_higher"]), r["brier"], r["brier_half"]), "",
                 "Skill or luck? {} of {} scored. The model knows the calendar, not the oil market.".format(
                     scored, P.FEWEST_LIVE)]
        if earlier:
            lines.append("Forecast: {}".format(earlier))
        lines += ["Sources and full analysis: {}".format(where), "Data: U.S. Energy Information Administration. Not advice."]
        return "\n".join(lines)
    lines = ["RESULT \u00b7 US crude oil stocks \u00b7 week ending {}".format(_week(f)),
             "{} to {} million barrels: {}. Our chance was {}. Score {:.3f} (lower is better; 50%: {:.3f}). {} of {} scored.".format(
                 L._num(r["prev_figure"]), L._num(r["figure"]), r["outcome"], _pct(f["p_higher"]),
                 r["brier"], r["brier_half"], scored, P.FEWEST_LIVE)]
    if earlier and flavour == "mastodon":
        lines.append("Forecast: {}".format(earlier))
    lines.append("Full analysis: {}".format(where) if flavour == "mastodon" else "Full analysis")
    return "\n".join(lines)


class Post:
    POLL = ()
    SKIP = ("devto",)
    LINK_POSTS = True               # name the other platforms' posts, though Dev.to is skipped

    def __init__(self, kind: str, f: Mapping, scored: int, earlier: Mapping = None):
        self.kind, self.f, self.scored = kind, f, scored
        self.earlier = dict(earlier or {}) if kind == "result" else {}
        self.ID = PREFIX[kind] + f["id"]
        from .weekly import links_enabled
        self.NO_LINKS = not links_enabled(links.load(), self.ID)
        self.MARKER = "FORECAST" if kind == "forecast" else "RESULT"
        links_ = [("Full analysis", page_url(f))]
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
        if self.kind == "forecast":
            alt = "Our forecast for US crude oil stocks, week ending {}: chance of higher than the week before {}.".format(
                _week(self.f), _pct(self.f["p_higher"]))
        else:
            r = self.f["result"]
            alt = "Result: US crude oil stocks, week ending {}, went from {} to {} million barrels: {}. Our chance of higher was {}.".format(
                _week(self.f), L._num(r["prev_figure"]), L._num(r["figure"]), r["outcome"], _pct(self.f["p_higher"]))
        return [(self.ID, self._path().read_bytes(), alt)]

    def texts(self, result=None) -> Mapping:
        where = page_url(self.f)
        if self.kind == "forecast":
            def make(flavour, plat=""):
                return forecast_text(self.f, self.scored, where, flavour)
        else:
            def make(flavour, plat=""):
                return result_text(self.f, self.scored, where, flavour, self.earlier.get(plat, ""))
        return {"telegram": make("telegram", "telegram"), "mastodon": make("mastodon", "mastodon"),
                "bluesky": make("bluesky", "bluesky"), "devto": (self.ID, make("telegram"))}


def _said(held: Mapping, pid: str) -> bool:
    return any(links.record(held, pid, p).get("id") for p in links.PLATFORMS)


def due(kept: list, held: Mapping) -> list:
    """The posts to say now: at most one forecast and one result."""
    n = L.scoreboard(kept)["scored"]
    out = []
    forecasts = sorted([f for f in kept if f["result"] is None and L.chart_path(f).exists()
                        and not _said(held, PREFIX["forecast"] + f["id"])], key=lambda f: f["week_end"])
    results = sorted([f for f in kept if f["result"] and f["result"]["scored"] and L.result_path(f).exists()
                      and _said(held, PREFIX["forecast"] + f["id"])
                      and not _said(held, PREFIX["result"] + f["id"])], key=lambda f: f["week_end"])
    if results:
        f = results[0]
        said = (held.get("runs") or {}).get(PREFIX["forecast"] + f["id"]) or {}
        out.append(Post("result", f, n, {p: r["url"] for p, r in said.items() if r.get("id") and r.get("url")}))
    if forecasts:
        out.append(Post("forecast", forecasts[-1], n))        # the newest one; an older unsaid one is let go
    from .weekly import retries
    out += retries(kept, held, PREFIX, {p.ID for p in out}, lambda kind, f, earlier: Post(kind, f, n, earlier))
    return out


def main(argv=None, today: date = None) -> int:
    from .weekly import unfinished
    held = links.load()
    pending = due(L.load(), held)
    if (today or date.today()).weekday() != 5:          # off Saturday: only the second try of a failure
        pending = [one for one in pending if unfinished(held, one.ID)]
    if not pending:
        print("no oil post today")
        return 0
    missing = 0
    for one in pending:
        print("{}: due".format(one.ID))
        if publish_study.page_missing(publish_study.say(None, live=post.is_live(), study=one)):
            missing += 1
    return 1 if missing else 0


if __name__ == "__main__":
    sys.exit(main())
