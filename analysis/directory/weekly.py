"""One engine for the weekly official-statistics forecasts: "will this week's figure be higher than last week's?"

A series is a `Spec` (its name, its data, its plan constants and its words); everything else is shared:
the calendar model and its one-time backtest, the live forecasts (made before the figure is out, kept as
they were, scored after), the pages and charts, and the Saturday posts. The method is the one written in
`docs/preregistration-oil.md` and its successors: each series has its own pre-registration, written
before its backtest, and its own gate. Nothing here chooses anything at run time.

    python -m analysis.directory.weekly <series> backtest | live | post
"""
from __future__ import annotations

import html
import json
import math
import random
import sys
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Callable, Mapping, Optional

REPO = "https://github.com/saberbhezaveh/edge-or-luck"
SITE = "https://qoirot.com/"
GOLD, NAVY = "#B08D3C", "#0B2545"
CREDIT = "Data: U.S. Energy Information Administration."


@dataclass(frozen=True)
class Spec:
    key: str                         # "diesel": names the files, the page folder and the post ids
    name: str                        # "Diesel stocks": chart and page titles
    noun: str                        # "US distillate fuel oil stocks (diesel and heating oil)"
    short_noun: str                  # "US distillate stocks": the first line of a post
    calendar: str                    # "the driving and heating seasons"
    market: str                      # "the diesel market": "the model knows the calendar, not ..."
    hub_text: str                    # one line on the Forecasts page
    fetch: Callable[[], list]        # () -> [["YYYY-MM-DD", figure], ...]
    check: Callable[[list], str]     # (weeks) -> a line comparing the file with the printed figure; raises if it is off
    weekday: int                     # 4 = the week ends on a Friday, 5 = a Saturday
    unit_long: str                   # "million barrels"
    unit_short: str                  # "M bbl"
    scale: float                     # figure / scale is shown
    credit: str
    years: tuple = (5, 10, 15)
    pseudo: tuple = (0.5, 1.0, 2.0)
    burn_in: range = range(1990, 2005)
    train: range = range(2005, 2015)
    test: range = range(2015, 2026)
    first_evidence_year: int = 1990
    seed: int = 20270101
    bootstrap: int = 2000
    fewest_live: int = 30
    stale_after_days: int = 28
    chart_version: str = "1"
    cron_utc: str = "30 15"          # minute hour of the daily run
    unit_note: str = "barrels, not a price"
    figure_word: str = "Stocks"      # "Stocks went from ... to ...": the word for the figure in results
    excluded_years: tuple = ()       # years never used as evidence (e.g. 2020 and 2021 for claims)

    # ---- names of files
    @property
    def doc(self): return "docs/preregistration-{}.md".format(self.key)
    @property
    def data(self): return "data/econ/{}.json".format(self.key)
    @property
    def backtest_file(self): return "data/econ/{}-backtest.json".format(self.key)
    @property
    def store(self): return "data/econ/{}-forecasts.json".format(self.key)
    @property
    def version_file(self): return "data/econ/{}-chart-version.txt".format(self.key)
    @property
    def page_dir(self): return self.key
    @property
    def index(self): return "{}.html".format(self.key)
    @property
    def prefix(self): return {"forecast": self.key + "-post-", "result": self.key + "-result-"}


# --------------------------------------------------------------------------- the model

def weeks_of(rows: list) -> dict:
    return {date.fromisoformat(k): v for k, v in rows}


def _same_day(year: int, d: date) -> date:
    try:
        return date(year, d.month, d.day)
    except ValueError:                      # 29 February
        return date(year, d.month, 28)


def change_up(fig: Mapping, week: date) -> Optional[bool]:
    a, b = fig.get(week), fig.get(week - timedelta(days=7))
    if a is None or b is None or a == b:
        return None
    return a > b


def evidence_years(S: Spec, fig: Mapping, d: date, years: int) -> list:
    pool = [y for y in range(d.year - 1, S.first_evidence_year - 1, -1) if y not in S.excluded_years][:years]
    out = []
    for y in pool:
        target = _same_day(y, d)
        best = None
        for k in range(-3, 4):
            w = target + timedelta(days=k)
            if w in fig and (best is None or abs(k) < abs((best - target).days)):
                best = w
        if best is None:
            continue
        up = change_up(fig, best)
        if up is not None:
            out.append((y, up))
    return out


def evidence(S: Spec, fig: Mapping, d: date, years: int) -> tuple:
    got = evidence_years(S, fig, d, years)
    return sum(1 for _, up in got if up), len(got)


