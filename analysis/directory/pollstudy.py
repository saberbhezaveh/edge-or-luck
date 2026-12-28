"""The polls study: how far did the final polls miss? US two-party races, 2000-2022.

Fixed words filled with numbers computed from `data/polls/polls.json` (planned in
`docs/preregistration-polls.md`; words approved by the owner, 2026-12-27). Nothing
writes text at run time; a number that does not add up stops the page and the posts.
No candidate is named anywhere. It has the same shape as `coinflip.py`, so
`publish_study` can say it.
"""
import html
import math
from pathlib import Path
from typing import List, Mapping, Optional, Tuple

from analysis.directory import charts, links, polls, polls_plan as P, posts, render

ROOT = Path(__file__).resolve().parents[2]
ID = "study-polls-miss"
PAGE = "studies/polls-miss.html"
PLAN_DOC = P.DOC
TITLE = "How far did the final polls miss? US races, 2000-2022"
MARKER = "polls"
SOURCE = "Data: FiveThirtyEight's open polls archive (CC BY 4.0)."
YEARS_TOLD = (2012, 2014, 2016, 2018, 2020)
FIRST = 2000


class Inconsistent(ValueError):
    """The result does not add up; nothing is written or said."""


def load(path: str = None) -> Optional[list]:
    return polls.load(path) if Path(path or P.RESULTS).exists() else None


def _n(x: int) -> str:
    return "{:,}".format(x)


def facts(rows: list) -> Mapping:
    races = [r for r in polls.snapshot(rows).values() if r["cycle"] >= FIRST]
    if not races:
        raise Inconsistent("no races")
    err = lambda r: r["actual"] - r["average"]                          # noqa: E731
    rms = lambda rs: math.sqrt(sum(err(r) ** 2 for r in rs) / len(rs))   # noqa: E731
    by_type = {t: rms([r for r in races if r["type"] == t]) for t in P.TYPES}
    count = {t: sum(1 for r in races if r["type"] == t) for t in P.TYPES}
    if sum(count.values()) != len(races):
        raise Inconsistent("types do not add up")
    years = [y for y in sorted({r["cycle"] for r in races}) if y % 2 == 0]
    by_year = {y: sum(err(r) for r in races if r["cycle"] == y) / sum(1 for r in races if r["cycle"] == y)
               for y in years}
    big = [r for r in races if abs(r["average"]) >= 5]
    close = [r for r in races if abs(r["average"]) <= 3]
    wrong = lambda rs: sum(1 for r in rs if (r["average"] > 0) != (r["actual"] > 0))  # noqa: E731
    return {"n": len(races), "last": max(r["cycle"] for r in races), "first": min(r["cycle"] for r in races), "rms": by_type, "count": count,
            "by_year": by_year, "n_by_year": {y: sum(1 for r in races if r["cycle"] == y) for y in years},
            "big_n": len(big), "big_wrong": wrong(big), "close_n": len(close), "close_wrong": wrong(close),
            "rms_all": rms(races)}


def _year_words(f: Mapping) -> str:
    out = []
    for y in YEARS_TOLD:
        e = f["by_year"][y]
        if abs(e) < 0.5:
            out.append("about equal in {}".format(y))
        else:
            out.append("{:.1f} points {} in {}".format(abs(e), "better" if e > 0 else "worse", y))
    return ", ".join(out[:-1]) + ", " + out[-1]


def article_url() -> str:
    return "{}/{}".format(posts.site(), PAGE)


def _plan() -> str:
    return "{}/blob/main/{}".format(posts.REPO, PLAN_DOC)


def _result(f: Mapping) -> str:
    return ("The typical miss was {:.1f} points for President, {:.1f} for Senate, {:.1f} for Governor, "
            "{:.1f} for House. The direction was not constant: against the polls, the Democrat did {}.\n"
            "A lead of 5 points or more was called wrong in {} of {} races ({:.0f}%); a lead of 3 points "
            "or less in {} of {} ({:.0f}%).").format(
                f["rms"]["Pres-G"], f["rms"]["Sen-G"], f["rms"]["Gov-G"], f["rms"]["House-G"],
                _year_words(f), f["big_wrong"], f["big_n"], 100 * f["big_wrong"] / f["big_n"],
                f["close_wrong"], f["close_n"], 100 * f["close_wrong"] / f["close_n"])


def telegram(f: Mapping, link: str) -> str:
    return (
        "STUDY \u00b7 How far did the final polls miss? US races, {first}-{last}\n\n"
        "Method. For {n} two-party races (President, Senate, Governor, House) with at least 3 polls, we "
        "took the polls from 14 to 44 days before the election, counted newer ones more (half-life 10 "
        "days), and compared the average margin (Democrat minus Republican) with the actual result. "
        "Data: FiveThirtyEight's open polls archive (CC BY 4.0).\n\n"
        "Result. {result}\n\n"
        "How to read it. This is the miss of an average of polls two to six weeks out, not of any one "
        "pollster, and it says nothing about how future polls will miss. Primaries, multi-candidate and "
        "non-partisan races, and races with fewer than 3 polls are left out. No candidate is named.\n\n"
        "Full analysis and data: {link}\nPlan written before any result: {plan}").format(
            first=f["first"], last=f["last"], n=_n(f["n"]), result=_result(f), link=link, plan=_plan())


