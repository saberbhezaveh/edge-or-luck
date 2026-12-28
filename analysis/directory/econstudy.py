"""The economic-releases study: can a simple model forecast the direction of US inflation and unemployment?

Fixed words filled with numbers read from `data/econ/backtest.json` (the backtest planned in
`docs/preregistration-econ.md`, run once; words approved by the owner, 2026-12-27). Nothing writes
text at run time; a number that does not add up stops the page and the posts. It has the same
shape as `pollstudy.py`, so `publish_study` can say it.
"""
import html
import json
from pathlib import Path
from typing import List, Mapping, Optional, Tuple

from analysis.directory import charts, econ_plan as P, links, posts, render

ROOT = Path(__file__).resolve().parents[2]
ID = "study-econ-direction"
PAGE = "studies/econ-direction.html"
PLAN_DOC = P.DOC
TITLE = "Can a simple model forecast the direction of US inflation and unemployment?"
MARKER = "inflation"
SOURCE = "Data: U.S. Bureau of Labor Statistics."
NAMES = {"cpi": "Consumer prices", "unemployment": "Unemployment"}
FIRST, LAST = 2016, 2025


class Inconsistent(ValueError):
    """The result does not add up; nothing is written or said."""


def load(path: str = None) -> Optional[dict]:
    p = Path(path or ROOT / P.BACKTEST)
    return json.loads(p.read_text()) if p.exists() else None


def facts(result: Mapping) -> Mapping:
    out = {}
    for name in P.SERIES:
        r = result[name]
        lo, hi = r["ci"]
        out[name] = {"n": r["n_test"], "model": r["brier_model"], "freq": r["brier_b"],
                     "third": r["brier_third"], "gap": r["gap_vs_b"], "lo": lo, "hi": hi,
                     "hit": r["most_likely_hit"], "window": r["best"][0], "weight": r["best"][1],
                     "calibration": r["calibration"], "passes": r["passes"]}
        if r["passes"] or not lo <= hi or abs(r["brier_third"] - 2 / 3) > 1e-9:
            raise Inconsistent(name + ": the result is not the one the words describe")
    if len({v["n"] for v in out.values()}) != 1:
        raise Inconsistent("the two series have different test months")
    c, u = out["cpi"], out["unemployment"]
    if not (c["lo"] < 0 < c["hi"] and c["model"] < c["freq"]):
        raise Inconsistent("consumer prices: not 'within luck'")
    if not (u["lo"] > 0 and u["model"] > u["freq"]):
        raise Inconsistent("unemployment: not 'worse'")
    out["n"] = c["n"]
    return out


def article_url() -> str:
    return "{}/{}".format(posts.site(), PAGE)


def _plan() -> str:
    return "{}/blob/main/{}".format(posts.REPO, PLAN_DOC)


def _result(f: Mapping) -> str:
    c, u = f["cpi"], f["unemployment"]
    return ("Consumer prices: model {:.3f}, plain past frequencies {:.3f}, one third each {:.3f}. The gap to the "
            "frequencies ({:+.3f}) is smaller than its 95% range ({:+.3f} to {:+.3f}): not distinguishable from "
            "luck. Unemployment: model {:.3f}, frequencies {:.3f}, so worse (gap {:+.3f}, range {:+.3f} to "
            "{:+.3f}). The most likely outcome happened in {:.0f}% of price months and {:.0f}% of unemployment "
            "months.\nBy our rule, neither is forecast live.").format(
                c["model"], c["freq"], c["third"], c["gap"], c["lo"], c["hi"],
                u["model"], u["freq"], u["gap"], u["lo"], u["hi"], 100 * c["hit"], 100 * u["hit"])


def telegram(f: Mapping, link: str) -> str:
    return (
        "STUDY \u00b7 Can a simple model forecast the direction of US inflation and unemployment?\n\n"
        "Method. For {n} months ({first}-{last}) we asked, before each month's figure came out: will the "
        "monthly change of US consumer prices, and the unemployment rate, be lower than, the same as, or "
        "higher than the month before? The model used only the last 6 to 24 months of the figure itself "
        "(setting chosen on 2006-2015, then frozen) and gave three probabilities. Score: Brier (0.667 is "
        "always one third; lower is better). {source} The plan and the pass rule were written before the "
        "run.\n\n"
        "Result. {result}\n\n"
        "How to read it. Past figures are as revised today, not as first published. 2020 is in. Analysts' "
        "forecasts are not open data, so nothing here says how they do. This is about one simple model, "
        "not about whether anyone can forecast these figures. Not advice.\n\n"
        "Full analysis and data: {link}\nPlan written before any result: {plan}").format(
            n=f["n"], first=FIRST, last=LAST, source=SOURCE, result=_result(f), link=link, plan=_plan())


