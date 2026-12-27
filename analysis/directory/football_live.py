"""Live football forecasts: made before the match, kept as they were, scored after.

    python -m analysis.directory.football_live          # refresh, forecast, score, draw

Rules are in `docs/preregistration-football.md` ("Live use") and in
`docs/preregistration-forecasts.md` (Amendment 2: every forecast has its own page).
A forecast, once written to `data/football/forecasts.json`, is never changed;
only its `result` block is added after the match.
"""
from __future__ import annotations

import html
import json
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Mapping

from . import football as F
from . import football_plan as P

STORE = "data/football/forecasts.json"
BACKTEST = "data/football/backtest.json"
PAGE_DIR = "football"
INDEX = "football.html"
WINDOW_DAYS = 8             # matches from the day after tomorrow to this many days ahead
MIN_DAYS_AHEAD = 2          # >= 24 hours whatever the kick-off time zone
SOURCE = "https://github.com/openfootball/football.json"
REPO = "https://github.com/saberbhezaveh/edge-or-luck"
LEAGUE_NAMES = {"en.1": "English Premier League", "de.1": "German Bundesliga",
                "es.1": "Spanish La Liga", "it.1": "Italian Serie A",
                "fr.1": "French Ligue 1"}


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def fid(row: Mapping) -> str:
    return "football-{}-{}-{}-{}".format(
        row["league"].replace(".", ""), row["date"], slug(row["home"]), slug(row["away"]))


def load(path: str = None) -> list:
    p = Path(path or STORE)
    return json.loads(p.read_text())["forecasts"] if p.exists() else []


def save(items: list, path: str = None) -> None:
    path = path or STORE
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps({"forecasts": items}, indent=1, sort_keys=True))


def frozen(path: str = BACKTEST) -> dict:
    res = json.loads(Path(path).read_text())
    if not res.get("passes"):
        raise RuntimeError("the backtest did not pass its gate: nothing is forecast")
    return res


def _replay(rows, hl, k) -> F.League:
    lg = F.League(hl, k)
    for r in sorted(rows, key=lambda r: r["date"]):
        if r["ft"] is not None:
            lg.add(r["date"], r["home"], r["away"], r["ft"])
    return lg


def _last(rows, team, n=5):
    mine = [r for r in sorted(rows, key=lambda r: r["date"]) if r["ft"] is not None
            and team in (r["home"], r["away"])]
    out = []
    for r in mine[-n:]:
        home = r["home"] == team
        gf, ga = (r["ft"][0], r["ft"][1]) if home else (r["ft"][1], r["ft"][0])
        out.append({"date": r["date"], "against": r["away"] if home else r["home"],
                    "home": home, "for": gf, "against_goals": ga})
    return out


def detail(rows, lg: F.League, row: Mapping) -> dict:
    day = row["date"]
    mh, ma = lg.averages()
    lg._mh, lg._ma = mh, ma
    ah, dh = lg.strength(row["home"], day, mh, ma, True)
    aa, da = lg.strength(row["away"], day, ma, mh, False)
    xh, xa = mh * ah * da, ma * aa * dh
    probs = F.result_probs(xh, xa)
    ph, pa = F._poisson(xh), F._poisson(xa)
    grid = [[round(ph[i] * pa[j], 5) for j in range(7)] for i in range(7)]
    return {
        "probs": [round(p, 5) for p in probs],
        "xg": [round(xh, 3), round(xa, 3)],
        "league_avg": [round(mh, 3), round(ma, 3)],
        "attack": [round(ah, 3), round(aa, 3)],
        "defence": [round(dh, 3), round(da, 3)],
        "past_matches": [lg.matches_of(row["home"]), lg.matches_of(row["away"])],
        "last5": [_last(rows, row["home"]), _last(rows, row["away"])],
        "score_grid": grid,
    }


def upcoming(rows, today: date):
    lo, hi = today + timedelta(days=MIN_DAYS_AHEAD), today + timedelta(days=WINDOW_DAYS)
    return [r for r in rows if r["ft"] is None and
            lo <= date.fromisoformat(r["date"]) <= hi]


