"""Live NFL forecasts: made before the game, kept as they were, scored after.

    python -m analysis.directory.nfl_live          # refresh, score, forecast, draw

Rules: `docs/preregistration-nfl.md` ("Live use"). A forecast in `data/nfl/forecasts.json`
is never changed; only its `result` block is added after the game.
"""
from __future__ import annotations

import html
import json
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Mapping

from . import nfl as N
from . import nfl_plan as P
from . import football_live as FL

PAGE_DIR = "nfl"
INDEX = "nfl.html"
REPO = FL.REPO
TEAMS = {
    "ARI": "Arizona Cardinals", "ATL": "Atlanta Falcons", "BAL": "Baltimore Ravens",
    "BUF": "Buffalo Bills", "CAR": "Carolina Panthers", "CHI": "Chicago Bears",
    "CIN": "Cincinnati Bengals", "CLE": "Cleveland Browns", "DAL": "Dallas Cowboys",
    "DEN": "Denver Broncos", "DET": "Detroit Lions", "GB": "Green Bay Packers",
    "HOU": "Houston Texans", "IND": "Indianapolis Colts", "JAX": "Jacksonville Jaguars",
    "KC": "Kansas City Chiefs", "LA": "Los Angeles Rams", "LAC": "Los Angeles Chargers",
    "LV": "Las Vegas Raiders", "MIA": "Miami Dolphins", "MIN": "Minnesota Vikings",
    "NE": "New England Patriots", "NO": "New Orleans Saints", "NYG": "New York Giants",
    "NYJ": "New York Jets", "PHI": "Philadelphia Eagles", "PIT": "Pittsburgh Steelers",
    "SEA": "Seattle Seahawks", "SF": "San Francisco 49ers", "TB": "Tampa Bay Buccaneers",
    "TEN": "Tennessee Titans", "WAS": "Washington Commanders"}
OUTCOMES = ("home", "away", "tie")


def name(code: str) -> str:
    return TEAMS.get(code, code)


def nick(code: str) -> str:
    return name(code).split(" ")[-1]


def fid(g: Mapping) -> str:
    return "nfl-{}-{}-{}".format(g["date"], g["away"].lower(), g["home"].lower())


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
        raise RuntimeError("the NFL backtest did not pass its gate: nothing is forecast")
    return res


def current_season(today: date) -> int:
    return today.year if today.month >= 3 else today.year - 1


def stale(rows: list, today: date) -> bool:
    cut = (today - timedelta(days=P.STALE_AFTER_DAYS)).isoformat()
    s = current_season(today)
    return any(g["season"] == s and g["ft"] is None and g["date"] < cut for g in rows)


def _replay(rows: list, cfg: Mapping) -> N.Elo:
    k, hfa, mov = cfg["best"]
    elo = N.Elo(k, hfa, mov)
    for g in rows:
        if g["ft"] is not None:
            elo.new_season(g["season"])
            elo.add(g)
    return elo


def _last(rows: list, team: str, day: str, n: int = 5) -> list:
    mine = [g for g in rows if g["ft"] is not None and g["date"] < day and team in (g["home"], g["away"])]
    out = []
    for g in mine[-n:]:
        home = g["home"] == team
        gf, ga = (g["ft"][0], g["ft"][1]) if home else (g["ft"][1], g["ft"][0])
        out.append({"date": g["date"], "against": g["away"] if home else g["home"],
                    "home": home, "for": gf, "against_points": ga})
    return out


def forecast(rows: list, kept: list, today: date, now: datetime = None) -> list:
    """New forecasts for games two to eight days ahead that have none."""
    if stale(rows, today):
        return []
    now = now or datetime.now(timezone.utc)
    cfg = frozen()
    lo, hi = (today + timedelta(days=d) for d in P.WINDOW_DAYS)
    have = {f["id"] for f in kept}
    todo = [g for g in rows if g["ft"] is None and lo.isoformat() <= g["date"] <= hi.isoformat()
            and fid(g) not in have]
    if not todo:
        return []
    elo = _replay(rows, cfg)
    elo.new_season(todo[0]["season"])
    out = []
    for g in todo:
        m = N.market(g)
        out.append({"id": fid(g), "season": g["season"], "week": g["week"], "type": g["type"],
                    "date": g["date"], "home": g["home"], "away": g["away"], "neutral": g["neutral"],
                    "made_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "p_home": round(elo.chance(g), 5),
                    "ratings": [round(elo.rating(g["home"]), 1), round(elo.rating(g["away"]), 1)],
                    "edge": round(elo.edge(g), 1),
                    "market": None if m is None else round(m, 5),
                    "last5": [_last(rows, g["home"], g["date"]), _last(rows, g["away"], g["date"])],
                    "params": {"k": cfg["best"][0], "hfa": cfg["best"][1], "mov": cfg["best"][2]},
                    "result": None})
    return out