def _short(f: Mapping) -> str:
    c, u = f["cpi"], f["unemployment"]
    return ("STUDY \u00b7 Can a simple model forecast the direction of US inflation and unemployment?\n"
            "{n} months, {first}-{last}, plan written first. Prices: model {a:.3f} vs {b:.3f} for plain "
            "frequencies, within luck. Unemployment: {c:.3f} vs {d:.3f}, worse. So neither is forecast "
            "live.").format(n=f["n"], first=FIRST, last=LAST, a=c["model"], b=c["freq"],
                            c=u["model"], d=u["freq"])


def bluesky(f: Mapping) -> str:
    text = _short(f) + "\nFull analysis"
    if len(text) > posts.BLUESKY_LIMIT:             # a fixed order of what yields first
        text = text.replace(", plan written first.", ".")
    if len(text) > posts.BLUESKY_LIMIT:
        text = text.replace(" for plain frequencies", " for frequencies")
    return text


def mastodon(f: Mapping, link: str) -> str:
    return _short(f) + "\nFull analysis: {}".format(link)


def _table(headers: list, rows: list) -> str:
    return ("| " + " | ".join(headers) + " |\n|" + "---|" * len(headers) + "\n" +
            "".join("| " + " | ".join(str(c) for c in r) + " |\n" for r in rows))


def _score_rows(f: Mapping) -> list:
    return [[NAMES[k], "{:.3f}".format(f[k]["model"]), "{:.3f}".format(f[k]["freq"]),
             "{:.3f}".format(f[k]["third"]), "{:+.3f}".format(f[k]["gap"]),
             "{:+.3f} to {:+.3f}".format(f[k]["lo"], f[k]["hi"]), "{:.0f}%".format(100 * f[k]["hit"])]
            for k in P.SERIES]


SCORE_HEAD = ["Series", "Model", "Past frequencies", "One third each", "Gap to frequencies",
              "95% range of the gap", "Most likely outcome happened"]


def _calib_rows(f: Mapping, name: str) -> list:
    out = []
    for b in f[name]["calibration"]:
        if not b["n"]:
            continue
        out.append(["{:.1f}-{:.1f}".format(b["low"], b["low"] + 0.1), b["n"],
                    "{:.0f}%".format(100 * b["mean_chance"]), "{:.0f}%".format(100 * b["share"]),
                    b["reading"]])
    return out


CALIB_HEAD = ["Chance given", "Cases", "Average chance", "Happened", "Reading"]
READ = ("Past figures are as revised today, not as first published. 2020 is in. Analysts' forecasts are not "
        "open data, so nothing here says how they do. This is about one simple model, not about whether "
        "anyone can forecast these figures. Not advice.")


def devto(f: Mapping, link: str) -> Tuple[str, str]:
    title = TITLE
    md = (
        "For {n} months ({first}-{last}) we asked, before each month's figure came out: will the monthly "
        "change of US consumer prices, and the unemployment rate, be lower than, the same as, or higher than "
        "the month before?\n\n"
        "## What we did\n\nThe model used only the last 6 to 24 months of the figure itself (window and "
        "weighting chosen on 2006-2015, then frozen) and gave three probabilities. Score: Brier (0.667 is "
        "always one third; lower is better). The plan and the pass rule were written before the run, and the "
        "run was made once. {source}\n\n"
        "## Result\n\n{result}\n\n{score}\n"
        "## Were the chances right?\n\nFor each chance the model gave, how often did the outcome happen? "
        "\"Too few\" means fewer than 30 cases.\n\n**Consumer prices**\n\n{c1}\n**Unemployment**\n\n{c2}\n"
        "## How to read it\n\n{read}\n\n"
        "## Check it yourself\n\n- The article, with every number: {link}\n- Plan written before any "
        "result: {plan}\n- Code: {repo}\n").format(
            n=f["n"], first=FIRST, last=LAST, source=SOURCE, result=_result(f),
            score=_table(SCORE_HEAD, _score_rows(f)),
            c1=_table(CALIB_HEAD, _calib_rows(f, "cpi")), c2=_table(CALIB_HEAD, _calib_rows(f, "unemployment")),
            read=READ, link=link, plan=_plan(), repo=posts.REPO)
    return title, md


def texts(result: Mapping) -> Mapping:
    f = facts(result)
    link = article_url()
    return {"bluesky": bluesky(f), "mastodon": mastodon(f, link), "telegram": telegram(f, link),
            "devto": devto(f, link), "facts": f}


BLUESKY_LINKS = (("Full analysis", article_url()),)


def chart_path(base: Path = None) -> Path:
    return (base or charts.CHARTS) / ID / "chart.png"