def forecast(data: Mapping, kept: list, today: date, now: datetime = None) -> list:
    """The new forecasts for matches not forecast yet. Existing ones are untouched."""
    now = now or datetime.now(timezone.utc)
    cfg = frozen()
    hl, k = cfg["best"]
    have = {f["id"] for f in kept}
    new = []
    for league, rows in data.items():
        if F.stale(rows, today):
            continue                # the source is behind: no forecast from old data
        todo = [r for r in upcoming(rows, today) if fid(r) not in have]
        if not todo:
            continue
        lg = _replay(rows, hl, k)
        for r in todo:
            if lg.matches_of(r["home"]) < P.FEWEST_TEAM_MATCHES or \
                    lg.matches_of(r["away"]) < P.FEWEST_TEAM_MATCHES:
                continue            # too little history: no forecast, and it says so on the index
            d = detail(rows, lg, r)
            d.update({"id": fid(r), "league": league, "date": r["date"],
                      "home": r["home"], "away": r["away"],
                      "made_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
                      "params": {"half_life": hl, "k": k}, "result": None})
            new.append(d)
    return new


def score(data: Mapping, kept: list) -> int:
    """Add the result block to forecasts whose match has been played. Returns how many."""
    cfg = frozen()
    base_b = tuple(cfg["base_b"])
    third = (1 / 3,) * 3
    lookup = {}
    for rows in data.values():
        for r in rows:
            if r["ft"] is not None:
                lookup[fid(r)] = r
    n = 0
    for f in kept:
        if f["result"] is None and f["id"] in lookup:
            ft = lookup[f["id"]]["ft"]
            o = F.outcome(ft)
            f["result"] = {"ft": ft, "outcome": F.OUTCOMES[o],
                           "brier": round(F.brier(f["probs"], o), 5),
                           "brier_third": round(F.brier(third, o), 5),
                           "brier_base_b": round(F.brier(base_b, o), 5)}
            n += 1
    return n


def scoreboard(kept: list) -> dict:
    done = [f for f in kept if f["result"]]
    n = len(done)
    out = {"made": len(kept), "scored": n, "verdict": "too early",
           "fewest": P.FEWEST_LIVE}
    if n:
        for key in ("brier", "brier_third", "brier_base_b"):
            out[key] = sum(f["result"][key] for f in done) / n
    if n >= P.FEWEST_LIVE:
        out["verdict"] = ("better than both baselines" if out["brier"] < out["brier_third"]
                          and out["brier"] < out["brier_base_b"] else "not better than both baselines")
    return out


# ----------------------------------------------------------------------- charts

CHART_VERSION = "2"          # bump to redraw the pictures of posts not yet said
STAMP = "data/football/chart-version.txt"


def _wrap(label: str, width: int = 15) -> str:
    import textwrap
    return "\n".join(textwrap.wrap(label, width)) or label


def _fit_title(fig, max_px: int = 820, start: int = 29, least: int = 17) -> None:
    """The title must not run under the pill at the top right: it shrinks, and as
    a last resort is cut with an ellipsis."""
    title = fig.texts[0]
    renderer = fig.canvas.get_renderer()
    size = start
    while size > least and title.get_window_extent(renderer).width > max_px:
        size -= 1
        title.set_fontsize(size)
    text = title.get_text()
    while len(text) > 8 and title.get_window_extent(renderer).width > max_px:
        text = text[:-2].rstrip() + "\u2026" if not text.endswith("\u2026") else text[:-2].rstrip() + "\u2026"
        title.set_text(text)


GOLD = "#B08D3C"
NAVY = "#0B2545"


def _gold_map():
    from matplotlib.colors import LinearSegmentedColormap
    return LinearSegmentedColormap.from_list("qoirot", ["#fbf8f1", "#ecd9a8", GOLD, "#6b5216"])


GOLD_MAP = None


def chart_path(f: Mapping, base: Path = None) -> Path:
    from . import charts
    return (base or charts.CHARTS) / f["id"] / "chart.png"