def chance_higher(S: Spec, fig: Mapping, d: date, years: int, pseudo: float) -> float:
    u, n = evidence(S, fig, d, years)
    return (u + pseudo) / (n + 2 * pseudo)


def walk(S: Spec, fig: Mapping, years: int, pseudo: float, in_years) -> list:
    out = []
    for d in sorted(fig):
        if d.year not in in_years:
            continue
        up = change_up(fig, d)
        if up is None:
            continue
        out.append((d, chance_higher(S, fig, d, years, pseudo), 1 if up else 0))
    return out


def brier(p: float, o: int) -> float:
    return (p - o) ** 2


def mean_brier(rows: list) -> float:
    return sum(brier(p, o) for _, p, o in rows) / len(rows)


def bootstrap_ci(S: Spec, diffs: list) -> tuple:
    rnd = random.Random(S.seed)
    n = len(diffs)
    means = sorted(sum(diffs[rnd.randrange(n)] for _ in range(n)) / n for _ in range(S.bootstrap))
    return means[int(0.025 * S.bootstrap)], means[int(0.975 * S.bootstrap) - 1]


def wilson(k: int, n: int) -> tuple:
    p, z = k / n, 1.96
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


def backtest(S: Spec, rows: list) -> dict:
    fig = weeks_of(rows)
    grid = {}
    for y in S.years:
        for a in S.pseudo:
            grid["{}|{}".format(y, a)] = mean_brier(walk(S, fig, y, a, set(S.train)))
    best = min(grid, key=lambda s: (grid[s], int(s.split("|")[0]), float(s.split("|")[1])))
    y, a = int(best.split("|")[0]), float(best.split("|")[1])
    train = walk(S, fig, y, a, set(S.train))
    base = sum(o for _, _, o in train) / len(train)
    test = walk(S, fig, y, a, set(S.test))
    diffs = [brier(p, o) - brier(base, o) for _, p, o in test]
    lo, hi = bootstrap_ci(S, diffs)
    bins = []
    for b in range(10):
        inbin = [(p, o) for _, p, o in test if min(int(p * 10), 9) == b]
        if not inbin:
            bins.append({"low": b / 10, "n": 0})
            continue
        n, k = len(inbin), sum(o for _, o in inbin)
        mp = sum(p for p, _ in inbin) / n
        wl, wh = wilson(k, n)
        bins.append({"low": b / 10, "n": n, "mean_chance": mp, "share": k / n, "wilson": [wl, wh],
                     "reading": "too few" if n < 30 else "below its chance" if wh < mp else
                     "above its chance" if wl > mp else "no difference"})
    return {"best": [y, a], "grid": {k: round(v, 5) for k, v in sorted(grid.items())},
            "n_train": len(train), "n_test": len(test), "base_rate_train": base,
            "brier_model": mean_brier(test), "brier_b": sum(brier(base, o) for _, _, o in test) / len(test),
            "brier_half": sum(brier(0.5, o) for _, _, o in test) / len(test),
            "gap_vs_b": sum(diffs) / len(diffs), "ci": [lo, hi], "passes": hi < 0,
            "hit": sum(1 for _, p, o in test if (p > 0.5) == bool(o) and p != 0.5) / len(test),
            "test_share_up": sum(o for _, _, o in test) / len(test), "calibration": bins}


def run_backtest(S: Spec) -> int:
    rows = json.loads(Path(S.data).read_text())["weeks"]
    res = backtest(S, rows)
    Path(S.backtest_file).write_text(json.dumps(res, indent=1, sort_keys=True))
    print({k: v for k, v in res.items() if k not in ("grid", "calibration")})
    return 0 if res["passes"] else 1


def load_data(S: Spec, path: str = None) -> list:
    return json.loads(Path(path or S.data).read_text())["weeks"]


def save_data(S: Spec, weeks: list, path: str = None) -> None:
    p = Path(path or S.data)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"weeks": weeks}, separators=(",", ":")))


# --------------------------------------------------------------------------- live

def load(S: Spec, path: str = None) -> list:
    p = Path(path or S.store)
    return json.loads(p.read_text())["forecasts"] if p.exists() else []


def save(S: Spec, items: list, path: str = None) -> None:
    p = Path(path or S.store)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"forecasts": items}, indent=1, sort_keys=True))


def is_live(S: Spec) -> bool:
    """A series forecasts only if its backtest was run and passed its gate."""
    p = Path(S.backtest_file)
    return p.exists() and bool(json.loads(p.read_text()).get("passes"))


def frozen(S: Spec) -> dict:
    res = json.loads(Path(S.backtest_file).read_text())
    if not res.get("passes"):
        raise RuntimeError("the {} backtest did not pass its gate: nothing is forecast".format(S.key))
    return res


