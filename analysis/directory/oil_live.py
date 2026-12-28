"""Live crude oil stocks forecasts: made before the figure is out, kept as they were, scored after.

    python -m analysis.directory.oil_live          # read the file, score, forecast, draw

Rules: `docs/preregistration-oil.md` (the live rules). A forecast in `data/econ/oil-forecasts.json`
is never changed; only its `result` block is added when the week's figure appears.
"""
from __future__ import annotations

import html
import json
import random
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Mapping

from . import oil as C
from . import oil_plan as P

REPO = "https://github.com/saberbhezaveh/edge-or-luck"
GOLD, NAVY = "#B08D3C", "#0B2545"
LIMIT = ("The figure is not seasonally adjusted and the model knows the calendar, so beating the baselines "
         "means the calendar matters, not that the model sees the oil market. The gain in the backtest was small: "
         "the direction was right in about 59 of 100 weeks.")


def load(path: str = None) -> list:
    p = Path(path or P.STORE)
    return json.loads(p.read_text())["forecasts"] if p.exists() else []


def save(items: list, path: str = None) -> None:
    p = Path(path or P.STORE)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"forecasts": items}, indent=1, sort_keys=True))


def frozen() -> dict:
    res = json.loads(Path(P.BACKTEST).read_text())
    if not res.get("passes"):
        raise RuntimeError("the oil backtest did not pass its gate: nothing is forecast")
    return res


def fid(week: date) -> str:
    return "oil-{}".format(week.isoformat())


def stale(fig: Mapping, today: date) -> bool:
    return not fig or (today - max(fig)).days > P.STALE_AFTER_DAYS


def next_target(today: date) -> date:
    """The week (ending on a Friday) forecast on this day: the first one ending on or after today + 5 days."""
    t = today + timedelta(days=5)
    return t + timedelta(days=(4 - t.weekday()) % 7)


def forecast(fig: Mapping, kept: list, today: date, now: datetime = None) -> list:
    """The one new forecast, for the week ending on the first Friday five or more days ahead, if it has none."""
    if stale(fig, today):
        return []
    now = now or datetime.now(timezone.utc)
    cfg = frozen()
    y, a = cfg["best"]
    target = next_target(today)
    if fid(target) in {f["id"] for f in kept}:
        return []
    u, n = C.evidence(fig, target, y)
    past = [[yr, bool(up)] for yr, up in C.evidence_years(fig, target, y)]
    return [{"id": fid(target), "week_end": target.isoformat(), "made_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
             "p_higher": round(C.chance_higher(fig, target, y, a), 5), "evidence": [u, n], "past": past,
             "params": {"years": y, "pseudo": a}, "result": None}]


def score(fig: Mapping, kept: list) -> int:
    base = frozen()["base_rate_train"]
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
                           "scored": True, "brier": round(C.brier(f["p_higher"], o), 5),
                           "brier_half": round(C.brier(0.5, o), 5), "brier_base_b": round(C.brier(base, o), 5)}
        n += 1
    return n


def _bootstrap(diffs: list) -> tuple:
    rnd = random.Random(P.SEED)
    n = len(diffs)
    means = sorted(sum(diffs[rnd.randrange(n)] for _ in range(n)) / n for _ in range(P.BOOTSTRAP))
    return means[int(0.025 * P.BOOTSTRAP)], means[int(0.975 * P.BOOTSTRAP) - 1]


def scoreboard(kept: list) -> dict:
    done = [f for f in kept if f["result"] and f["result"]["scored"]]
    n = len(done)
    out = {"made": len(kept), "scored": n, "verdict": "too early", "fewest": P.FEWEST_LIVE}
    if n:
        for key in ("brier", "brier_half", "brier_base_b"):
            out[key] = sum(f["result"][key] for f in done) / n
    if n >= P.FEWEST_LIVE:
        lo, hi = _bootstrap([f["result"]["brier"] - f["result"]["brier_base_b"] for f in done])
        out["ci"] = [lo, hi]
        out["verdict"] = ("better than the baseline" if hi < 0 else "worse than the baseline" if lo > 0
                          else "not distinguishable from the baseline")
    return out


# ----------------------------------------------------------------------- charts

def chart_path(f: Mapping, base: Path = None) -> Path:
    from . import charts
    return (base or charts.CHARTS) / f["id"] / "chart.png"


def result_path(f: Mapping, base: Path = None) -> Path:
    from . import charts
    return (base or charts.CHARTS) / (f["id"] + "-result") / "chart.png"


def _pct(p: float) -> str:
    return "{:.0f}%".format(100 * p)


def _num(x: int) -> str:
    """Thousand barrels shown as million barrels."""
    return "{:,.1f}".format(x / 1000)


def _day(iso: str) -> str:
    d = date.fromisoformat(iso)
    return "{} {} {} {}".format(d.strftime("%a"), d.day, d.strftime("%b"), d.year)