def score(rows: list, kept: list) -> int:
    cfg = frozen()
    base = cfg["base_b"]
    lookup = {fid(g): g for g in rows if g["ft"] is not None}
    n = 0
    for f in kept:
        if f["result"] is None and f["id"] in lookup:
            ft = lookup[f["id"]]["ft"]
            y = N.result_of({"ft": ft})
            f["result"] = {"ft": ft, "outcome": OUTCOMES[0 if y == 1 else 1 if y == 0 else 2],
                           "brier": round(N.brier(f["p_home"], y), 5),
                           "brier_half": round(N.brier(0.5, y), 5),
                           "brier_base_b": round(N.brier(base, y), 5),
                           "brier_market": None if f["market"] is None else round(N.brier(f["market"], y), 5)}
            n += 1
    return n


def scoreboard(kept: list) -> dict:
    done = [f for f in kept if f["result"]]
    n = len(done)
    out = {"made": len(kept), "scored": n, "verdict": "too early", "fewest": P.FEWEST_LIVE}
    if n:
        for key in ("brier", "brier_half", "brier_base_b"):
            out[key] = sum(f["result"][key] for f in done) / n
        both = [f for f in done if f["result"]["brier_market"] is not None]
        out["market_n"] = len(both)
        if both:
            out["brier_market"] = sum(f["result"]["brier_market"] for f in both) / len(both)
            out["brier_on_market_games"] = sum(f["result"]["brier"] for f in both) / len(both)
    if n >= P.FEWEST_LIVE:
        out["verdict"] = ("better than both baselines" if out["brier"] < out["brier_half"]
                          and out["brier"] < out["brier_base_b"] else "not better than both baselines")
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


def _day(f: Mapping) -> str:
    d = date.fromisoformat(f["date"])
    return "{} {} {}".format(d.strftime("%a"), d.day, d.strftime("%b"))


def _draw(f: Mapping, target: Path, scored: int, pill: str, colour: str, sub: str) -> Path:
    from matplotlib.patches import FancyBboxPatch
    from . import charts
    plt = charts._plt()
    res = f["result"]
    h, a = nick(f["home"]), nick(f["away"])
    fig = charts._frame(
        plt, "{} at {}".format(a, h), sub,
        "Model: Elo ratings from past results only. Baselines: 50% each; the home side's past frequency.",
        "Source: nflverse (CC BY 4.0). A statistical forecast, not betting advice.")
    fig.patches.append(FancyBboxPatch((0.745, 0.905), 0.215, 0.07, boxstyle="round,pad=0,rounding_size=0.012",
                                      transform=fig.transFigure, facecolor=colour, edgecolor="none"))
    fig.text(0.8525, 0.94, pill, size=21, weight="bold", color="#ffffff", ha="center", va="center")
    fig.text(0.96, 0.862, "Skill or luck?  {} of {} scored".format(scored, P.FEWEST_LIVE),
             size=14.5, color=charts.SOFT, ha="right", va="center")
    ax = fig.add_axes([0.07, 0.2, 0.5, 0.55], facecolor=charts.SURFACE)
    base = json.loads(Path(P.BACKTEST).read_text())["base_b"]
    rows = [("QOIROT", f["p_home"], FL.GOLD), ("Past frequency", base, "#b8bec7"),
            ("50% each", 0.5, "#dcdfe4")]
    if f["market"] is not None:
        rows.insert(1, ("Betting line", f["market"], "#7f8ea3"))
    won = None if not res else res["outcome"]
    for i, (lab, p, col) in enumerate(rows):
        ax.bar(i, p, 0.62, color=col)
        ax.text(i, p + 0.012, _pct(p), ha="center", size=14, color=charts.INK)
    ax.set_xticks(range(len(rows)))
    ax.set_xticklabels([r[0] for r in rows], size=12.5)
    ax.set_ylim(0, 1.0)
    ax.set_yticks([])
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.set_title("Chance that {} win".format(h), size=14, color=charts.INK)
    if res:
        happened = {"home": "{} won".format(h), "away": "{} won".format(a), "tie": "A tie"}[won]
        fig.text(0.62, 0.62, "{} {}-{} {}".format(a, res["ft"][1], res["ft"][0], h), size=22, weight="bold",
                 color=charts.INK, va="center")
        fig.text(0.62, 0.55, happened, size=20, color=FL.NAVY, va="center")
        fig.text(0.62, 0.43, "Score for this game: {:.3f}".format(res["brier"]), size=19,
                 color=charts.INK, va="center")
        fig.text(0.62, 0.37, "(lower is better; 50% each: {:.3f})".format(res["brier_half"]),
                 size=14.5, color=charts.SOFT, va="center")
    else:
        fig.text(0.62, 0.62, "{} \u00b7 week {}".format(_day(f), f["week"]), size=20, color=charts.INK, va="center")
        fig.text(0.62, 0.55, "{} {}  \u00b7  {} {}".format(h, _pct(f["p_home"]), a, _pct(1 - f["p_home"])),
                 size=19, weight="bold", color=charts.INK, va="center")
        fig.text(0.62, 0.45, "Made {}, before the game.".format(f["made_at"][:10]), size=15,
                 color=charts.SOFT, va="center")
    charts._save(fig, target)
    charts.check_image(target)
    return target