def backtest_result(S: Spec) -> dict:
    return json.loads(Path(S.backtest_file).read_text())


def fid(S: Spec, week: date) -> str:
    return "{}-{}".format(S.key, week.isoformat())


def stale(S: Spec, fig: Mapping, today: date) -> bool:
    return not fig or (today - max(fig)).days > S.stale_after_days


def next_target(S: Spec, today: date) -> date:
    t = today + timedelta(days=5)
    return t + timedelta(days=(S.weekday - t.weekday()) % 7)


def forecast(S: Spec, fig: Mapping, kept: list, today: date, now: datetime = None) -> list:
    if stale(S, fig, today):
        return []
    now = now or datetime.now(timezone.utc)
    y, a = frozen(S)["best"]
    target = next_target(S, today)
    if fid(S, target) in {f["id"] for f in kept}:
        return []
    u, n = evidence(S, fig, target, y)
    past = [[yr, bool(up)] for yr, up in evidence_years(S, fig, target, y)]
    return [{"id": fid(S, target), "week_end": target.isoformat(), "made_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
             "p_higher": round(chance_higher(S, fig, target, y, a), 5), "evidence": [u, n], "past": past,
             "params": {"years": y, "pseudo": a}, "result": None}]


def score(S: Spec, fig: Mapping, kept: list) -> int:
    base = frozen(S)["base_rate_train"]
    n = 0
    for f in kept:
        if f["result"] is not None:
            continue
        week = date.fromisoformat(f["week_end"])
        if week not in fig:
            continue
        prev = fig.get(week - timedelta(days=7))
        if prev is None:
            continue
        if fig[week] == prev:
            f["result"] = {"figure": fig[week], "prev_figure": prev, "outcome": "equal", "scored": False}
        else:
            o = 1 if fig[week] > prev else 0
            f["result"] = {"figure": fig[week], "prev_figure": prev, "outcome": "higher" if o else "lower",
                           "scored": True, "brier": round(brier(f["p_higher"], o), 5),
                           "brier_half": round(brier(0.5, o), 5), "brier_base_b": round(brier(base, o), 5)}
        n += 1
    return n


def scoreboard(S: Spec, kept: list) -> dict:
    done = [f for f in kept if f["result"] and f["result"]["scored"]]
    n = len(done)
    out = {"made": len(kept), "scored": n, "verdict": "too early", "fewest": S.fewest_live}
    if n:
        for key in ("brier", "brier_half", "brier_base_b"):
            out[key] = sum(f["result"][key] for f in done) / n
    if n >= S.fewest_live:
        lo, hi = bootstrap_ci(S, [f["result"]["brier"] - f["result"]["brier_base_b"] for f in done])
        out["ci"] = [lo, hi]
        out["verdict"] = ("better than the baseline" if hi < 0 else "worse than the baseline" if lo > 0
                          else "not distinguishable from the baseline")
    return out


def limit_text(S: Spec) -> str:
    hit = round(100 * backtest_result(S)["hit"])
    return ("The figure is not seasonally adjusted and the model knows the calendar, so beating the baselines "
            "means the calendar matters, not that the model sees {}. In the backtest the direction was right "
            "in about {} of 100 weeks.".format(S.market, hit))


# --------------------------------------------------------------------------- charts

def chart_path(S: Spec, f: Mapping, base: Path = None) -> Path:
    from . import charts
    return (base or charts.CHARTS) / f["id"] / "chart.png"


def result_path(S: Spec, f: Mapping, base: Path = None) -> Path:
    from . import charts
    return (base or charts.CHARTS) / (f["id"] + "-result") / "chart.png"


def _pct(p: float) -> str:
    return "{:.0f}%".format(100 * p)


def num(S: Spec, x) -> str:
    return "{:,.1f}".format(x / S.scale)


def _day(iso: str) -> str:
    d = date.fromisoformat(iso)
    return "{} {} {} {}".format(d.strftime("%a"), d.day, d.strftime("%b"), d.year)


