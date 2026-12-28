"""The gas-storage study: does a simple model tell whether a week's change in US natural gas storage is above its usual change?

Fixed words filled with numbers read from `data/econ/gas-backtest.json` (the backtest planned in
`docs/preregistration-gas.md`, run once, gate not passed). Nothing writes text at run time; a number that
does not add up stops the page and the posts. Same shape as `econstudy.py`, so `publish_study` can say it.
"""
import html
import json
from pathlib import Path
from typing import List, Mapping, Optional, Tuple

from analysis.directory import charts, gas_plan as P, links, posts, render

ROOT = Path(__file__).resolve().parents[2]
ID = "study-gas-storage"
PAGE = "studies/gas-storage.html"
PLAN_DOC = P.DOC
TITLE = "Can a simple model tell if US gas storage will beat its usual change?"
MARKER = "gas"
SOURCE = P.CREDIT
FIRST, LAST = 2021, 2025


class Inconsistent(ValueError):
    """The result does not add up; nothing is written or said."""


def load(path: str = None) -> Optional[dict]:
    p = Path(path or ROOT / P.BACKTEST)
    return json.loads(p.read_text()) if p.exists() else None


def facts(r: Mapping) -> Mapping:
    lo, hi = r["ci"]
    if r["passes"] or not lo <= hi or not (lo < 0 < hi) or not r["brier_model"] > r["brier_b"]:
        raise Inconsistent("the result is not the one the words describe")
    return {"n": r["n_test"], "model": r["brier_model"], "freq": r["brier_b"], "half": r["brier_half"],
            "gap": r["gap_vs_b"], "lo": lo, "hi": hi, "hit": r["hit"], "base": r["base_rate_train"],
            "weeks": r["best"][0], "calibration": r["calibration"]}


def article_url() -> str:
    return "{}/{}".format(posts.site(), PAGE)


def _plan() -> str:
    return "{}/blob/main/{}".format(posts.REPO, PLAN_DOC)


def _result(f: Mapping) -> str:
    return ("Model {:.4f}, plain past share of weeks above usual {:.4f}, always 50% {:.4f}. The gap to the past "
            "share ({:+.4f}) is smaller than its 95% range ({:+.4f} to {:+.4f}), and it points the wrong way: "
            "not better than luck. The model named the right side in {:.0f}% of weeks.\n"
            "By our rule, it is not forecast live.").format(
                f["model"], f["freq"], f["half"], f["gap"], f["lo"], f["hi"], 100 * f["hit"])


READ = ("Past figures are as revised today, not as first published. The question takes the season away: storage "
        "always rises in summer and falls in winter, so the question is whether a week beats its usual change "
        "(the mean of the same week in the 5 years before). This is about one simple model, not about whether "
        "anyone can forecast storage. A figure of stored gas, not a price. Not advice.")


def _method(f: Mapping) -> str:
    return ("For {n} weeks ({first}-{last}) we asked, two weeks before each week ended: will the change in US "
            "natural gas in storage be above or below its usual change for that week? The model looked at the "
            "last 1 to 4 weeks of surprises (setting chosen on 2016-2020, then frozen) and gave one probability. "
            "Score: Brier (0.25 is always 50%; lower is better).").format(n=f["n"], first=FIRST, last=LAST)


def telegram(f: Mapping, link: str) -> str:
    return (
        "STUDY \u00b7 Can a simple model tell if US gas storage will beat its usual change?\n\n"
        "Method. {method} {source} The plan and the pass rule were written before the run, and the run was "
        "made once.\n\nResult. {result}\n\nHow to read it. {read}\n\n"
        "Full analysis and data: {link}\nPlan written before any result: {plan}").format(
            method=_method(f), source=SOURCE, result=_result(f), read=READ, link=link, plan=_plan())


def _short(f: Mapping) -> str:
    return ("STUDY \u00b7 Can a simple model tell if US gas storage will beat its usual change?\n"
            "{n} weeks, {first}-{last}, plan written first. Model {a:.4f} vs {b:.4f} for the plain past share: "
            "not better than luck. So it is not forecast live.").format(
                n=f["n"], first=FIRST, last=LAST, a=f["model"], b=f["freq"])


def bluesky(f: Mapping) -> str:
    text = _short(f) + "\nFull analysis"
    if len(text) > posts.BLUESKY_LIMIT:
        text = text.replace(", plan written first.", ".")
    return text


def mastodon(f: Mapping, link: str) -> str:
    return _short(f) + "\nFull analysis: {}".format(link)