def draw(f: Mapping, target: Path, scored: int = 0) -> Path:
    from . import charts
    global GOLD_MAP
    GOLD_MAP = GOLD_MAP or _gold_map()
    plt = charts._plt()
    fig = charts._frame(
        plt, "{} vs {}".format(f["home"].replace(" FC", ""), f["away"].replace(" FC", "")),
        "Our forecast, made {}, before the match".format(f["made_at"][:10]),
        "Model: goals-based (Poisson), only past results. Baselines: one third each; past frequencies.",
        "Sources: openfootball (public domain), Football-Data.org. A statistical forecast, not betting advice.")
    from matplotlib.patches import FancyBboxPatch
    _fit_title(fig)
    fig.patches.append(FancyBboxPatch((0.745, 0.905), 0.215, 0.07, boxstyle="round,pad=0,rounding_size=0.012",
                                      transform=fig.transFigure, facecolor=GOLD, edgecolor="none"))
    fig.text(0.8525, 0.94, "FORECAST", size=21, weight="bold", color="#ffffff", ha="center", va="center")
    fig.text(0.96, 0.862, "Skill or luck?  {} of {} scored".format(
        scored, P.FEWEST_LIVE), size=14.5, color=charts.SOFT, ha="right", va="center")
    ax = fig.add_axes([0.07, 0.2, 0.42, 0.55], facecolor=charts.SURFACE)
    labels = ["Home win", "Draw", "Away win"]
    third = [1 / 3] * 3
    b = frozen()["base_b"]
    xs = range(3)
    ax.bar([x - 0.27 for x in xs], f["probs"], 0.26, color=GOLD, label="QOIROT forecast")
    ax.bar([x for x in xs], b, 0.26, color="#b8bec7", label="Past frequencies")
    ax.bar([x + 0.27 for x in xs], third, 0.26, color="#dcdfe4", label="One third each")
    for x, p in zip(xs, f["probs"]):
        ax.text(x - 0.27, p + 0.012, "{:.0f}%".format(100 * p), ha="center", size=14,
                color=charts.INK)
    ax.set_xticks(list(xs))
    ax.set_xticklabels([_wrap(x) for x in labels], size=14 if max(map(len, labels)) < 14 else 12)
    ax.set_ylim(0, max(f["probs"] + b) + 0.06)
    ax.set_yticks([])
    for s in ("top", "right", "left"):
        ax.spines[s].set_visible(False)
    ax.legend(frameon=False, fontsize=11, loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=3,
              handlelength=1.2, columnspacing=1.0)
    ax2 = fig.add_axes([0.58, 0.2, 0.36, 0.55], facecolor=charts.SURFACE)
    g = f["score_grid"]
    ax2.imshow(g, cmap=GOLD_MAP, origin="upper")
    for i in range(7):
        for j in range(7):
            if g[i][j] >= 0.02:
                ax2.text(j, i, "{:.0f}".format(100 * g[i][j]), ha="center", va="center",
                         size=11, color=charts.INK)
    ax2.set_xticks(range(7))
    ax2.set_yticks(range(7))
    ax2.set_xlabel("Away goals", size=12)
    ax2.set_ylabel("Home goals", size=12)
    ax2.set_title("Chance of each score (%)", size=14, color=charts.INK)
    charts._save(fig, target)
    charts.check_image(target)
    return target


def result_path(f: Mapping, base: Path = None) -> Path:
    from . import charts
    return (base or charts.CHARTS) / (f["id"] + "-result") / "chart.png"


def _favourite(f: Mapping) -> int:
    return max(range(3), key=lambda i: f["probs"][i])