def _draw(S: Spec, f: Mapping, target: Path, scored: int, pill: str, colour: str, sub: str) -> Path:
    from matplotlib.patches import FancyBboxPatch
    from . import charts
    plt = charts._plt()
    res = f["result"]
    base = backtest_result(S)["base_rate_train"]
    fig = charts._frame(
        plt, "{}, week ending {}".format(S.name, date.fromisoformat(f["week_end"]).strftime("%-d %b")),
        sub, "Question: will {} be higher than the week before?".format(S.name.lower()),
        "{} A statistical forecast, not advice.".format(S.credit))
    fig.texts[0].set_size(25)               # clears the pill even in the wider fallback font
    charts.fit(fig, fig.texts[0], right=0.735)       # and never into the pill, in any font
    fig.patches.append(FancyBboxPatch((0.745, 0.905), 0.215, 0.07, boxstyle="round,pad=0,rounding_size=0.012",
                                      transform=fig.transFigure, facecolor=colour, edgecolor="none"))
    fig.text(0.8525, 0.94, pill, size=21, weight="bold", color="#ffffff", ha="center", va="center")
    fig.text(0.96, 0.862, "Skill or luck?  {} of {} scored".format(scored, S.fewest_live),
             size=14.5, color=charts.SOFT, ha="right", va="center")
    ax = fig.add_axes([0.07, 0.2, 0.5, 0.55], facecolor=charts.SURFACE)
    rows = [("QOIROT", f["p_higher"], GOLD), ("Past frequency", base, "#b8bec7"), ("50%", 0.5, "#dcdfe4")]
    for i, (lab, p, col) in enumerate(rows):
        ax.bar(i, p, 0.62, color=col)
        ax.text(i, p + 0.012, _pct(p), ha="center", size=14, color=charts.INK)
    ax.set_xticks(range(len(rows)))
    ax.set_xticklabels([r[0] for r in rows], size=12.5)
    ax.set_ylim(0, 1.0)
    ax.set_yticks([])
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.set_title("Chance of higher", size=14, color=charts.INK)
    u, n = f["evidence"]
    if res:
        word = {"higher": "Higher", "lower": "Lower", "equal": "Equal"}[res["outcome"]]
        fig.text(0.62, 0.62, "{} \u2192 {} {}".format(num(S, res["prev_figure"]), num(S, res["figure"]), S.unit_short),
                 size=22, weight="bold", color=charts.INK, va="center")
        fig.text(0.62, 0.55, word, size=20, color=NAVY, va="center")
        if res["scored"]:
            fig.text(0.62, 0.43, "Score for this week: {:.3f}".format(res["brier"]), size=19,
                     color=charts.INK, va="center")
            fig.text(0.62, 0.37, "(lower is better; 50%: {:.3f})".format(res["brier_half"]), size=14.5,
                     color=charts.SOFT, va="center")
    else:
        fig.text(0.62, 0.62, "Same week, earlier years:", size=18, color=charts.INK, va="center")
        fig.text(0.62, 0.55, "higher in {} of {}".format(u, n), size=22, weight="bold", color=NAVY, va="center")
        fig.text(0.62, 0.45, "Made {},".format(f["made_at"][:10]), size=15, color=charts.SOFT, va="center")
        fig.text(0.62, 0.40, "before the figure was out.", size=15, color=charts.SOFT, va="center")
    charts._save(fig, target)
    charts.check_image(target)
    return target


def draw(S: Spec, f: Mapping, target: Path, scored: int = 0) -> Path:
    return _draw(S, f, target, scored, "FORECAST", GOLD, "Our forecast, never edited")


def draw_result(S: Spec, f: Mapping, target: Path, scored: int = 0) -> Path:
    return _draw(S, f, target, scored, "RESULT", NAVY, "Forecast made {}".format(f["made_at"][:10]))


def refresh_charts(S: Spec, kept: list, version_file: str = None) -> int:
    path = Path(version_file or S.version_file)
    if path.exists() and path.read_text().strip() == S.chart_version:
        return 0
    board, n = scoreboard(S, kept), 0
    for f in kept:
        draw(S, f, chart_path(S, f), board["scored"])
        n += 1
        if f["result"]:
            draw_result(S, f, result_path(S, f), board["scored"])
            n += 1
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(S.chart_version + "\n")
    return n


def draw_missing(S: Spec, kept: list) -> int:
    n, board = 0, scoreboard(S, kept)
    for f in kept:
        if not chart_path(S, f).exists():
            draw(S, f, chart_path(S, f), board["scored"])
            n += 1
        if f["result"] and not result_path(S, f).exists():
            draw_result(S, f, result_path(S, f), board["scored"])
            n += 1
    return n


# --------------------------------------------------------------------------- pages

def title(S: Spec, f: Mapping) -> str:
    return "{}, week ending {}".format(S.short_noun, _day(f["week_end"]))