def draw(f: Mapping, target: Path, scored: int = 0) -> Path:
    return _draw(f, target, scored, "FORECAST", FL.GOLD,
                 "{} \u00b7 our forecast, never edited".format(_day(f)))


def draw_result(f: Mapping, target: Path, scored: int = 0) -> Path:
    return _draw(f, target, scored, "RESULT", FL.NAVY, "Final \u00b7 forecast made {}".format(f["made_at"][:10]))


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
    return "{} at {}, {}".format(name(f["away"]), name(f["home"]), _day(f))


def page(f: Mapping, board: Mapping) -> str:
    from . import render
    e = html.escape
    cfg = json.loads(Path(P.BACKTEST).read_text())
    res = f["result"]
    mk = ("" if f["market"] is None else
          "<p>The betting line, with its margin removed, gave {} {}. It is shown for comparison only; our model did not use it.</p>".format(
              e(name(f["home"])), _pct(f["market"])))
    out = ""
    if res:
        out = "<h2>Result</h2><p>{} {}, {} {}. Score for this game (lower is better): QOIROT {:.3f}{}; always 50%: {:.3f}.</p>".format(
            e(name(f["away"])), res["ft"][1], e(name(f["home"])), res["ft"][0], res["brier"],
            "" if res["brier_market"] is None else ", betting line {:.3f}".format(res["brier_market"]),
            res["brier_half"])

    def last(items):
        return "".join("<li>{} {} {}-{} {}</li>".format(
            e(i["date"]), "vs" if i["home"] else "at", i["for"], i["against_points"], e(name(i["against"])))
            for i in items) or "<li>none</li>"
    verdict = "Too early to say." if board["verdict"] == "too early" else board["verdict"].capitalize() + "."
    mkt = cfg["market"]
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<style>{style}</style></head><body>
<p class="note"><a href="{index}">All NFL forecasts</a> &middot; <a href="forecasts.html">All forecasts</a></p>
<h1>{title}</h1>
<p>Our chance that {home} win: <strong>{p}</strong>; {away} win: <strong>{q}</strong>. Made {made} UTC, before the game, never edited. {neutral}</p>
{mk}
<h2>Source and analysis, in short</h2>
<p>Results from <a href="{srcpage}">nflverse</a> (CC BY 4.0). The model is an Elo rating: every team starts at 1500 and moves after each game by how much the result beat the expectation (K {k}, with the margin of victory counted), a third of the way back to 1500 each season, and {hfa} rating points for playing at home. Rating before this game: {home} {rh}, {away} {ra}. Difference including home advantage: {edge} points, which is a {p} chance.</p>
<h2>The last five games</h2>
<p>{home}</p><ul>{lh}</ul><p>{away}</p><ul>{la}</ul>
{out}
<h2>Skill or luck?</h2>
<p>{scored} of {fewest} games scored. {verdict}</p>
<h2>Details</h2>
<p>Backtest, written before it was run: {n:,} games from 2016 to 2025. Mean score QOIROT {bm:.3f}, home-side frequency {bb:.3f}, always 50% {bh:.3f} (lower is better). On the {mn:,} of those games that have a betting line, the line scored {mb:.3f} and our model {mm:.3f}: <strong>the betting line is better than our model</strong>, and nothing here claims otherwise. The model does not know injuries, quarterback changes or weather. <a href="{repo}/blob/main/{doc}">Pre-registration</a>. A statistical forecast, not betting advice.</p>
<p class="note">{credit}</p>
</body></html>
""".format(title=e(title(f)), style=render.STYLE, index=INDEX, home=e(name(f["home"])), away=e(name(f["away"])),
           p=_pct(f["p_home"]), q=_pct(1 - f["p_home"]), made=e(f["made_at"].replace("T", " ").replace("Z", "")),
           neutral="Neutral site." if f["neutral"] else "", mk=mk, srcpage=P.SOURCE_PAGE, k=f["params"]["k"],
           hfa=0 if f["neutral"] else f["params"]["hfa"], rh=f["ratings"][0], ra=f["ratings"][1],
           edge=f["edge"], lh=last(f["last5"][0]), la=last(f["last5"][1]), out=out, scored=board["scored"],
           fewest=P.FEWEST_LIVE, verdict=e(verdict), n=cfg["n_test"], bm=cfg["brier_model"],
           bb=cfg["brier_base_b"], bh=cfg["brier_half"], mn=mkt["n"], mb=mkt["brier_market"],
           mm=mkt["brier_model"], repo=REPO, doc=P.DOC, credit=P.CREDIT)


def index_page(kept: list) -> str:
    from . import render
    e = html.escape
    board = scoreboard(kept)
    rows = "".join(
        "<tr><td>{}</td><td><a href=\"{}/{}.html\">{} at {}</a></td><td class=\"n\">{}</td><td>{}</td></tr>".format(
            e(f["date"]), PAGE_DIR, e(f["id"]), e(name(f["away"])), e(name(f["home"])), _pct(f["p_home"]),
            e("{}-{}".format(f["result"]["ft"][1], f["result"]["ft"][0])) if f["result"] else "")
        for f in sorted(kept, key=lambda f: (f["date"], f["id"]), reverse=True))
    if board["scored"]:
        line = "Mean Brier score so far (lower is better): QOIROT {:.3f}, always 50% {:.3f}, home-side frequency {:.3f}.".format(
            board["brier"], board["brier_half"], board["brier_base_b"])
        if board.get("market_n"):
            line += " On the {} games that have a betting line: QOIROT {:.3f}, the line {:.3f}.".format(
                board["market_n"], board["brier_on_market_games"], board["brier_market"])
    else:
        line = "No game has been scored yet."
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>NFL forecasts: skill or luck?</title>
<style>{style}</style></head><body>
<p class="note"><a href="forecasts.html">All forecasts</a></p>
<h1>NFL forecasts: skill or luck?</h1>
<p>We forecast NFL games before they are played and keep every forecast as it was. The backtest says our model beats simple baselines and loses to the betting line; the live record shows whether that holds.</p>
<h2>Scoreboard</h2>
<p>{made} forecasts made, {scored} scored. {verdict} {line} A verdict needs at least {fewest} scored games.</p>
<h2>Every forecast</h2>
<table><thead><tr><th>Date</th><th>Game</th><th class="n">Home win</th><th>Result (away-home)</th></tr></thead><tbody>{rows}</tbody></table>
<p>Method and the plan written before any result: <a href="{repo}/blob/main/{doc}">pre-registration</a>. A statistical forecast, not betting advice.</p>
<p class="note">{credit}</p>
</body></html>
""".format(style=render.STYLE, made=board["made"], scored=board["scored"],
           verdict=e("Too early to say." if board["verdict"] == "too early" else board["verdict"].capitalize() + "."),
           line=e(line), fewest=P.FEWEST_LIVE, rows=rows, repo=REPO, doc=P.DOC, credit=P.CREDIT)


def write(into, held=None) -> list:
    kept = load()
    if not kept:
        return []
    board = scoreboard(kept)
    into = Path(into)
    (into / INDEX).write_text(index_page(kept), encoding="utf-8")
    out = [into / INDEX]
    (into / PAGE_DIR).mkdir(parents=True, exist_ok=True)
    for f in kept:
        t = into / PAGE_DIR / "{}.html".format(f["id"])
        t.write_text(page(f, board), encoding="utf-8")
        out.append(t)
        for made in (chart_path(f), result_path(f)):
            if made.exists():
                folder = into / "charts" / made.parent.name
                folder.mkdir(parents=True, exist_ok=True)
                (folder / made.name).write_bytes(made.read_bytes())
    return out


def main(argv=None) -> int:
    today = date.today()
    rows = N.refresh(today)
    kept = load()
    scored = score(rows, kept)
    new = forecast(rows, kept, today)
    if stale(rows, today):
        print("the source has no scores for games before {}; no forecast".format(
            (today - timedelta(days=P.STALE_AFTER_DAYS)).isoformat()))
    kept += new
    draw_missing(kept)
    save(kept)
    print("scored {}, new forecasts {}, in all {}".format(scored, len(new), len(kept)))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