def draw_result(f: Mapping, target: Path, scored: int = 0) -> Path:
    """The picture of a result: what we said, what happened. Drawn once, kept."""
    from matplotlib.patches import FancyBboxPatch
    from . import charts
    plt = charts._plt()
    r = f["result"]
    home, away = _short(f["home"]), _short(f["away"])
    happened = F.OUTCOMES.index(r["outcome"])
    fav = _favourite(f)
    fig = charts._frame(
        plt, "{} {}-{} {}".format(home, r["ft"][0], r["ft"][1], away),
        "Full time \u00b7 {}".format(LEAGUE_NAMES[f["league"]]),
        "Forecast made {}, before the match, and never edited. Score: Brier, lower is better.".format(
            f["made_at"][:10]),
        "Sources: openfootball (public domain), Football-Data.org. A statistical forecast, not betting advice.")
    _fit_title(fig)
    fig.patches.append(FancyBboxPatch((0.755, 0.905), 0.205, 0.07,
                                      boxstyle="round,pad=0,rounding_size=0.012",
                                      transform=fig.transFigure, facecolor=NAVY, edgecolor="none"))
    fig.text(0.8575, 0.94, "RESULT", size=21, weight="bold", color="#ffffff", ha="center", va="center")
    fig.text(0.96, 0.862, "Skill or luck?  {} of {} scored".format(scored, P.FEWEST_LIVE),
             size=14.5, color=charts.SOFT, ha="right", va="center")
    ax = fig.add_axes([0.07, 0.28, 0.46, 0.47], facecolor=charts.SURFACE)
    labels = ["{} win".format(home), "Draw", "{} win".format(away)]
    colours = [GOLD if i == happened else "#e6dcc3" for i in range(3)]
    ax.bar(range(3), f["probs"], 0.6, color=colours)
    for i, p in enumerate(f["probs"]):
        ax.text(i, p + 0.012, "{:.0f}%".format(100 * p), ha="center", size=15, color=charts.INK,
                weight="bold" if i == happened else "normal")
    ax.text(happened, f["probs"][happened] / 2, "HAPPENED", ha="center", va="center", size=13,
            weight="bold", color="#ffffff", rotation=90)
    ax.set_xticks(range(3))
    ax.set_xticklabels([_wrap(x, 18) for x in labels], size=12)
    ax.set_ylim(0, max(f["probs"]) + 0.08)
    ax.set_yticks([])
    for sp in ("top", "right", "left"):
        ax.spines[sp].set_visible(False)
    said = ["{} win".format(home), "draw", "{} win".format(away)][fav]
    fig.text(0.60, 0.665, "We said:", size=23, weight="bold", color=charts.INK, va="center")
    line = fig.text(0.60, 0.605, "{} {:.0f}%".format(said, 100 * f["probs"][fav]), size=23,
                    weight="bold", color=charts.INK, va="center")
    renderer = fig.canvas.get_renderer()
    size = 23
    while size > 13 and line.get_window_extent(renderer).width > 460:
        size -= 1
        line.set_fontsize(size)
    fig.text(0.60, 0.53, "It happened." if fav == happened else "It did not happen.", size=21,
             color=NAVY if fav == happened else charts.SOFT, va="center")
    fig.text(0.60, 0.40, "Score for this match: {:.2f}".format(r["brier"]), size=19,
             color=charts.INK, va="center")
    fig.text(0.60, 0.34, "(lower is better; one third each: {:.2f})".format(r["brier_third"]),
             size=14.5, color=charts.SOFT, va="center")
    charts._save(fig, target)
    charts.check_image(target)
    return target


# ------------------------------------------------------------------------ pages

def _pct(p: float) -> str:
    return "{:.0f}%".format(100 * p)


def _short(name: str) -> str:
    return name.replace(" FC", "").replace(" AFC", "")


EXTRA = """
.fc{margin:.2rem 0 -.4rem}
.pill{display:inline-block;background:#B08D3C;color:#fff;font:700 .8rem system-ui,sans-serif;
letter-spacing:.12em;padding:.28rem .7rem;border-radius:.3rem}
.when{color:#666;font:600 .9rem system-ui,sans-serif;margin-left:.5rem}
.three{display:flex;gap:.7rem;margin:1rem 0}
.card{flex:1;border:1px solid #e3e3e3;border-radius:.6rem;padding:.7rem .9rem;background:#fafafa}
.card span{display:block;color:#666;font:600 .85rem system-ui,sans-serif}
.card strong{font:800 2rem system-ui,sans-serif;color:#0B2545}
.card.top{border:2px solid #B08D3C;background:#fbf8f1}
.meter{border-left:4px solid #B08D3C;background:#fbf8f1;padding:.7rem 1rem;margin:1rem 0;border-radius:.3rem}
.bar{height:.55rem;background:#e8e2d2;border-radius:.3rem;margin:.5rem 0;overflow:hidden}
.bar i{display:block;height:100%;background:#B08D3C}
.meter small{color:#555}
.short{border:1px solid #e3e3e3;border-radius:.4rem;padding:.6rem 1rem;margin:1rem 0;background:#fff}
.short ul{margin:.3rem 0 0;padding-left:1.2rem}
"""


