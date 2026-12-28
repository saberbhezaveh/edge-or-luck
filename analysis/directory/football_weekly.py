"""The weekly Dev.to article on the football forecasts (Mondays), in fixed words.

    python -m analysis.directory.football_weekly

Words approved by the owner, 2026-12-27. Covers the matches scored in the seven
days before the Monday. Nothing is said if none was scored. Dev.to only; the
other platforms get the daily posts. A dry run unless `DIRECTORY_POST` is `live`.
"""
from __future__ import annotations

import datetime as dt
import json
import math
import random
import sys
from pathlib import Path
from typing import Mapping

from . import football_live as L
from . import football_plan as FP
from . import links, post, posts, publish_study
from . import season_live as SL
from . import season_plan as SP

SITE = "https://qoirot.com/"
SKIP = ("telegram", "mastodon", "bluesky")
BIN = 0.1
WILSON = 1.96
SHOWN = 3


def week_of(today: dt.date) -> tuple:
    return today - dt.timedelta(days=7), today - dt.timedelta(days=1)


def this_week(kept: list, today: dt.date) -> list:
    lo, hi = (d.isoformat() for d in week_of(today))
    return sorted([f for f in kept if f["result"] and lo <= f["date"] <= hi],
                  key=lambda f: (f["date"], f["id"]))


def _mean(fs: list, key: str) -> float:
    return sum(f["result"][key] for f in fs) / len(fs)


def wilson(k: int, n: int) -> tuple:
    p = k / n
    d = 1 + WILSON ** 2 / n
    centre = (p + WILSON ** 2 / (2 * n)) / d
    half = WILSON * math.sqrt(p * (1 - p) / n + WILSON ** 2 / (4 * n * n)) / d
    return centre - half, centre + half


def calibration(kept: list) -> list:
    """(low, high, n, share that happened, wilson low, wilson high, reading) per bin."""
    bins = [[0, 0, 0.0] for _ in range(10)]
    for f in kept:
        if not f["result"]:
            continue
        o = L.F.OUTCOMES.index(f["result"]["outcome"])
        for i, p in enumerate(f["probs"]):
            b = bins[min(int(p / BIN), 9)]
            b[0] += 1
            b[1] += 1 if i == o else 0
            b[2] += p
    out = []
    for i, (n, k, ps) in enumerate(bins):
        if n == 0:
            out.append((i * BIN, (i + 1) * BIN, 0, None, None, None, "empty"))
            continue
        lo, hi = wilson(k, n)
        mean_p = ps / n
        reading = ("too few" if n < FP.FEWEST_LIVE else
                   "below its price" if hi < mean_p else
                   "above its price" if lo > mean_p else "no difference")
        out.append((i * BIN, (i + 1) * BIN, n, k / n, lo, hi, reading))
    return out


def gap_interval(kept: list) -> tuple:
    """Mean score minus the past-frequencies baseline over all scored, and its 95% bootstrap range."""
    d = [f["result"]["brier"] - f["result"]["brier_base_b"] for f in kept if f["result"]]
    rnd = random.Random(FP.SEED)
    n = len(d)
    ms = sorted(sum(d[rnd.randrange(n)] for _ in range(n)) / n for _ in range(FP.BOOTSTRAP))
    return sum(d) / n, ms[int(0.025 * FP.BOOTSTRAP)], ms[int(0.975 * FP.BOOTSTRAP) - 1]


def _row(f: Mapping) -> str:
    r = f["result"]
    return "| {} vs {} | {} / {} / {} | {}-{} | {:.3f} |\n".format(
        L._short(f["home"]), L._short(f["away"]), L._pct(f["probs"][0]), L._pct(f["probs"][1]),
        L._pct(f["probs"][2]), r["ft"][0], r["ft"][1], r["brier"])


def article_id(today: dt.date) -> str:
    return "fweek-{}".format(today.isoformat())


def chart_path(today: dt.date, base: Path = None) -> Path:
    from . import charts
    return (base or charts.CHARTS) / article_id(today) / "chart.png"