def _table(headers: list, rows: list) -> str:
    return ("| " + " | ".join(headers) + " |\n|" + "---|" * len(headers) + "\n" +
            "".join("| " + " | ".join(str(c) for c in r) + " |\n" for r in rows))


SCORE_HEAD = ["Model", "Past share above usual", "Always 50%", "Gap to past share", "95% range of the gap",
              "Right side named"]
CALIB_HEAD = ["Chance given", "Cases", "Average chance", "Happened", "Reading"]


def _score_rows(f: Mapping) -> list:
    return [["{:.4f}".format(f["model"]), "{:.4f}".format(f["freq"]), "{:.4f}".format(f["half"]),
             "{:+.4f}".format(f["gap"]), "{:+.4f} to {:+.4f}".format(f["lo"], f["hi"]),
             "{:.0f}%".format(100 * f["hit"])]]


def _calib_rows(f: Mapping) -> list:
    return [["{:.1f}-{:.1f}".format(b["low"], b["low"] + 0.1), b["n"], "{:.0f}%".format(100 * b["mean_chance"]),
             "{:.0f}%".format(100 * b["share"]), b["reading"]] for b in f["calibration"] if b["n"]]


def devto(f: Mapping, link: str) -> Tuple[str, str]:
    md = ("{method}\n\n## Result\n\n{result}\n\n{score}\n## Were the chances right?\n\nFor each chance the model "
          "gave, how often did the outcome happen? \"Too few\" means fewer than 30 cases.\n\n{calib}\n"
          "## How to read it\n\n{read}\n\n## Check it yourself\n\n- The article, with every number: {link}\n"
          "- Plan written before any result: {plan}\n- Code: {repo}\n").format(
              method=_method(f), result=_result(f), score=_table(SCORE_HEAD, _score_rows(f)),
              calib=_table(CALIB_HEAD, _calib_rows(f)), read=READ, link=link, plan=_plan(), repo=posts.REPO)
    return TITLE, md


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
        plt, "Can a simple model forecast US gas storage?",
        "{} weeks, {}-{}. Brier score of a yes/no chance; lower is better.".format(f["n"], FIRST, LAST),
        "Model vs plain past share vs always 50%. Plan and pass rule written before the run.",
        "Data: U.S. Energy Information Administration. It did not pass, so it is not forecast live.")
    ax = fig.add_axes([0.07, 0.2, 0.89, 0.55], facecolor=charts.SURFACE)
    bars = [("Model", "#0B2545", f["model"]), ("Past share", "#B08D3C", f["freq"]), ("Always 50%", "#9AA0A6", f["half"])]
    for i, (label, color, v) in enumerate(bars):
        ax.bar(i, v, 0.55, color=color)
        ax.text(i, v + 0.012, "{:.4f}".format(v), ha="center", va="bottom", size=13, color=charts.INK)
    ax.set_xticks(range(3))
    ax.set_xticklabels([b[0] for b in bars], size=13)
    ax.set_ylim(0, 0.34)
    ax.set_yticks([])
    for s in ("top", "right", "left", "bottom"):
        ax.spines[s].set_visible(False)
    charts._save(fig, target)
    charts.check_image(target)
    return target


def images(result: Mapping, base: Path = None):
    path = chart_path(base)
    if not path.exists():
        draw(result, path)
    f = facts(result)
    alt = ("Brier score, {}-{}. Model {:.4f}, past share {:.4f}, always 50% {:.4f}. Lower is better.".format(
        FIRST, LAST, f["model"], f["freq"], f["half"]))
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
<img src="../charts/{id}/chart.png" alt="Brier score of the model, the plain past share and always 50%" style="max-width:100%">
<h2>What we did</h2>
<p>{method}</p>
<h2>Result</h2>
<p>{result}</p>
{score}
<h2>Were the chances right?</h2>
<p>For each chance the model gave, how often did the outcome happen? "Too few" means fewer than 30 cases.</p>
{calib}
<h2>How to read it</h2>
<p>{read}</p>
<h2>Check it yourself</h2>
<p>The plan: <a href="{repo}/blob/main/{plan}">the pre-registration</a>. The data: <a href="https://www.eia.gov/naturalgas/storage/">U.S. Energy Information Administration</a>.</p>
{said}
<p class="note">{source}</p>
</body></html>
""".format(title=esc(TITLE), style=render.STYLE, source=esc(SOURCE), id=ID, method=esc(_method(f)),
           result=esc(_result(f)).replace("\n", "<br>"), score=_html_table(SCORE_HEAD, _score_rows(f)),
           calib=_html_table(CALIB_HEAD, _calib_rows(f)), read=esc(READ), repo=posts.REPO, plan=PLAN_DOC, said=said)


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