def page(f: Mapping, board: Mapping) -> str:
    from . import render
    e = html.escape
    cfg = frozen()
    third = "33%"
    b = cfg["base_b"]
    home, away = _short(f["home"]), _short(f["away"])

    def last5(rows):
        if not rows:
            return "<li>None in the data.</li>"
        return "".join("<li>{} {} {}: {}-{}</li>".format(
            e(r["date"]), "vs" if r["home"] else "at", e(_short(r["against"])),
            r["for"], r["against_goals"]) for r in rows)

    result = ""
    if f["result"]:
        r = f["result"]
        result = ("<h2>After the match</h2><p>Full time: {} {}-{} {}. Our Brier score for "
                  "this match was {:.3f} (one third each: {:.3f}; past frequencies: {:.3f}). "
                  "Lower is better. Everything above this line is as it was before the "
                  "match.</p>".format(e(home), r["ft"][0], r["ft"][1], e(away), r["brier"],
                                      r["brier_third"], r["brier_base_b"]))
    verdict = ("Too early to say: {} of {} matches scored.".format(board["scored"], P.FEWEST_LIVE)
               if board["verdict"] == "too early" else
               "{} scored matches: {}.".format(board["scored"], board["verdict"]))
    tbl = "".join("<tr><td>{}</td><td class=\"n\">{}</td><td class=\"n\">{}</td>"
                  "<td class=\"n\">{}</td></tr>".format(n, _pct(p), _pct(bb), third)
                  for n, p, bb in zip(("{} win".format(home), "Draw", "{} win".format(away)),
                                      f["probs"], b))
    cards = "".join('<div class="card{}"><span>{}</span><strong>{}</strong></div>'.format(
        " top" if p == max(f["probs"]) else "", n, _pct(p))
        for n, p in zip(("{} win".format(home), "Draw", "{} win".format(away)), f["probs"]))
    fill = min(100, round(100 * board["scored"] / P.FEWEST_LIVE))
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{home} vs {away}: our forecast</title>
<style>{style}{extra}</style></head><body>
<p class="note"><a href="../{index}">All football forecasts</a></p>
<div class="fc"><span class="pill">FORECAST</span> <span class="when">{league} &middot; {day}</span></div>
<h1>{home} vs {away}</h1>
<p>Made {made} UTC, before the match. A forecast is never edited, even when it turns out wrong.</p>
<div class="three">{cards}</div>
<div class="meter"><b>Skill or luck?</b> {verdict}
<div class="bar"><i style="width:{fill}%"></i></div>
<small>{scored} of {fewest} scored matches needed before we say anything about skill. <a href="../{index}">The scoreboard</a>.</small></div>
<div class="short"><b>Source and analysis, in short</b>
<ul><li><b>Source:</b> <a href="{source}">openfootball</a> past results (public domain) and this season's results from <a href="https://www.football-data.org">Football-Data.org</a>. Nothing else: no odds, no news, no line-ups.</li>
<li><b>Data used:</b> {nh} earlier matches of {home}, {na} of {away}, and the league's averages.</li>
<li><b>Analysis:</b> attack and defence of each team, recent matches counted more, gives expected goals ({home} {xh:.2f}, {away} {xa:.2f}); goals as Poisson counts give the three chances.</li>
<li><b>Checked on:</b> {ntest:,} past matches before use. Details below.</li></ul></div>
<p><img src="../charts/{id}/chart.png" alt="Our probabilities for {home} vs {away}" width="100%"></p>
<h2>The forecast</h2>
<table><thead><tr><th>Result</th><th class="n">QOIROT</th><th class="n">Past frequencies</th><th class="n">One third each</th></tr></thead><tbody>{tbl}</tbody></table>
<h2>Where the numbers come from</h2>
<ol>
<li><b>Source:</b> past results from <a href="{source}">openfootball</a> (public domain) and this season's results from <a href="https://www.football-data.org">Football-Data.org</a>, read before this forecast. Nothing else: no odds, no news, no line-ups, no injuries.</li>
<li><b>History:</b> {home} has {nh} earlier matches in the data, {away} has {na}. Their last five:
<ul><li>{home}<ul>{l5h}</ul></li><li>{away}<ul>{l5a}</ul></li></ul></li>
<li><b>League averages</b> from all earlier matches: {mh:.2f} goals per match for the home side, {ma:.2f} for the away side.</li>
<li><b>Attack and defence</b> of each team: its goals scored and conceded, recent matches counted more (half-life {hl} days), each compared with what an average team would have done in the same matches, and pulled towards 1 by {k} imaginary average matches. {home}: attack {ah:.2f}, defence {dh:.2f}. {away}: attack {aa:.2f}, defence {da:.2f}. (Above 1 means more goals scored; for defence, above 1 means more goals conceded.)</li>
<li><b>Expected goals:</b> {home} {xh:.2f}, {away} {xa:.2f}.</li>
<li><b>From goals to results:</b> goals as independent Poisson counts up to ten each; the chance of each score is in the chart, and the three results are added up from it.</li>
</ol>
<h2>Why this model may be used</h2>
<p>The plan was written before any result was read: <a href="{repo}/blob/main/{doc}">the pre-registration</a>. On {ntest:,} past matches (seasons 2022-23 to 2025-26) with settings frozen beforehand, the mean Brier score was {bm:.3f}, against {bb:.3f} for past frequencies and {bt:.3f} for one third each; the 95% range of the gap to past frequencies was entirely in our favour. <b>We have no betting odds for past matches, so we do not claim to beat the market.</b></p>
<h2>What this does not say</h2>
<ul>
<li>That the favourite will win: a 50% chance loses half the time, and a 20% chance happens one time in five.</li>
<li>Anything the model cannot see: injuries, line-ups, tactics, motivation, weather, referees.</li>
<li>That this is a bet to place. A statistical forecast, not betting advice, not a tip.</li>
</ul>
{result}
<p class="note">{credit}</p>
</body></html>
""".format(credit=P.LIVE_CREDIT, home=e(home), away=e(away), index=INDEX, league=e(LEAGUE_NAMES[f["league"]]),
           day=e(f["date"]), made=e(f["made_at"].replace("T", " ").replace("Z", "")),
           style=render.STYLE, extra=EXTRA, cards=cards, fill=fill, scored=board["scored"],
           fewest=P.FEWEST_LIVE, id=e(f["id"]), tbl=tbl, verdict=e(verdict),
           source=SOURCE, nh=f["past_matches"][0], na=f["past_matches"][1],
           l5h=last5(f["last5"][0]), l5a=last5(f["last5"][1]),
           mh=f["league_avg"][0], ma=f["league_avg"][1], hl=f["params"]["half_life"],
           k=f["params"]["k"], ah=f["attack"][0], dh=f["defence"][0], aa=f["attack"][1],
           da=f["defence"][1], xh=f["xg"][0], xa=f["xg"][1], repo=REPO, doc=P.DOC,
           ntest=cfg["n_test"], bm=cfg["brier_model"], bb=cfg["brier_base_b"],
           bt=cfg["brier_third"], result=result)


def league_file(league: str) -> str:
    return "football-{}.html".format(league.replace(".", ""))


def league_links(active: str = None) -> str:
    """One link per league, and one for all of them."""
    e = html.escape
    items = [("All leagues", INDEX, active is None)] + [
        (name, league_file(lg), lg == active) for lg, name in LEAGUE_NAMES.items()]
    return "<p>{}</p>".format(" · ".join(
        "<strong>{}</strong>".format(e(n)) if on else "<a href=\"{}\">{}</a>".format(f, e(n))
        for n, f, on in items))


def index_page(kept: list, league: str = None) -> str:
    from . import render
    e = html.escape
    board = scoreboard(kept)
    shown = [f for f in kept if league in (None, f["league"])]
    name = LEAGUE_NAMES[league] if league else "European leagues"
    rows = "".join(
        "<tr><td>{}</td><td><a href=\"{}/{}.html\">{} vs {}</a></td><td>{}</td>"
        "<td class=\"n\">{} / {} / {}</td><td>{}</td></tr>".format(
            e(f["date"]), PAGE_DIR, e(f["id"]), e(_short(f["home"])), e(_short(f["away"])),
            e(LEAGUE_NAMES[f["league"]]), _pct(f["probs"][0]), _pct(f["probs"][1]),
            _pct(f["probs"][2]),
            e("{}-{}".format(*f["result"]["ft"])) if f["result"] else "")
        for f in sorted(shown, key=lambda f: (f["date"], f["id"]), reverse=True))
    if board["scored"]:
        line = ("Mean Brier score so far (lower is better): QOIROT {:.3f}, past frequencies {:.3f}, "
                "one third each {:.3f}.".format(board["brier"], board["brier_base_b"],
                                                  board["brier_third"]))
    else:
        line = "No match has been scored yet."
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Football forecasts, {name}: skill or luck?</title>
<style>{style}</style></head><body>
<p class="note"><a href="forecasts.html">All forecasts</a></p>
<h1>Football forecasts, {name}: skill or luck?</h1>
{leagues}
<p>We forecast European league matches before they are played and keep every forecast as it was. The question is the one we ask of everybody else: is this skill, or luck?</p>
<h2>Scoreboard</h2>
<p>All leagues together: {made} forecasts made, {scored} scored. {verdict} {line} A verdict needs at least {fewest} scored matches.</p>
<h2>Every forecast, {name}</h2>
{table}
<p>Method and the plan written before any result: <a href="{repo}/blob/main/{doc}">pre-registration</a>. A statistical forecast, not betting advice.</p>
<p class="note">{credit}</p>
</body></html>
""".format(style=render.STYLE, made=board["made"], scored=board["scored"], name=e(name),
           table=("<table><thead><tr><th>Date</th><th>Match</th><th>League</th><th class=\"n\">Home / draw / away</th>"
                  "<th>Result</th></tr></thead><tbody>" + rows + "</tbody></table>") if shown else
           "<p>No forecast for this league yet. We forecast a match two to eight days before it is played, "
           "and none is in that window now (for example in a winter break). Forecasts appear here as soon as there is one.</p>",
           leagues=league_links(league),
           verdict=e("Too early to say." if board["verdict"] == "too early"
                     else board["verdict"].capitalize() + "."),
           line=e(line), fewest=P.FEWEST_LIVE, rows=rows, repo=REPO, doc=P.DOC, credit=P.LIVE_CREDIT)