def page(S: Spec, f: Mapping, board: Mapping) -> str:
    from . import render
    e = html.escape
    cfg = backtest_result(S)
    res = f["result"]
    u, n = f["evidence"]
    out = ""
    if res and res["scored"]:
        out = ("<h2>Result</h2><p><img src=\"../charts/{}-result/chart.png\" alt=\"Result\" width=\"100%\"></p>"
               "<p>{} went from {} to {} {}: <strong>{}</strong>. Score for this week (lower is better): "
               "QOIROT {:.3f}; always 50%: {:.3f}.</p>").format(
                   f["id"], S.figure_word, num(S, res["prev_figure"]), num(S, res["figure"]), S.unit_long,
                   res["outcome"], res["brier"], res["brier_half"])
    elif res:
        out = "<h2>Result</h2><p>The two weeks were equal ({} {}); this week is not scored.</p>".format(
            num(S, res["figure"]), S.unit_long)
    past = "".join("<li>{}: {}</li>".format(y, "higher" if up else "lower") for y, up in f["past"]) or "<li>none</li>"
    verdict = "Too early to say." if board["verdict"] == "too early" else board["verdict"].capitalize() + "."
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<style>{style}</style></head><body>
<p class="note"><a href="{index}">All {lname} forecasts</a> &middot; <a href="forecasts.html">All forecasts</a></p>
<h1>{title}</h1>
<p><img src="../charts/{cid}/chart.png" alt="Our forecast: chance of higher {p}" width="100%"></p>
<p>Will {noun} (not seasonally adjusted; {unit_note}) be higher at the end of the week ending {day} than a week earlier? Our chance of higher: <strong>{p}</strong>; lower: <strong>{q}</strong>. Made {made} UTC, before the figure was out, never edited.</p>
<h2>Analysis, in short</h2>
<p>The figure follows the calendar ({calendar}). The model looks at the same week of each of the last {years} earlier years{skip} and asks whether it rose from the week before. It rose in {u} of {n}, which gives a chance of ({u} + {a}) / ({n} + {a2}) = {p}.</p>
<ul>{past}</ul>
{out}
<h2>Skill or luck?</h2>
<p>{scored} of {fewest} weeks scored. {verdict}</p>
<h2>Details</h2>
<p>Backtest, written before it was run: {nt} weeks from {t0} to {t1}. Mean score QOIROT {bm:.3f}, the training share of higher weeks {bb:.3f}, always 50% {bh:.3f} (lower is better). {limit} Past figures are as revised today; a live week is scored from the file as it then stands. <a href="{repo}/blob/main/{doc}">Pre-registration</a>. A statistical forecast, not advice.</p>
<p class="note">{credit}</p>
</body></html>
""".format(title=e(title(S, f)), cid=f["id"], style=render.STYLE, index=S.index, lname=e(S.name.lower()),
           noun=e(S.noun), unit_note=e(S.unit_note), calendar=e(S.calendar), day=e(_day(f["week_end"])),
           p=_pct(f["p_higher"]), q=_pct(1 - f["p_higher"]),
           made=e(f["made_at"].replace("T", " ").replace("Z", "")), years=f["params"]["years"], u=u, n=n,
           skip=(" (leaving out {})".format(" and ".join(str(y) for y in S.excluded_years)) if S.excluded_years else ""),
           a=f["params"]["pseudo"], a2=2 * f["params"]["pseudo"], past=past, out=out, scored=board["scored"],
           fewest=S.fewest_live, verdict=e(verdict), nt=cfg["n_test"], t0=S.test[0], t1=S.test[-1],
           bm=cfg["brier_model"], bb=cfg["brier_b"], bh=cfg["brier_half"], limit=e(limit_text(S)), repo=REPO,
           doc=S.doc, credit=e(S.credit))


def index_page(S: Spec, kept: list) -> str:
    from . import render
    e = html.escape
    board = scoreboard(S, kept)
    rows = "".join(
        "<tr><td>{}</td><td><a href=\"{}/{}.html\">Week ending {}</a></td><td class=\"n\">{}</td><td>{}</td></tr>".format(
            e(f["week_end"]), S.page_dir, e(f["id"]), e(f["week_end"]), _pct(f["p_higher"]),
            e(f["result"]["outcome"]) if f["result"] else "")
        for f in sorted(kept, key=lambda f: f["week_end"], reverse=True))
    if board["scored"]:
        line = "Mean Brier score so far (lower is better): QOIROT {:.3f}, always 50% {:.3f}, training share {:.3f}.".format(
            board["brier"], board["brier_half"], board["brier_base_b"])
    else:
        line = "No week has been scored yet."
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{noun} forecasts: skill or luck?</title>
<style>{style}</style></head><body>
<p class="note"><a href="forecasts.html">All forecasts</a></p>
<h1>{noun} forecasts: skill or luck?</h1>
<p>Every week we forecast whether {noun} (not seasonally adjusted; {unit_note}) will be higher or lower than the week before, and keep every forecast as it was. {limit}</p>
<h2>Scoreboard</h2>
<p>{made} forecasts made, {scored} scored. {verdict} {line} A verdict needs at least {fewest} scored weeks.</p>
<h2>Every forecast</h2>
<table><thead><tr><th>Week ending</th><th>Forecast</th><th class="n">Higher</th><th>Result</th></tr></thead><tbody>{rows}</tbody></table>
<p>Method and the plan written before any result: <a href="{repo}/blob/main/{doc}">pre-registration</a>. A statistical forecast, not advice.</p>
<p class="note">{credit}</p>
</body></html>
""".format(style=render.STYLE, noun=e(S.noun), unit_note=e(S.unit_note), limit=e(limit_text(S)),
           made=board["made"], scored=board["scored"],
           verdict=e("Too early to say." if board["verdict"] == "too early" else board["verdict"].capitalize() + "."),
           line=e(line), fewest=S.fewest_live, rows=rows, repo=REPO, doc=S.doc, credit=e(S.credit))