def _short(f: Mapping) -> str:
    return ("STUDY \u00b7 How far did the final polls miss?\n"
            "{n} US two-party races, {first}-{last}: the poll average missed by 5 to 6 points, and the "
            "direction changed by year (Democrat vs polls: 2012 {a:+.1f}, 2016 {b:+.1f}, 2020 {c:+.1f}).\n"
            "Leads of 5+ points: {bw} of {bn} called wrong. Leads of 3 or less: {cw} of {cn}.\n"
            "Plan written first.").format(
                n=_n(f["n"]), first=f["first"], last=f["last"], a=f["by_year"][2012],
                b=f["by_year"][2016], c=f["by_year"][2020], bw=f["big_wrong"], bn=f["big_n"],
                cw=f["close_wrong"], cn=f["close_n"])


def bluesky(f: Mapping) -> str:
    text = _short(f) + "\nFull analysis"
    if len(text) > posts.BLUESKY_LIMIT:             # a fixed order of what yields first
        text = text.replace("\nPlan written first.", "")
    return text


def mastodon(f: Mapping, link: str) -> str:
    return _short(f) + "\nFull analysis: {}".format(link)


def _table(headers: list, rows: list) -> str:
    return ("| " + " | ".join(headers) + " |\n|" + "---|" * len(headers) + "\n" +
            "".join("| " + " | ".join(str(c) for c in r) + " |\n" for r in rows))


def devto(f: Mapping, link: str) -> Tuple[str, str]:
    title = "How far did the final polls miss? {} US races, {}-{}".format(_n(f["n"]), f["first"], f["last"])
    types = _table(["Race", "Races", "Typical miss (points)"],
                   [[t, f["count"][t], "{:.1f}".format(f["rms"][t])] for t in P.TYPES])
    years = _table(["Election year", "Races", "Actual minus poll average (Democrat's margin, points)"],
                   [[y, f["n_by_year"][y], "{:+.1f}".format(e)] for y, e in f["by_year"].items()])
    md = (
        "For {n} two-party races (President, Senate, Governor, House) with at least 3 polls, how far did the "
        "average of the polls two to six weeks before the election miss the result?\n\n"
        "## What we did\n\nFor each race we took the polls from 14 to 44 days before the election, counted "
        "newer ones more (half-life 10 days), and averaged the margin (Democrat minus Republican). We "
        "compared it with the actual margin. The plan was written before the first number was computed. "
        "{source}\n\n"
        "## The typical miss, by race\n\n{types}\n"
        "The typical miss is the root mean square of (actual margin minus poll average).\n\n"
        "## The direction of the miss, by year\n\nA positive number means the Democrat did better than the "
        "polls said; a negative number, worse. Only even years are shown; special elections in other years "
        "are in the totals but have too few races to show one by one.\n\n{years}\n"
        "## How a lead held up\n\n{result}\n\n"
        "## How to read it\n\nThis is the miss of an average of polls two to six weeks out, not of any one "
        "pollster, and it says nothing about how future polls will miss. Primaries, multi-candidate and "
        "non-partisan races, and races with fewer than 3 polls are left out. No candidate is named.\n\n"
        "## Check it yourself\n\n- The article, with every number: {link}\n- Plan written before any result: "
        "{plan}\n- Code: {repo}\n").format(
            n=_n(f["n"]), source=SOURCE, types=types, years=years, result=_result(f), link=link,
            plan=_plan(), repo=posts.REPO)
    return title, md


def texts(rows: list) -> Mapping:
    f = facts(rows)
    link = article_url()
    return {"bluesky": bluesky(f), "mastodon": mastodon(f, link), "telegram": telegram(f, link),
            "devto": devto(f, link), "facts": f}


BLUESKY_LINKS = (("Full analysis", article_url()),)


def chart_path(base: Path = None) -> Path:
    return (base or charts.CHARTS) / ID / "chart.png"