def draw(fs: list, today: dt.date, scored: int, target: Path) -> Path:
    from . import charts
    plt = charts._plt()
    lo, hi = week_of(today)
    fig = charts._frame(
        plt, "QOIROT football forecasts: the week's score",
        "{} matches scored, {} to {}. Mean Brier score, lower is better.".format(
            len(fs), lo.isoformat(), hi.isoformat()),
        "0.667 is what always saying one third each scores. Past frequencies: the share of home wins, draws, away wins in the training seasons.",
        "Sources: openfootball (public domain), Football-Data.org. A statistical forecast, not betting advice.")
    fig.text(0.96, 0.862, "Skill or luck?  {} of {} scored".format(scored, FP.FEWEST_LIVE),
             size=14.5, color=charts.SOFT, ha="right", va="center")
    ax = fig.add_axes([0.1, 0.2, 0.8, 0.58], facecolor=charts.SURFACE)
    vals = [_mean(fs, "brier"), _mean(fs, "brier_base_b"), _mean(fs, "brier_third")]
    ax.bar(range(3), vals, 0.55, color=[L.GOLD, "#b8bec7", "#dcdfe4"])
    for i, v in enumerate(vals):
        ax.text(i, v + 0.012, "{:.3f}".format(v), ha="center", size=16, color=charts.INK)
    ax.set_xticks(range(3))
    ax.set_xticklabels(["QOIROT", "Past frequencies", "One third each"], size=14)
    ax.set_ylim(0, max(vals) + 0.1)
    ax.set_yticks([])
    for sp in ("top", "right", "left"):
        ax.spines[sp].set_visible(False)
    charts._save(fig, target)
    charts.check_image(target)
    return target


def prepare(kept: list, today: dt.date) -> bool:
    """On a Monday with matches scored, draw the week's picture (once)."""
    if today.weekday() != 0:
        return False
    fs = this_week(kept, today)
    if not fs or chart_path(today).exists():
        return False
    draw(fs, today, L.scoreboard(kept)["scored"], chart_path(today))
    return True