def write(S: Spec, into, held=None) -> list:
    kept = load(S)
    if not kept:
        return []
    board = scoreboard(S, kept)
    into = Path(into)
    into.mkdir(parents=True, exist_ok=True)
    (into / S.index).write_text(index_page(S, kept), encoding="utf-8")
    out = [into / S.index]
    (into / S.page_dir).mkdir(parents=True, exist_ok=True)
    for f in kept:
        t = into / S.page_dir / "{}.html".format(f["id"])
        t.write_text(page(S, f, board), encoding="utf-8")
        out.append(t)
        for made in (chart_path(S, f), result_path(S, f)):
            if made.exists():
                folder = into / "charts" / made.parent.name
                folder.mkdir(parents=True, exist_ok=True)
                (folder / made.name).write_bytes(made.read_bytes())
    return out


def run_live(S: Spec) -> int:
    if not is_live(S):
        print("{}: its backtest has not passed; nothing is forecast".format(S.key))
        return 0
    today = date.today()
    fig = weeks_of(S.fetch())
    kept = load(S)
    scored = score(S, fig, kept)
    new = forecast(S, fig, kept, today)
    if stale(S, fig, today):
        print("the file's latest week is more than {} days old; no forecast".format(S.stale_after_days))
    kept += new
    refresh_charts(S, kept)
    draw_missing(S, kept)
    save(S, kept)
    print("scored {}, new forecasts {}, in all {}".format(scored, len(new), len(kept)))
    return 0


# --------------------------------------------------------------------------- posts

def page_url(S: Spec, f: Mapping) -> str:
    return "{}{}/{}.html".format(SITE, S.page_dir, f["id"])


def _week(f: Mapping) -> str:
    d = date.fromisoformat(f["week_end"])
    return "{} {} {}".format(d.strftime("%a"), d.day, d.strftime("%b"))


def forecast_text(S: Spec, f: Mapping, scored: int, where: str, flavour: str) -> str:
    u, n = f["evidence"]
    base = backtest_result(S)["base_rate_train"]
    head = "FORECAST \u00b7 {} \u00b7 week ending {}".format(S.short_noun, _week(f))
    if flavour == "telegram":
        return "\n".join([
            head, "",
            "Will {} ({}) be higher than the week before?".format(S.noun, S.unit_note),
            "", "Our chance of higher: {}".format(_pct(f["p_higher"])),
            "Past frequency: {} \u00b7 Always 50%: 50%".format(_pct(base)),
            "Same week, {}: higher in {} of {}.".format(_years_phrase(S, n), u, n), "",
            "Made before the figure was out, never edited.",
            "Skill or luck? {} of {} scored. The model knows the calendar, not {}.".format(
                scored, S.fewest_live, S.market),
            "Sources and full analysis: {}".format(where),
            "{} Not advice.".format(S.credit)])
    return "\n".join([
        head,
        "Higher than the week before? Our chance: {} (past frequency {}, always 50%: 50%). Same week, {}: higher in {} of {}.".format(
            _pct(f["p_higher"]), _pct(base), _years_phrase(S, n), u, n),
        "Made before the figure was out. {} of {} scored.".format(scored, S.fewest_live),
        "Full analysis: {}".format(where) if flavour == "mastodon" else "Full analysis"])


def _years_phrase(S: Spec, n: int) -> str:
    """'last 15 years', or '15 past years (2020, 2021 left out)' when the series leaves years out of its evidence."""
    if not S.excluded_years:
        return "last {} years".format(n)
    return "{} past years ({} left out)".format(n, ", ".join(str(y) for y in S.excluded_years))


