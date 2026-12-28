"""Say the season posts: a forecast on the Saturday it is made, a result when the season ends.

    python -m analysis.directory.season_post

Run after the daily workflow `football` has put the pages up. The words are fixed
here (approved by the owner, 2026-12-27) and nothing is written freely. Telegram
carries the full text; Mastodon (500 characters) and Bluesky (300) carry the short
text. Dev.to gets none (the weekly article is a separate job). A dry run unless
`DIRECTORY_POST` is `live`.
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path
from typing import Mapping

from . import football_live as FL
from . import links, post, posts, publish_study
from . import season_live as SL
from . import season_plan as P

SITE = "https://qoirot.com/"
PREFIX = {"forecast": "spost-", "result": "sresult-"}
QUESTION = {"first": "finish first", "top4": "finish in the top four",
            "bottom3": "finish in the bottom three places"}
LEAGUES = {"en.1": "Premier League", "de.1": "Bundesliga", "es.1": "La Liga",
           "it.1": "Serie A", "fr.1": "Ligue 1"}


def page_url(f: Mapping) -> str:
    return "{}season/{}.html".format(SITE, f["id"])


def _pct(p: float) -> str:
    return SL._pct(p)


def _top(f: Mapping, n: int = 3) -> list:
    return sorted(f["teams"], key=lambda x: (-f["probs"][x], x))[:n]


def forecast_text(f: Mapping, resolved: int, where: str, platform: str = "telegram") -> str:
    top = _top(f)
    lead = top[0]
    head = "SEASON FORECAST \u00b7 {} {}".format(LEAGUES[f["league"]], f["season"])
    if platform == "telegram":
        bt = json.loads(Path(P.BACKTEST).read_text())
        chances = " \u00b7 ".join("{} {}".format(FL._short(x), _pct(f["probs"][x])) for x in top)
        return "\n".join([
            head,
            "Question: which team will {}?".format(QUESTION[f["question"]]),
            "",
            "Method. The {} matches played so far are taken as they are. Each of the {} remaining "
            "matches gets expected goals from a Poisson attack/defence model, with older matches "
            "counting less (half-life {} days), ratings frozen today. The rest of the season is "
            "played out {:,} times and the table is built the league's way (points, goal "
            "difference, goals scored).".format(f["played"], f["left"], f["params"]["half_life"],
                                                f["params"]["simulations"]),
            "",
            "Result. {}".format(chances),
            "",
            "Baseline. The same simulation with every team equally strong, which knows the table "
            "and nothing else, gives {} {}.".format(FL._short(lead), _pct(f["baseline_b"][lead])),
            "",
            "How to read it. This forecast is scored by the squared miss over all teams, against "
            "that baseline and a uniform one, only after the season ends. On {} past league-seasons, "
            "forecast at mid-season, the model scored {:.3f} against {:.3f} for the baseline (95% "
            "range of the gap: {:.3f} to {:.3f}), a small margin. It does not know injuries, "
            "transfers, managers or cup matches. A verdict needs {} resolved season forecasts; {} "
            "are resolved. Made {}, never edited.".format(
                bt["n_cells"], bt["brier_model"], bt["brier_B"], bt["ci"][0], bt["ci"][1],
                P.FEWEST_RESOLVED, resolved, f["date"]),
            "",
            "Full analysis and data: {}".format(where),
            "Plan written before any result: {}/blob/main/{}".format(FL.REPO, P.DOC),
            "A statistical forecast, not betting advice."])
    chances = ", ".join("{} {}".format(FL._short(x), _pct(f["probs"][x])) for x in top)
    lines = [head, "Which team will {}?".format(QUESTION[f["question"]]),
             "Model: Poisson goals, {:,} simulated seasons. {}. Baseline (equal teams, table "
             "only): {} {}.".format(f["params"]["simulations"], chances, FL._short(lead),
                                    _pct(f["baseline_b"][lead])),
             "Scored only when the season ends. Plan written first."]
    if platform == "mastodon":
        lines += ["Skill or luck? {} of {} resolved.".format(resolved, P.FEWEST_RESOLVED),
                  "Full analysis: {}".format(where)]
    else:
        lines.append("Full analysis")
    text = "\n".join(lines)
    if platform == "bluesky":
        for k in (3, 2, 1):                 # a fixed order of what yields first
            chances = ", ".join("{} {}".format(FL._short(x), _pct(f["probs"][x])) for x in top[:k])
            lines[2] = ("Model: Poisson goals, {:,} simulated seasons. {}. Baseline (equal teams, "
                        "table only): {} {}.").format(f["params"]["simulations"], chances,
                                                      FL._short(lead), _pct(f["baseline_b"][lead]))
            text = "\n".join(lines)
            if len(text) <= posts.BLUESKY_LIMIT:
                break
        else:
            del lines[3]
            text = "\n".join(lines)
    return text


def _answer(f: Mapping) -> str:
    r = f["result"]
    final = r["final_order"]
    if f["question"] == "first":
        names = final[:1]
    elif f["question"] == "top4":
        names = final[:P.TOP]
    else:
        names = final[-P.BOTTOM:]
    return ", ".join(FL._short(x) for x in names)


def _said(f: Mapping) -> str:
    happened = [x for x in f["teams"] if f["result"]["outcome"][x]]
    if f["question"] == "first":
        x = happened[0]
        return "We said {} for {}; the baseline said {}.".format(
            _pct(f["probs"][x]), FL._short(x), _pct(f["baseline_b"][x]))
    x = min(happened, key=lambda t: (f["probs"][t], t))
    return "The least expected of them: {}, which we put at {} (baseline {}).".format(
        FL._short(x), _pct(f["probs"][x]), _pct(f["baseline_b"][x]))


def result_text(f: Mapping, resolved: int, where: str, platform: str = "telegram",
                earlier: str = "") -> str:
    r = f["result"]
    lines = ["SEASON RESULT \u00b7 {} {}".format(LEAGUES[f["league"]], f["season"]),
             "Question: which team will {}?".format(QUESTION[f["question"]]),
             "Outcome: {}.".format(_answer(f)), _said(f),
             "Squared miss over all teams (lower is better): QOIROT {:.3f}, table-only baseline "
             "{:.3f}, uniform {:.3f}.".format(r["brier"], r["brier_base_b"], r["brier_uniform"]),
             "This is one of {} resolved season forecasts; a verdict needs {}. One season says "
             "little about skill: a single outcome can favour a good or a bad model.".format(
                 resolved, P.FEWEST_RESOLVED)]
    if platform != "telegram":
        lines = lines[:4] + ["Score {:.3f} vs baseline {:.3f} (lower is better). {} of {} resolved.".format(
            r["brier"], r["brier_base_b"], resolved, P.FEWEST_RESOLVED)]
    if earlier:
        lines.append("Forecast post" if platform == "bluesky" else "Forecast post: {}".format(earlier))
    lines.append("Details" if platform == "bluesky" else "Details: {}".format(where))
    return "\n".join(lines)


class Post:
    POLL = ()
    SKIP = ("devto",)
    NO_LINKS = True

    def __init__(self, kind: str, f: Mapping, resolved: int, earlier: Mapping = None):
        self.kind, self.f, self.resolved = kind, f, resolved
        self.earlier = dict(earlier or {}) if kind == "result" else {}
        self.ID = PREFIX[kind] + f["id"]
        self.MARKER = "SEASON FORECAST" if kind == "forecast" else "SEASON RESULT"
        links_ = [(("Full analysis" if kind == "forecast" else "Details"), page_url(f))]
        if self.earlier.get("bluesky"):
            links_.append(("Forecast post", self.earlier["bluesky"]))
        self.BLUESKY_LINKS = tuple(links_)

    def _path(self) -> Path:
        return SL.chart_path(self.f) if self.kind == "forecast" else SL.result_path(self.f)

    def article_url(self) -> str:
        return page_url(self.f)

    def cover_url(self) -> str:
        return "{}data/directory/charts/{}/chart.png".format(posts.RAW, self._path().parent.name)

    def images(self, result=None):
        top = _top(self.f, 2)
        alt = ("Season forecast, {} {}: {}.".format(
            LEAGUES[self.f["league"]], self.f["season"],
            ", ".join("{} {}".format(FL._short(x), _pct(self.f["probs"][x])) for x in top))
            if self.kind == "forecast" else
            "Season result, {} {}: {}.".format(LEAGUES[self.f["league"]], self.f["season"],
                                               _answer(self.f)))
        return [(self.ID, self._path().read_bytes(), alt)]

    def texts(self, result=None) -> Mapping:
        where = page_url(self.f)
        if self.kind == "forecast":
            def make(plat):
                return forecast_text(self.f, self.resolved, where, plat)
        else:
            def make(plat):
                return result_text(self.f, self.resolved, where, plat, self.earlier.get(plat, ""))
        return {"telegram": make("telegram"), "mastodon": make("mastodon"),
                "bluesky": make("bluesky"), "devto": (self.ID, make("telegram"))}


def _said_before(held: Mapping, pid: str) -> bool:
    return any(links.record(held, pid, p).get("id") for p in links.PLATFORMS)


def pick(kept: list, held: Mapping, today: dt.date) -> list:
    """The posts due today: a forecast made today, and any result not yet said."""
    n = SL.scoreboard(kept)["resolved"]
    out = []
    for f in sorted(kept, key=lambda f: f["id"]):
        if (f["date"] == today.isoformat() and f["result"] is None and SL.chart_path(f).exists()
                and not _said_before(held, PREFIX["forecast"] + f["id"])):
            out.append(Post("forecast", f, n))
        if (f["result"] and SL.result_path(f).exists()
                and _said_before(held, PREFIX["forecast"] + f["id"])
                and not _said_before(held, PREFIX["result"] + f["id"])):
            said = (held.get("runs") or {}).get(PREFIX["forecast"] + f["id"]) or {}
            out.append(Post("result", f, n, {p: r["url"] for p, r in said.items()
                                              if r.get("id") and r.get("url")}))
    return out


def main(argv=None) -> int:
    from analysis.directory import visibility
    if not visibility.SPORTS_PUBLIC:
        print("sports forecasts are not said")
        return 0
    today = dt.datetime.now(dt.timezone.utc).date()
    due = pick(SL.load(), links.load(), today)
    if not due:
        print("no season post today")
        return 0
    for one in due:
        print("{}: due".format(one.ID))
        publish_study.say(None, live=post.is_live(), study=one)
    return 0


if __name__ == "__main__":
    sys.exit(main())
