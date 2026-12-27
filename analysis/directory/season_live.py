"""Live season forecasts: made on a Saturday, kept as they were, scored when the season ends.

Rules: `docs/preregistration-season.md` ("Live use"). A forecast in
`data/football/season.json` is never changed; only its `result` block is added.
"""
from __future__ import annotations

import html
import json
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Mapping

from . import football as F
from . import football_live as FL
from . import season as S
from . import season_plan as P

PAGE_DIR = "season"
INDEX = "seasons.html"
QUESTION_WORDS = {"first": "finish first", "top4": "finish in the top four",
                  "bottom3": "finish in the bottom three places"}
LEAGUES = tuple(FL.LEAGUE_NAMES)


def load(path: str = None) -> list:
    p = Path(path or P.STORE)
    return json.loads(p.read_text())["forecasts"] if p.exists() else []


def save(items: list, path: str = None) -> None:
    p = Path(path or P.STORE)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"forecasts": items}, indent=1, sort_keys=True))


def current_season(today: date) -> str:
    return F.season_name(today.year if today.month >= 7 else today.year - 1)


def slot(today: date) -> tuple:
    """(league, question) of the week, or None before the cycle starts or off Saturday."""
    start = date.fromisoformat(P.CYCLE_START)
    if today.weekday() != 5 or today < start:
        return None
    i = ((today - start).days // 7) % (len(LEAGUES) * len(P.QUESTIONS))
    return LEAGUES[i // len(P.QUESTIONS)], P.QUESTIONS[i % len(P.QUESTIONS)]


def sid(league: str, season: str, question: str, day: str) -> str:
    return "season-{}-{}-{}-{}".format(league.replace(".", ""), season, question, day)


def forecast(data: Mapping, kept: list, today: date, now: datetime = None) -> list:
    """At most one new forecast: this week's league and question."""
    pick = slot(today)
    if not pick:
        return []
    league, q = pick
    rows = data.get(league) or []
    season = current_season(today)
    if F.stale(rows, today):
        return []
    mine = [r for r in rows if r["season"] == season]
    played = [r for r in mine if r["ft"] is not None]
    remaining = [r for r in mine if r["ft"] is None]
    if len(remaining) < P.FEWEST_LEFT or not played:
        return []
    id_ = sid(league, season, q, today.isoformat())
    if any(f["id"] == id_ for f in kept):
        return []
    cfg = FL.frozen()
    hl, k = cfg["best"]
    if not json.loads(Path(P.BACKTEST).read_text())["passes"]:
        raise RuntimeError("the season backtest did not pass its gate: nothing is forecast")
    day = today.isoformat()
    history = [r for r in rows if r["date"] <= day]
    teams = sorted({r["home"] for r in mine} | {r["away"] for r in mine})
    ours = S.simulate(played, remaining, S.rates_for(history, day, remaining, hl, k), teams)
    flat = S.simulate(played, remaining, S.rates_for(history, day, remaining, hl, k, equal=True), teams)
    now = now or datetime.now(timezone.utc)
    t = S.table(played)
    return [{"id": id_, "league": league, "season": season, "question": q, "date": day,
             "made_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "teams": teams,
             "probs": {x: round(ours[q][x], 5) for x in teams},
             "baseline_b": {x: round(flat[q][x], 5) for x in teams},
             "expected_points": ours["expected_points"],
             "table": {x: t.get(x, [0, 0, 0, 0]) for x in teams},
             "left": len(remaining), "played": len(played),
             "params": {"half_life": hl, "k": k, "simulations": P.SIMULATIONS},
             "result": None}]


def score(data: Mapping, kept: list) -> int:
    """Resolve forecasts whose season is complete. Returns how many."""
    n = 0
    for f in kept:
        if f["result"] is not None:
            continue
        mine = [r for r in data.get(f["league"], []) if r["season"] == f["season"]]
        if not mine or any(r["ft"] is None for r in mine):
            continue
        final = S.order(S.table(mine))
        truth = S.outcomes(final)[f["question"]]
        t = len(f["teams"])
        a = {"first": 1 / t, "top4": P.TOP / t, "bottom3": P.BOTTOM / t}[f["question"]]
        f["result"] = {"final_order": final, "outcome": truth,
                       "brier": round(S.brier(f["probs"], truth), 5),
                       "brier_base_b": round(S.brier(f["baseline_b"], truth), 5),
                       "brier_uniform": round(S.brier({x: a for x in f["teams"]}, truth), 5)}
        n += 1
    return n


def scoreboard(kept: list) -> dict:
    done = [f for f in kept if f["result"]]
    out = {"made": len(kept), "resolved": len(done), "verdict": "too early"}
    if done:
        for key in ("brier", "brier_base_b", "brier_uniform"):
            out[key] = sum(f["result"][key] for f in done) / len(done)
    if len(done) >= P.FEWEST_RESOLVED:
        out["verdict"] = ("better than both baselines" if out["brier"] < out["brier_base_b"]
                          and out["brier"] < out["brier_uniform"] else "not better than both baselines")
    return out


def _pct(p: float) -> str:
    return "{:.0f}%".format(100 * p) if p >= 0.005 else "<1%"


def title(f: Mapping) -> str:
    return "{}: who will {}? ({})".format(FL.LEAGUE_NAMES[f["league"]], QUESTION_WORDS[f["question"]],
                                          f["season"])


def page(f: Mapping, board: Mapping) -> str:
    from . import render
    e = html.escape
    cfg = json.loads(Path(P.BACKTEST).read_text())
    order = sorted(f["teams"], key=lambda x: (-f["probs"][x], x))
    res = f["result"]
    rows = "".join(
        "<tr><td>{}</td><td class=\"n\"><strong>{}</strong></td><td class=\"n\">{}</td>"
        "<td class=\"n\">{}</td><td class=\"n\">{}</td>{}</tr>".format(
            e(x), _pct(f["probs"][x]), _pct(f["baseline_b"][x]), f["table"][x][0],
            f["expected_points"][x],
            "<td class=\"n\">{}</td>".format("yes" if res["outcome"][x] else "no") if res else "")
        for x in order)
    verdict = ("Too early to say." if board["verdict"] == "too early" else board["verdict"].capitalize() + ".")
    out = ""
    if res:
        out = ("<h2>Result</h2><p>Final order: {}.</p><p>Score (lower is better): QOIROT {:.4f}, "
               "the table as it stood {:.4f}, one share for everyone {:.4f}.</p>".format(
                   e(", ".join(res["final_order"])), res["brier"], res["brier_base_b"],
                   res["brier_uniform"]))
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<style>{style}</style></head><body>
<p class="note"><a href="{index}">All season forecasts</a> · <a href="forecasts.html">All forecasts</a></p>
<h1>{title}</h1>
<p>Made {made} UTC, with {played} matches played and {left} to go. Never edited. A new view is a new forecast; this one stays.</p>
<h2>Source and analysis, in short</h2>
<p>Results: past seasons from <a href="{source}">openfootball</a> (public domain), this season from Football-Data.org. The match model is the one of our football forecasts: attack and defence strengths from past goals, older matches counting less (half-life {hl} days), a Poisson count of goals per team. Ratings are frozen on the day of the forecast. The rest of the season is played out {sims:,} times, the table is built the way the league builds it (points, goal difference, goals scored), and the chance is the share of seasons in which it happens.</p>
<h2>The chances</h2>
<table><thead><tr><th>Team</th><th class="n">QOIROT</th><th class="n">Table as it stands</th><th class="n">Points now</th><th class="n">Expected points</th>{head}</tr></thead><tbody>{rows}</tbody></table>
<p>The middle column is a baseline: the same simulation with every team equally strong, so it knows the table and nothing else.</p>
{out}
<h2>Skill or luck?</h2>
<p>{resolved} of {fewest} season questions resolved. {verdict}</p>
<h2>Details</h2>
<p>Backtest, written before it was run: {n} league-seasons from 2022-23 to 2025-26, forecast at mid-season. Mean score QOIROT {bm:.4f}, table as it stands {bb:.4f}, uniform {ba:.4f}; the 95% interval of the gap to the table baseline is {lo:.4f} to {hi:.4f}. It passed, with a small margin. The model cannot know injuries, transfers, managers or cup matches. Ties on the final table that the league settles by other rules (such as head-to-head) can differ from ours. <a href="{repo}/blob/main/{doc}">Pre-registration</a>. A statistical forecast, not betting advice.</p>
<p class="note">{credit}</p>
</body></html>
""".format(title=e(title(f)), style=render.STYLE, index=INDEX, made=e(f["made_at"].replace("T", " ").replace("Z", "")),
           played=f["played"], left=f["left"], source=FL.SOURCE, hl=f["params"]["half_life"],
           sims=f["params"]["simulations"], head="<th class=\"n\">Happened</th>" if res else "",
           rows=rows, out=out, resolved=board["resolved"], fewest=P.FEWEST_RESOLVED, verdict=e(verdict),
           n=cfg["n_cells"], bm=cfg["brier_model"], bb=cfg["brier_B"], ba=cfg["brier_A"],
           lo=cfg["ci"][0], hi=cfg["ci"][1], repo=FL.REPO, doc=P.DOC, credit=FL.P.LIVE_CREDIT)


def index_page(kept: list) -> str:
    from . import render
    e = html.escape
    board = scoreboard(kept)
    rows = "".join("<tr><td>{}</td><td><a href=\"{}/{}.html\">{}</a></td><td>{}</td></tr>".format(
        e(f["date"]), PAGE_DIR, e(f["id"]), e(title(f)), "resolved" if f["result"] else "open")
        for f in sorted(kept, key=lambda f: f["id"], reverse=True))
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Season forecasts: skill or luck?</title>
<style>{style}</style></head><body>
<p class="note"><a href="forecasts.html">All forecasts</a></p>
<h1>Season forecasts: skill or luck?</h1>
<p>One a week, on Saturdays: a league and a question (who is first, who is in the top four, who is in the bottom three). Each stays open until the season ends.</p>
<p>{made} made, {resolved} resolved. A verdict needs {fewest} resolved. {verdict}</p>
<table><thead><tr><th>Made</th><th>Forecast</th><th>State</th></tr></thead><tbody>{rows}</tbody></table>
<p class="note">{credit}</p>
</body></html>
""".format(style=render.STYLE, made=board["made"], resolved=board["resolved"], fewest=P.FEWEST_RESOLVED,
           verdict="Too early to say." if board["verdict"] == "too early" else e(board["verdict"].capitalize() + "."),
           rows=rows, credit=FL.P.LIVE_CREDIT)


def write(into, held=None) -> list:
    kept = load()
    if not kept:
        return []
    into = Path(into)
    board = scoreboard(kept)
    (into / INDEX).write_text(index_page(kept), encoding="utf-8")
    out = [into / INDEX]
    (into / PAGE_DIR).mkdir(parents=True, exist_ok=True)
    for f in kept:
        t = into / PAGE_DIR / "{}.html".format(f["id"])
        t.write_text(page(f, board), encoding="utf-8")
        out.append(t)
    return out


def run(data: Mapping, today: date) -> tuple:
    kept = load()
    scored = score(data, kept)
    new = forecast(data, kept, today)
    save(kept + new)
    draw_missing(kept + new)
    return scored, len(new), len(kept) + len(new)


# ----------------------------------------------------------------------- charts

def chart_path(f: Mapping, base: Path = None) -> Path:
    from . import charts
    return (base or charts.CHARTS) / f["id"] / "chart.png"


def result_path(f: Mapping, base: Path = None) -> Path:
    from . import charts
    return (base or charts.CHARTS) / (f["id"] + "-result") / "chart.png"


def _shown(f: Mapping, happened: Mapping = None, n: int = 8) -> list:
    best = sorted(f["teams"], key=lambda x: (-f["probs"][x], x))
    keep = [x for x in best if happened and happened.get(x)]
    for x in best:
        if len(keep) >= max(n, len(keep)):
            break
        if x not in keep:
            keep.append(x)
    return sorted(keep, key=lambda x: (-f["probs"][x], x))


def _draw(f: Mapping, target: Path, resolved: int, pill: str, colour: str, sub: str) -> Path:
    from matplotlib.patches import FancyBboxPatch
    from . import charts
    plt = charts._plt()
    res = f["result"]
    happened = res["outcome"] if res else None
    fig = charts._frame(
        plt, "{} {}".format(FL.LEAGUE_NAMES[f["league"]], f["season"]),
        sub, "Model: Poisson goals, {:,} simulated seasons. Baseline: equal teams, table as it stands.".format(
            f["params"]["simulations"]),
        "Sources: openfootball (public domain), Football-Data.org. A statistical forecast, not betting advice.")
    fig.patches.append(FancyBboxPatch((0.70, 0.905), 0.26, 0.07, boxstyle="round,pad=0,rounding_size=0.012",
                                      transform=fig.transFigure, facecolor=colour, edgecolor="none"))
    fig.text(0.83, 0.94, pill, size=19, weight="bold", color="#ffffff", ha="center", va="center")
    fig.text(0.96, 0.862, "Skill or luck?  {} of {} resolved".format(resolved, P.FEWEST_RESOLVED),
             size=14.5, color=charts.SOFT, ha="right", va="center")
    teams = _shown(f, happened)
    ax = fig.add_axes([0.25, 0.17, 0.68, 0.65], facecolor=charts.SURFACE)
    ys = list(range(len(teams)))[::-1]
    for y, x in zip(ys, teams):
        p, b = f["probs"][x], f["baseline_b"][x]
        mark = FL.GOLD if not happened else (FL.NAVY if happened[x] else "#e6dcc3")
        ax.barh(y + 0.17, p, 0.32, color=mark)
        ax.barh(y - 0.17, b, 0.32, color="#b8bec7")
        ax.text(p + 0.008, y + 0.17, _pct(p) + ("  HAPPENED" if happened and happened[x] else ""),
                va="center", size=12.5, color=charts.INK)
    ax.set_yticks(ys)
    ax.set_yticklabels([FL._short(x) for x in teams], size=12.5)
    ax.set_xlim(0, 1.12)
    ax.set_xticks([])
    for sp in ("top", "right", "bottom"):
        ax.spines[sp].set_visible(False)
    ax.barh([], [], color=FL.GOLD, label="QOIROT")
    ax.legend(handles=[plt.Rectangle((0, 0), 1, 1, color=FL.GOLD), plt.Rectangle((0, 0), 1, 1, color="#b8bec7")],
              labels=["QOIROT", "Baseline"], frameon=False, fontsize=11, loc="lower right")
    charts._save(fig, target)
    charts.check_image(target)
    return target


def draw(f: Mapping, target: Path, resolved: int = 0) -> Path:
    return _draw(f, target, resolved, "SEASON FORECAST", FL.GOLD,
                 "Which team will {}? Made {}.".format(QUESTION_WORDS[f["question"]], f["date"]))


def draw_result(f: Mapping, target: Path, resolved: int = 0) -> Path:
    return _draw(f, target, resolved, "SEASON RESULT", FL.NAVY,
                 "Which team will {}? Forecast made {}.".format(QUESTION_WORDS[f["question"]], f["date"]))


def draw_missing(kept: list) -> int:
    n, board = 0, scoreboard(kept)
    for f in kept:
        if not chart_path(f).exists():
            draw(f, chart_path(f), board["resolved"])
            n += 1
        if f["result"] and not result_path(f).exists():
            draw_result(f, result_path(f), board["resolved"])
            n += 1
    return n