def result_text(S: Spec, f: Mapping, scored: int, where: str, flavour: str, earlier: str = "") -> str:
    r = f["result"]
    head = "RESULT \u00b7 {} \u00b7 week ending {}".format(S.short_noun, _week(f))
    a, b = num(S, r["prev_figure"]), num(S, r["figure"])
    if flavour == "telegram":
        lines = [head, "",
                 "{} went from {} to {} {}: {}.".format(S.figure_word, a, b, S.unit_long, r["outcome"]),
                 "Our chance of higher was {}. Score for this week: {:.3f} (lower is better; always 50%: {:.3f}).".format(
                     _pct(f["p_higher"]), r["brier"], r["brier_half"]), "",
                 "Skill or luck? {} of {} scored. The model knows the calendar, not {}.".format(
                     scored, S.fewest_live, S.market)]
        if earlier:
            lines.append("Forecast: {}".format(earlier))
        lines += ["Sources and full analysis: {}".format(where), "{} Not advice.".format(S.credit)]
        return "\n".join(lines)
    lines = [head,
             "{} to {} {}: {}. Our chance was {}. Score {:.3f} (lower is better; 50%: {:.3f}). {} of {} scored.".format(
                 a, b, S.unit_long, r["outcome"], _pct(f["p_higher"]), r["brier"], r["brier_half"],
                 scored, S.fewest_live)]
    if earlier and flavour == "mastodon":
        lines.append("Forecast: {}".format(earlier))
    lines.append("Full analysis: {}".format(where) if flavour == "mastodon" else "Full analysis")
    return "\n".join(lines)


class Post:
    """One post, in the shape `publish_study.say` wants."""
    POLL = ()
    SKIP = ("devto",)
    LINK_POSTS = True               # name the other platforms' posts, though Dev.to is skipped

    def __init__(self, S: Spec, kind: str, f: Mapping, scored: int, earlier: Mapping = None):
        self.S, self.kind, self.f, self.scored = S, kind, f, scored
        self.earlier = dict(earlier or {}) if kind == "result" else {}
        self.ID = S.prefix[kind] + f["id"]
        from . import links as _links
        self.NO_LINKS = not links_enabled(_links.load(), self.ID)
        self.MARKER = "FORECAST" if kind == "forecast" else "RESULT"
        links_ = [("Full analysis", page_url(S, f))]
        if self.earlier.get("bluesky"):
            links_.append(("Forecast post", self.earlier["bluesky"]))
        self.BLUESKY_LINKS = tuple(links_)

    def _path(self):
        S = self.S
        return chart_path(S, self.f) if self.kind == "forecast" else result_path(S, self.f)

    def article_url(self) -> str:
        return page_url(self.S, self.f)

    def cover_url(self) -> str:
        from . import posts
        return "{}data/directory/charts/{}/chart.png".format(posts.RAW, self._path().parent.name)

    def images(self, result=None):
        S = self.S
        if self.kind == "forecast":
            alt = "Our forecast for {}, week ending {}: chance of higher than the week before {}.".format(
                S.noun, _week(self.f), _pct(self.f["p_higher"]))
        else:
            r = self.f["result"]
            alt = "Result: {}, week ending {}, went from {} to {} {}: {}. Our chance of higher was {}.".format(
                S.noun, _week(self.f), num(S, r["prev_figure"]), num(S, r["figure"]), S.unit_long,
                r["outcome"], _pct(self.f["p_higher"]))
        return [(self.ID, self._path().read_bytes(), alt)]

    def texts(self, result=None) -> Mapping:
        S = self.S
        where = page_url(S, self.f)
        if self.kind == "forecast":
            def make(flavour, plat=""):
                return forecast_text(S, self.f, self.scored, where, flavour)
        else:
            def make(flavour, plat=""):
                return result_text(S, self.f, self.scored, where, flavour, self.earlier.get(plat, ""))
        return {"telegram": make("telegram", "telegram"), "mastodon": make("mastodon", "mastodon"),
                "bluesky": make("bluesky", "bluesky"), "devto": (self.ID, make("telegram"))}


def _said(held: Mapping, pid: str) -> bool:
    from . import links
    return any(links.record(held, pid, p).get("id") for p in links.PLATFORMS)


#: Posts first said on or after this day name the posts on the other platforms (Telegram and Mastodon are
#: edited, Bluesky gets a reply with the links). Posts said before it are left as they were.
LINK_FROM = "2026-12-29"