def draw(result: Mapping, target: Path) -> Path:
    f = facts(result)
    plt = charts._plt()
    fig = charts._frame(
        plt, "Can a simple model forecast US inflation and jobs?",
        "{} months, {}-{}. Brier score of three-way chances (lower, same, higher); lower is better.".format(
            f["n"], FIRST, LAST),
        "Model vs plain past frequencies vs one third each. Plan and pass rule written before the run.",
        "Data: U.S. Bureau of Labor Statistics. Neither series passed, so neither is forecast live.")
    ax = fig.add_axes([0.07, 0.2, 0.89, 0.55], facecolor=charts.SURFACE)
    colors = [("Model", "#0B2545", "model"), ("Past frequencies", "#B08D3C", "freq"),
              ("One third each", "#9AA0A6", "third")]
    width = 0.25
    for j, (label, color, key) in enumerate(colors):
        xs = [i + (j - 1) * (width + 0.02) for i in range(2)]
        vals = [f[k][key] for k in P.SERIES]
        ax.bar(xs, vals, width, color=color, label=label)
        for x, v in zip(xs, vals):
            ax.text(x, v + 0.012, "{:.3f}".format(v), ha="center", va="bottom", size=11.5, color=charts.INK)
    ax.set_xticks(range(2))
    ax.set_xticklabels([NAMES[k] for k in P.SERIES], size=13)
    ax.set_ylim(0, 0.9)
    ax.set_yticks([])
    for s in ("top", "right", "left", "bottom"):
        ax.spines[s].set_visible(False)
    ax.legend(loc="upper center", ncol=3, frameon=False, fontsize=11.5, bbox_to_anchor=(0.5, 1.0))
    charts._save(fig, target)
    charts.check_image(target)
    return target


def images(result: Mapping, base: Path = None):
    path = chart_path(base)
    if not path.exists():
        draw(result, path)
    f = facts(result)
    alt = ("Brier score, {}-{}. Consumer prices: model {:.3f}, past frequencies {:.3f}, one third each {:.3f}. "
           "Unemployment: model {:.3f}, past frequencies {:.3f}, one third each {:.3f}. Lower is better.".format(
               FIRST, LAST, f["cpi"]["model"], f["cpi"]["freq"], f["cpi"]["third"],
               f["unemployment"]["model"], f["unemployment"]["freq"], f["unemployment"]["third"]))
    return [(ID, path.read_bytes(), alt)]


def cover_url() -> str:
    return "{}data/directory/charts/{}/chart.png".format(posts.RAW, ID)


def _html_table(headers: list, rows: list) -> str:
    esc = html.escape
    return ("<table><thead><tr>{}</tr></thead><tbody>{}</tbody></table>".format(
        "".join("<th>{}</th>".format(esc(h)) for h in headers),
        "".join("<tr>{}</tr>".format("".join("<td>{}</td>".format(esc(str(c))) for c in r)) for r in rows)))


def page(result: Mapping, held: Mapping = None) -> str:
    esc = html.escape
    f = facts(result)
    said = ""
    if held:
        urls = links.urls(held, ID)
        if urls:
            said = "<h2>Where it was said</h2><ul>{}</ul>".format("".join(
                '<li><a href="{}">{}</a></li>'.format(esc(u), esc(n.title())) for n, u in urls.items()))
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<style>{style}</style></head><body>
<p class="note"><a href="../forecasts.html">All forecasts</a></p>
<h1>{title}</h1>
<p>{source} A one-off check, plan written before the numbers, run once.</p>
<img src="../charts/{id}/chart.png" alt="The chart that goes with this study" style="max-width:100%">
<h2>What we did</h2>
<p>For {n} months ({first}-{last}) we asked, before each month's figure came out: will the monthly change of US consumer prices, and the unemployment rate, be lower than, the same as, or higher than the month before? The model used only the last 6 to 24 months of the figure itself (window and weighting chosen on 2006-2015, then frozen) and gave three probabilities. Score: Brier (0.667 is always one third; lower is better).</p>
<h2>Result</h2>
<p>{result}</p>
{score}
<h2>Were the chances right?</h2>
<p>For each chance the model gave, how often did the outcome happen? "Too few" means fewer than 30 cases.</p>
<h3>Consumer prices</h3>
{c1}
<h3>Unemployment</h3>
{c2}
<h2>How to read it</h2>
<p>{read}</p>
<h2>Check it yourself</h2>
<p>The plan: <a href="{repo}/blob/main/{plan}">the pre-registration</a>. The data: <a href="https://www.bls.gov/data/">U.S. Bureau of Labor Statistics</a>.</p>
{said}
<p class="note">{source}</p>
</body></html>
""".format(id=ID, title=esc(TITLE), style=render.STYLE, source=esc(SOURCE), n=f["n"], first=FIRST, last=LAST,
           result=esc(_result(f)).replace("\n", "<br>"), score=_html_table(SCORE_HEAD, _score_rows(f)),
           c1=_html_table(CALIB_HEAD, _calib_rows(f, "cpi")), c2=_html_table(CALIB_HEAD, _calib_rows(f, "unemployment")),
           read=esc(READ), repo=posts.REPO, plan=PLAN_DOC, said=said)


def write(into: Path, held: Mapping = None) -> List[Path]:
    result = load()
    if result is None:
        return []
    held = links.load() if held is None else held
    target = Path(into) / PAGE
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(page(result, held), encoding="utf-8")
    if chart_path().exists():                        # the picture the posts carry, put beside the page
        folder = Path(into) / "charts" / ID          # (the site build has no chart library: it only copies)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "chart.png").write_bytes(chart_path().read_bytes())
    return [target]