def draw(rows: list, target: Path) -> Path:
    f = facts(rows)
    plt = charts._plt()
    fig = charts._frame(
        plt, "How far did the final polls miss?",
        "{} US two-party races, {}-{}. Actual margin minus poll average, Democrat's margin, in points.".format(
            _n(f["n"]), f["first"], f["last"]),
        "Polls 14 to 44 days out, newer ones counted more. Above zero: the Democrat did better than the polls said.",
        "Data: FiveThirtyEight (CC BY 4.0). Plan written before the numbers. No candidate is named.")
    ax = fig.add_axes([0.07, 0.2, 0.89, 0.55], facecolor=charts.SURFACE)
    ys = list(f["by_year"].items())
    ax.bar(range(len(ys)), [e for _, e in ys], 0.62, color=["#B08D3C" if e >= 0 else "#0B2545" for _, e in ys])
    for i, (_, e) in enumerate(ys):
        ax.text(i, e + (0.25 if e >= 0 else -0.25), "{:+.1f}".format(e), ha="center",
                va="bottom" if e >= 0 else "top", size=12.5, color=charts.INK)
    ax.axhline(0, color=charts.SOFT, lw=1)
    ax.set_xticks(range(len(ys)))
    ax.set_xticklabels([str(y) for y, _ in ys], size=12.5)
    ax.set_ylim(min(-2, min(e for _, e in ys) - 1.2), max(2, max(e for _, e in ys) + 1.2))
    ax.set_yticks([])
    for s in ("top", "right", "left", "bottom"):
        ax.spines[s].set_visible(False)
    charts._save(fig, target)
    charts.check_image(target)
    return target


def images(rows: list, base: Path = None):
    path = chart_path(base)
    if not path.exists():
        draw(rows, path)
    f = facts(rows)
    alt = ("Miss of the final poll average by election year, {}-{}: {}.".format(
        f["first"], f["last"], ", ".join("{} {:+.1f}".format(y, e) for y, e in f["by_year"].items())))
    return [(ID, path.read_bytes(), alt)]


def cover_url() -> str:
    return "{}data/directory/charts/{}/chart.png".format(posts.RAW, ID)


def page(rows: list, held: Mapping = None) -> str:
    esc = html.escape
    f = facts(rows)
    said = ""
    if held:
        urls = links.urls(held, ID)
        if urls:
            said = "<h2>Where it was said</h2><ul>{}</ul>".format("".join(
                '<li><a href="{}">{}</a></li>'.format(esc(u), esc(n.title())) for n, u in urls.items()))
    types = "".join("<tr><td>{}</td><td class=\"n\">{}</td><td class=\"n\">{:.1f}</td></tr>".format(
        t, f["count"][t], f["rms"][t]) for t in P.TYPES)
    years = "".join("<tr><td>{}</td><td class=\"n\">{}</td><td class=\"n\">{:+.1f}</td></tr>".format(
        y, f["n_by_year"][y], e) for y, e in f["by_year"].items())
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<style>{style}</style></head><body>
<p class="note"><a href="../forecasts.html">All forecasts</a></p>
<h1>{title}</h1>
<p>{source} A one-off check, plan written before the numbers.</p>
<img src="../charts/{id}/chart.png" alt="The miss of the final poll average, by election year" style="max-width:100%">
<h2>What we did</h2>
<p>For each of {n} two-party races (President, Senate, Governor, House) with at least 3 polls, we took the polls from 14 to 44 days before the election, counted newer ones more (half-life 10 days), and averaged the margin (Democrat minus Republican). We compared it with the actual margin.</p>
<h2>The typical miss, by race</h2>
<table><thead><tr><th>Race</th><th class="n">Races</th><th class="n">Typical miss (points)</th></tr></thead><tbody>{types}</tbody></table>
<p>The typical miss is the root mean square of (actual margin minus poll average).</p>
<h2>The direction of the miss, by year</h2>
<p>Positive: the Democrat did better than the polls said. Negative: worse. Only even years are shown; special elections in other years are in the totals but have too few races to show one by one.</p>
<table><thead><tr><th>Election year</th><th class="n">Races</th><th class="n">Actual minus poll average</th></tr></thead><tbody>{years}</tbody></table>
<h2>How a lead held up</h2>
<p>{result}</p>
<h2>How to read it</h2>
<p>This is the miss of an average of polls two to six weeks out, not of any one pollster, and it says nothing about how future polls will miss. Primaries, multi-candidate and non-partisan races, and races with fewer than 3 polls are left out. No candidate is named.</p>
<h2>Check it yourself</h2>
<p>The plan: <a href="{repo}/blob/main/{plan}">the pre-registration</a>. The data: <a href="{src}">FiveThirtyEight</a> (CC BY 4.0).</p>
{said}
<p class="note">{credit}</p>
</body></html>
""".format(id=ID, title=esc(TITLE), style=render.STYLE, source=esc(SOURCE), n=_n(f["n"]), types=types,
           years=years, result=esc(_result(f)).replace("\n", "<br>"), repo=posts.REPO, plan=PLAN_DOC,
           src=P.SOURCE_PAGE, said=said, credit=P.CREDIT)


def write(into: Path, held: Mapping = None) -> List[Path]:
    rows = load()
    if rows is None:
        return []
    held = links.load() if held is None else held
    target = Path(into) / PAGE
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(page(rows, held), encoding="utf-8")
    if chart_path().exists():                        # the picture the posts carry, put beside the page
        folder = Path(into) / "charts" / ID          # (the site build has no chart library: it only copies)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "chart.png").write_bytes(chart_path().read_bytes())
    return [target]