def write(into, held=None) -> list:
    kept = load()
    if not kept:
        return []                   # nothing forecast yet: no empty page
    board = scoreboard(kept)
    into = Path(into)
    out = []
    (into / INDEX).write_text(index_page(kept), encoding="utf-8")
    out.append(into / INDEX)
    for lg in LEAGUE_NAMES:
        (into / league_file(lg)).write_text(index_page(kept, lg), encoding="utf-8")
        out.append(into / league_file(lg))
    (into / PAGE_DIR).mkdir(parents=True, exist_ok=True)
    for f in kept:
        t = into / PAGE_DIR / "{}.html".format(f["id"])
        t.write_text(page(f, board), encoding="utf-8")
        out.append(t)
        made = chart_path(f)
        if made.exists():
            folder = into / "charts" / f["id"]
            folder.mkdir(parents=True, exist_ok=True)
            (folder / made.name).write_bytes(made.read_bytes())
    return out


def _posted(held: Mapping, f: Mapping) -> bool:
    runs = held.get("runs") or {}
    return any(rec.get("id") for pid in ("fpost-" + f["id"], "fresult-" + f["id"])
               for rec in (runs.get(pid) or {}).values())


def refresh_charts(kept: list, held: Mapping, stamp: str = None, version: str = None) -> int:
    """When the way the pictures are drawn changes (CHART_VERSION), delete the pictures
    of forecasts whose posts were not said yet, so they are drawn again. A picture
    that went out with a post is never redrawn."""
    stamp, version = stamp or STAMP, version or CHART_VERSION
    path = Path(stamp)
    if path.exists() and path.read_text().strip() == version:
        return 0
    n = 0
    for f in kept:
        if _posted(held, f):
            continue
        for made in (chart_path(f), result_path(f)):
            if made.exists():
                made.unlink()
                n += 1
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(version + "\n")
    return n