def links_enabled(held: Mapping, pid: str) -> bool:
    """False only for a post that was already said before `LINK_FROM`: those are never changed."""
    for rec in ((held.get("runs") or {}).get(pid) or {}).values():
        if rec.get("posted_at") and rec["posted_at"][:10] < LINK_FROM:
            return False
    return True


def unfinished(held: Mapping, pid: str) -> bool:
    """Said on some platform but not on all (a network error on one): the missing ones are tried again."""
    from . import links, publish
    plats = [p for p in links.PLATFORMS if p != "devto"]
    if not any(links.record(held, pid, p).get("id") for p in plats):
        return False
    return any(not links.record(held, pid, p).get("id")
               and links.record(held, pid, p).get("attempts", 0) < publish.MAX_ATTEMPTS for p in plats)


def retries(kept: list, held: Mapping, prefix: Mapping, already: set, make: Callable) -> list:
    """Posts to say again on the platforms where an earlier try failed. `make(kind, f, earlier)` builds a Post."""
    out = []
    for f in sorted(kept, key=lambda f: f["week_end"]):
        for kind in ("forecast", "result"):
            pid = prefix[kind] + f["id"]
            if pid in already or not unfinished(held, pid):
                continue
            if kind == "result" and not (f["result"] and f["result"]["scored"]):
                continue
            said = (held.get("runs") or {}).get(prefix["forecast"] + f["id"]) or {}
            earlier = {p: r["url"] for p, r in said.items() if r.get("id") and r.get("url")}
            out.append(make(kind, f, earlier))
    return out


def due(S: Spec, kept: list, held: Mapping) -> list:
    n = scoreboard(S, kept)["scored"]
    out = []
    forecasts = sorted([f for f in kept if f["result"] is None and chart_path(S, f).exists()
                        and not _said(held, S.prefix["forecast"] + f["id"])], key=lambda f: f["week_end"])
    results = sorted([f for f in kept if f["result"] and f["result"]["scored"] and result_path(S, f).exists()
                      and _said(held, S.prefix["forecast"] + f["id"])
                      and not _said(held, S.prefix["result"] + f["id"])], key=lambda f: f["week_end"])
    if results:
        f = results[0]
        said = (held.get("runs") or {}).get(S.prefix["forecast"] + f["id"]) or {}
        out.append(Post(S, "result", f, n, {p: r["url"] for p, r in said.items() if r.get("id") and r.get("url")}))
    if forecasts:
        out.append(Post(S, "forecast", forecasts[-1], n))     # the newest one; an older unsaid one is let go
    out += retries(kept, held, S.prefix, {p.ID for p in out}, lambda kind, f, earlier: Post(S, kind, f, n, earlier))
    return out


def first_post_is_due(S: Spec, held: Mapping) -> bool:
    """A series that has never said a forecast says its first one the day it is made, whatever the day:
    otherwise the next Saturday would say the newer forecast and let the first one go to waste."""
    return not any(_said(held, S.prefix["forecast"] + f["id"]) for f in load(S))


def run_post(S: Spec, today: date = None) -> int:
    from . import links, post, publish_study
    if not is_live(S):
        print("{}: not live; nothing to say".format(S.key))
        return 0
    today = today or date.today()
    held = links.load()
    pending = due(S, load(S), held)
    if today.weekday() != 5 and not first_post_is_due(S, held):       # off Saturday: only the second try of a failure
        pending = [one for one in pending if unfinished(held, one.ID)]
        if not pending:
            print("{}: posts wait for Saturday".format(S.key))
            return 0
    if not pending:
        print("no {} post today".format(S.key))
        return 0
    missing = 0
    for one in pending:
        print("{}: due".format(one.ID))
        if publish_study.page_missing(publish_study.say(None, live=post.is_live(), study=one)):
            missing += 1
    return 1 if missing else 0


def main(argv=None) -> int:
    from . import weekly_series
    argv = sys.argv[1:] if argv is None else list(argv)
    if len(argv) != 2 or argv[0] not in weekly_series.SERIES or argv[1] not in ("backtest", "live", "post", "data"):
        print("usage: python -m analysis.directory.weekly {} backtest|live|post|data".format(
            "|".join(weekly_series.SERIES)))
        return 2
    S = weekly_series.SERIES[argv[0]]
    if argv[1] == "data":
        weeks = S.fetch()
        save_data(S, weeks)                     # kept first, so a failed check can still be looked at
        print("{} weeks, {} to {}, last figure {}".format(len(weeks), weeks[0][0], weeks[-1][0], weeks[-1][1]))
        print(S.check(weeks))
        return 0
    return {"backtest": run_backtest, "live": run_live, "post": run_post}[argv[1]](S)


if __name__ == "__main__":
    sys.exit(main())