def _draw(f: Mapping, target: Path, scored: int, pill: str, colour: str, sub: str) -> Path:
    from matplotlib.patches import FancyBboxPatch
    from . import charts
    plt = charts._plt()
    res = f["result"]
    base = json.loads(Path(P.BACKTEST).read_text())["base_rate_train"]
    fig = charts._frame(
        plt, "Crude oil stocks, week ending {}".format(date.fromisoformat(f["week_end"]).strftime("%-d %b")),
        sub, "Question: will commercial crude oil stocks be higher than the week before?",
        "Data: U.S. Energy Information Administration. A statistical forecast, not advice.")
    fig.texts[0].set_size(25)               # clears the pill even in the wider fallback font
    charts.fit(fig, fig.texts[0], right=0.735)       # and never into the pill, in any font
    fig.patches.append(FancyBboxPatch((0.745, 0.905), 0.215, 0.07, boxstyle="round,pad=0,rounding_size=0.012",
                                      transform=fig.transFigure, facecolor=colour, edgecolor="none"))
    fig.text(0.8525, 0.94, pill, size=21, weight="bold", color="#ffffff", ha="center", va="center")
    fig.text(0.96, 0.862, "Skill or luck?  {} of {} scored".format(scored, P.FEWEST_LIVE),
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
        fig.text(0.62, 0.62, "{} \u2192 {} M bbl".format(_num(res["prev_figure"]), _num(res["figure"])), size=22,
                 weight="bold", color=charts.INK, va="center")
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


def draw(f: Mapping, target: Path, scored: int = 0) -> Path:
    return _draw(f, target, scored, "FORECAST", GOLD, "Our forecast, never edited")


def draw_result(f: Mapping, target: Path, scored: int = 0) -> Path:
    return _draw(f, target, scored, "RESULT", NAVY, "Forecast made {}".format(f["made_at"][:10]))


CHART_VERSION = "2"           # bump to draw every kept chart again (the layout changed)
VERSION_FILE = "data/econ/oil-chart-version.txt"


def refresh_charts(kept: list, version_file: str = None) -> int:
    """Draw every chart again once, when the layout has changed since it was drawn."""
    path = Path(version_file or VERSION_FILE)
    if path.exists() and path.read_text().strip() == CHART_VERSION:
        return 0
    board, n = scoreboard(kept), 0
    for f in kept:
        draw(f, chart_path(f), board["scored"])
        n += 1
        if f["result"]:
            draw_result(f, result_path(f), board["scored"])
            n += 1
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(CHART_VERSION + "\n")
    return n


def draw_missing(kept: list) -> int:
    n, board = 0, scoreboard(kept)
    for f in kept:
        if not chart_path(f).exists():
            draw(f, chart_path(f), board["scored"])
            n += 1
        if f["result"] and not result_path(f).exists():
            draw_result(f, result_path(f), board["scored"])
            n += 1
    return n


# ------------------------------------------------------------------------ pages

def title(f: Mapping) -> str:
    return "US crude oil stocks, week ending {}".format(_day(f["week_end"]))


def page(f: Mapping, board: Mapping) -> str:
    from . import render
    e = html.escape
    cfg = json.loads(Path(P.BACKTEST).read_text())
    res = f["result"]
    u, n = f["evidence"]
    out = ""
    if res and res["scored"]:
        out = "<h2>Result</h2><p><img src=\"../charts/{}-result/chart.png\" alt=\"Result\" width=\"100%\"></p><p>Stocks went from {} to {} million barrels: <strong>{}</strong>. Score for this week (lower is better): QOIROT {:.3f}; always 50%: {:.3f}.</p>".format(
            f["id"], _num(res["prev_figure"]), _num(res["figure"]), res["outcome"], res["brier"], res["brier_half"])
    elif res:
        out = "<h2>Result</h2><p>The two weeks were equal ({}); this week is not scored.</p>".format(_num(res["figure"]) + " million barrels")
    past = "".join("<li>{}: {}</li>".format(y, "higher" if up else "lower") for y, up in f["past"]) or "<li>none</li>"
    verdict = "Too early to say." if board["verdict"] == "too early" else board["verdict"].capitalize() + "."
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<style>{style}</style></head><body>
<p class="note"><a href="{index}">All oil stocks forecasts</a> &middot; <a href="forecasts.html">All forecasts</a></p>
<h1>{title}</h1>
<p><img src="../charts/{cid}/chart.png" alt="Our forecast: chance of higher {p}" width="100%"></p>
<p>Will US commercial crude oil stocks (excluding the Strategic Petroleum Reserve, not seasonally adjusted; barrels, not a price) be higher at the end of the week ending {day} than a week earlier? Our chance of higher: <strong>{p}</strong>; lower: <strong>{q}</strong>. Made {made} UTC, before the figure was out, never edited.</p>
<h2>Analysis, in short</h2>
<p>Stocks follow the calendar (refinery maintenance, the driving and heating seasons). The model looks at the same week of each of the last {years} earlier years and asks whether stocks rose from the week before. They rose in {u} of {n}, which gives a chance of ({u} + {a}) / ({n} + {a2}) = {p}.</p>
<ul>{past}</ul>
{out}
<h2>Skill or luck?</h2>
<p>{scored} of {fewest} weeks scored. {verdict}</p>
<h2>Details</h2>
<p>Backtest, written before it was run: {nt} weeks from 2015 to 2025. Mean score QOIROT {bm:.3f}, the training share of higher weeks {bb:.3f}, always 50% {bh:.3f} (lower is better). {limit} Past figures are as revised today; a live week is scored from the file as it then stands. <a href="{repo}/blob/main/{doc}">Pre-registration</a>. A statistical forecast, not advice.</p>
<p class="note">{credit}</p>
</body></html>
""".format(title=e(title(f)), cid=f["id"], style=render.STYLE, index=P.INDEX, day=e(_day(f["week_end"])), p=_pct(f["p_higher"]), q=_pct(1 - f["p_higher"]),
           made=e(f["made_at"].replace("T", " ").replace("Z", "")), years=f["params"]["years"], u=u, n=n,
           a=f["params"]["pseudo"], a2=2 * f["params"]["pseudo"], past=past, out=out, scored=board["scored"],
           fewest=P.FEWEST_LIVE, verdict=e(verdict), nt=cfg["n_test"], bm=cfg["brier_model"], bb=cfg["brier_b"],
           bh=cfg["brier_half"], limit=e(LIMIT), repo=REPO, doc=P.DOC, credit=P.CREDIT)


def index_page(kept: list) -> str:
    from . import render
    e = html.escape
    board = scoreboard(kept)
    rows = "".join(
        "<tr><td>{}</td><td><a href=\"{}/{}.html\">Week ending {}</a></td><td class=\"n\">{}</td><td>{}</td></tr>".format(
            e(f["week_end"]), P.PAGE_DIR, e(f["id"]), e(f["week_end"]), _pct(f["p_higher"]),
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
<title>US crude oil stocks forecasts: skill or luck?</title>
<style>{style}</style></head><body>
<p class="note"><a href="forecasts.html">All forecasts</a></p>
<h1>US crude oil stocks forecasts: skill or luck?</h1>
<p>Every week we forecast whether US commercial crude oil stocks (not seasonally adjusted; barrels, not a price) will be higher or lower than the week before, and keep every forecast as it was. {limit}</p>
<h2>Scoreboard</h2>
<p>{made} forecasts made, {scored} scored. {verdict} {line} A verdict needs at least {fewest} scored weeks.</p>
<h2>Every forecast</h2>
<table><thead><tr><th>Week ending</th><th>Forecast</th><th class="n">Higher</th><th>Result</th></tr></thead><tbody>{rows}</tbody></table>
<p>Method and the plan written before any result: <a href="{repo}/blob/main/{doc}">pre-registration</a>. A statistical forecast, not advice.</p>
<p class="note">{credit}</p>
</body></html>
""".format(style=render.STYLE, limit=e(LIMIT), made=board["made"], scored=board["scored"],
           verdict=e("Too early to say." if board["verdict"] == "too early" else board["verdict"].capitalize() + "."),
           line=e(line), fewest=P.FEWEST_LIVE, rows=rows, repo=REPO, doc=P.DOC, credit=P.CREDIT)


def write(into, held=None) -> list:
    kept = load()
    if not kept:
        return []
    board = scoreboard(kept)
    into = Path(into)
    into.mkdir(parents=True, exist_ok=True)
    (into / P.INDEX).write_text(index_page(kept), encoding="utf-8")
    out = [into / P.INDEX]
    (into / P.PAGE_DIR).mkdir(parents=True, exist_ok=True)
    for f in kept:
        t = into / P.PAGE_DIR / "{}.html".format(f["id"])
        t.write_text(page(f, board), encoding="utf-8")
        out.append(t)
        for made in (chart_path(f), result_path(f)):
            if made.exists():
                folder = into / "charts" / made.parent.name
                folder.mkdir(parents=True, exist_ok=True)
                (folder / made.name).write_bytes(made.read_bytes())
    return out


def main(argv=None) -> int:
    from . import oil_data
    today = date.today()
    weeks = oil_data.fetch()
    fig = C.weeks_of(weeks)
    kept = load()
    scored = score(fig, kept)
    new = forecast(fig, kept, today)
    if stale(fig, today):
        print("the file's latest week is more than {} days old; no forecast".format(P.STALE_AFTER_DAYS))
    kept += new
    refresh_charts(kept)
    draw_missing(kept)
    save(kept)
    print("scored {}, new forecasts {}, in all {}".format(scored, len(new), len(kept)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