def main(argv=None) -> int:
    from . import football_current as C
    from . import links
    today = date.today()
    data = F.refresh(today=today)
    data, _ = C.merged(data, today)       # the current season, fresh, in memory only
    kept = load()
    scored = score(data, kept)
    new = forecast(data, kept, today)
    for lg, rows in data.items():
        if F.stale(rows, today):
            print("{}: the source has no scores for matches before {}; no forecast".format(
                lg, (today - timedelta(days=P.STALE_AFTER_DAYS)).isoformat()))
    kept += new
    redrawn = refresh_charts(kept, links.load())
    if redrawn:
        print("{} pictures of posts not yet said are drawn again".format(redrawn))
    for f in kept:
        if not chart_path(f).exists():
            draw(f, chart_path(f), scoreboard(kept)["scored"])   # drawn once, kept
    for f in kept:
        if f["result"] and not result_path(f).exists():
            draw_result(f, result_path(f), scoreboard(kept)["scored"])
    save(kept)
    print("scored {}, new forecasts {}, in all {}".format(scored, len(new), len(kept)))
    from . import season_live
    print("season forecasts: scored {}, new {}, in all {}".format(*season_live.run(data, today)))
    from . import football_weekly
    if football_weekly.prepare(kept, today):
        print("the week's picture is drawn")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