def article(fs: list, kept: list, today: dt.date) -> tuple:
    """(title, markdown)."""
    lo, hi = week_of(today)
    board = L.scoreboard(kept)
    m, b, t = _mean(fs, "brier"), _mean(fs, "brier_base_b"), _mean(fs, "brier_third")
    title = "QOIROT football forecasts, week of {}: mean Brier {:.3f} over {} scored matches".format(
        lo.isoformat(), m, len(fs))
    ranked = sorted(fs, key=lambda f: (f["result"]["brier"], f["id"]))
    head = "| Match | Our chances (home / draw / away) | Result | Score |\n|---|---|---|---|\n"
    best = "".join(_row(f) for f in ranked[:SHOWN])
    worst = "".join(_row(f) for f in ranked[::-1][:SHOWN])
    cal = ("| Stated chance | Forecasts | Happened | 95% range | Reading |\n|---|---|---|---|---|\n" +
           "".join("| {:.1f} to {:.1f} | {} | {} | {} | {} |\n".format(
               a, z, n, "" if s is None else "{:.0f}%".format(100 * s),
               "" if wl is None else "{:.0f}% to {:.0f}%".format(100 * wl, 100 * wh), reading)
               for a, z, n, s, wl, wh, reading in calibration(kept)))
    if board["scored"] >= FP.FEWEST_LIVE:
        gap, glo, ghi = gap_interval(kept)
        gaprow = "\nAll {} scored matches so far: gap to past frequencies {:+.3f}, 95% bootstrap range {:+.3f} to {:+.3f}.\n".format(
            board["scored"], gap, glo, ghi)
    else:
        gaprow = "\nA range for the gap needs at least {} scored matches; {} are scored.\n".format(
            FP.FEWEST_LIVE, board["scored"])
    open_ = [f for f in SL.load() if f["result"] is None]
    seasons = "".join("- [{}]({}season/{}.html)\n".format(SL.title(f), SITE, f["id"])
                      for f in sorted(open_, key=lambda f: f["id"])) or "None yet.\n"
    verdict = "Too early to say." if board["verdict"] == "too early" else board["verdict"].capitalize() + "."
    md = (
        "{n} match forecasts, each made before kick-off, at least 24 hours ahead, and never edited, were scored this week ({lo} to {hi}). QOIROT is the name of this project.\n\n"
        "## What was measured\n\n"
        "Each forecast gives three probabilities (home win, draw, away win). The score is the squared miss over the three; lower is better. 0.667 is what always saying one third scores.\n\n"
        "## This week\n\n"
        "| | Mean score |\n|---|---|\n| QOIROT | {m:.3f} |\n| Past frequencies | {b:.3f} |\n| One third each | {t:.3f} |\n{gaprow}\n"
        "## Calibration so far\n\n"
        "Every stated probability of every scored match, in bins of 0.1; a bin is read only when it holds at least {fewest} forecasts.\n\n{cal}\n"
        "## Best and worst forecasts\n\n"
        "The {k} lowest scores:\n\n{head}{best}\nThe {k} highest scores:\n\n{head}{worst}\n"
        "Every forecast, with its result, is on the [football page]({site}football.html).\n\n"
        "## Season forecasts open\n\n{seasons}\n"
        "## Skill or luck?\n\n{scored} of {fewest} matches scored. {verdict}\n\n"
        "## How to read it\n\n"
        "A week of matches is a small sample; football outcomes are noisy, and a gap that is not larger than its range is not a finding. "
        "The backtest ({ntest:,} matches, 2022-23 to 2025-26) is not evidence about betting markets: no odds were used and nothing here claims to beat them. "
        "Injuries, transfers and managers are not modelled.\n\n"
        "## Check it yourself\n\n"
        "- Plan written before any result: {repo}/blob/main/{doc}\n"
        "- Code: {repo}\n"
        "- Football data provided by the Football-Data.org API, and openfootball (public domain).\n"
        "- A statistical forecast, not betting advice.\n").format(
            n=len(fs), lo=lo.isoformat(), hi=hi.isoformat(), m=m, b=b, t=t, gaprow=gaprow,
            fewest=FP.FEWEST_LIVE, cal=cal, k=min(SHOWN, len(fs)), head=head, best=best,
            worst=worst, site=SITE, seasons=seasons, scored=board["scored"], verdict=verdict,
            ntest=json.loads(Path(L.BACKTEST).read_text())["n_test"], repo=L.REPO, doc=FP.DOC)
    return title, md


class Weekly:
    POLL = ()
    SKIP = SKIP
    NO_LINKS = True
    MARKER = "QOIROT"

    def __init__(self, fs: list, kept: list, today: dt.date):
        self.fs, self.kept, self.today = fs, kept, today
        self.ID = article_id(today)

    def article_url(self) -> str:
        return SITE + "football.html"

    def cover_url(self) -> str:
        return "{}data/directory/charts/{}/chart.png".format(posts.RAW, self.ID)

    def images(self, result=None):
        return [(self.ID, chart_path(self.today).read_bytes(), "The week's mean score for QOIROT and two baselines.")]

    def texts(self, result=None) -> Mapping:
        title, md = article(self.fs, self.kept, self.today)
        return {"telegram": "", "mastodon": "", "bluesky": "", "devto": (title, md)}


def due(kept: list, held: Mapping, today: dt.date):
    if today.weekday() != 0:
        return None
    fs = this_week(kept, today)
    if not fs or not chart_path(today).exists():
        return None
    if any(links.record(held, article_id(today), p).get("id") for p in links.PLATFORMS):
        return None
    return Weekly(fs, kept, today)


def main(argv=None) -> int:
    from analysis.directory import visibility
    if not visibility.SPORTS_PUBLIC:
        print("sports forecasts are not said")
        return 0
    today = dt.datetime.now(dt.timezone.utc).date()
    one = due(L.load(), links.load(), today)
    if one is None:
        print("no weekly article today")
        return 0
    publish_study.say(None, live=post.is_live(), study=one)
    return 0


if __name__ == "__main__":
    sys.exit(main())
