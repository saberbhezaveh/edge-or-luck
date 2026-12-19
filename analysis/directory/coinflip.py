"""The coin-flip study: simulated traders put through the directory's inspection.

The words are a fixed template filled with the numbers the benchmark kept
(`data/directory/null-benchmark.json`, planned in
`docs/preregistration-null-benchmark.md`). Nothing writes text at run time,
and a number that does not add up stops the page and the posts. No real person
or wallet is involved anywhere: every trader here is made from a random number
generator.

It has the same shape as `studies.py` (the Form 4 study), so `publish_study`
can say either one.
"""
import html
import json
from pathlib import Path
from typing import List, Mapping, Optional, Tuple

from analysis.directory import links, null_plan, posts, render

ROOT = Path(__file__).resolve().parents[2]
ID = "study-coin-flip"
PAGE = "studies/coin-flip.html"
PLAN_DOC = "docs/preregistration-null-benchmark.md"
DATA_FILE = "data/directory/null-benchmark.json"
TITLE = "Can the inspection tell a coin-flipper from a skilled trader?"

#: What the posts must say about where the data comes from; `publish_study`
#: refuses a text without it.
MARKER = "simulated"
SOURCE = "Data: simulated traders made from a random number generator."

#: The four kinds with no skill in them, and the rule written before the run.
LUCK_ONLY = ("fair", "favourites", "both_sides", "disposition")
CEILING = 0.10


class Inconsistent(ValueError):
    """The result does not add up; nothing is written or said."""


def load(path: Path = None) -> Optional[Mapping]:
    path = Path(path) if path else ROOT / DATA_FILE
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _pct(share: float) -> str:
    return "{:.1f}%".format(100 * share)


def facts(result: Mapping) -> Mapping:
    """The numbers a text is built from, after checking they add up and that
    the rule written in advance says what the result says it does."""
    kinds = result["kinds"]
    if tuple(sorted(kinds)) != tuple(sorted(null_plan.KINDS)):
        raise Inconsistent("the kinds are not the planned ones")
    each = int(result["per_kind"])
    out = {}
    for name, one in kinds.items():
        if int(one["traders"]) != each:
            raise Inconsistent("{} has {} traders, not {}".format(
                name, one["traders"], each))
        if abs(one["passed"] / each - one["share"]) > 0.0006:
            raise Inconsistent("{}: {} of {} is not {}".format(
                name, one["passed"], each, one["share"]))
        out[name] = {"passed": int(one["passed"]), "share": _pct(one["share"]),
                     "low": _pct(one["low"]), "high": _pct(one["high"]),
                     "ungraded": int(one["not_graded_for_open_volume"]),
                     "raw_high": one["high"]}
    rule_says = all(out[k]["raw_high"] <= CEILING for k in LUCK_ONLY)
    if rule_says != bool(result["may_publish"]):
        raise Inconsistent("the rule and the recorded answer disagree")
    if not rule_says:
        raise Inconsistent("the rule written in advance is not met; this "
                           "is not a result to say")
    worst = max(LUCK_ONLY, key=lambda k: out[k]["raw_high"])
    return {"each": each, "total": each * len(kinds), "kinds": out,
            "worst": worst, "edge": int(round(null_plan.SKILL_EDGE * 100)),
            "may_publish": rule_says}


def _n(number: int) -> str:
    return "{:,}".format(number)


def article_url() -> str:
    return "{}/{}".format(posts.site(), PAGE)


_NAMES = {
    "fair": "buys at fair odds and holds to the end (pure luck)",
    "favourites": "only backs the favourites",
    "both_sides": "bets on both sides of every market",
    "disposition": "sells winners early and sits on losers",
    "skilled": "has a real small edge (wins {edge} points more often than "
               "the price says)",
}


def _line(f: Mapping, name: str) -> str:
    one = f["kinds"][name]
    what = _NAMES[name].format(edge=f["edge"])
    what = what[0].upper() + what[1:]
    if one["ungraded"] == f["each"]:
        return ("{}: none were graded. All {} left too much open to be "
                "judged.").format(what, _n(f["each"]))
    return "{}: {} passed (range {} to {}).".format(
        what, one["share"], one["low"], one["high"])


def bluesky(f: Mapping) -> str:
    k = f["kinds"]
    return ("We tested the test. {total} pretend traders went through the "
            "same inspection as real ones. Pure luck passed {fair} of the "
            "time; a real {edge}-point edge passed {skilled}.\n\n"
            "{source}\n\nFull article · Code").format(
                total=_n(f["total"]), fair=k["fair"]["share"], edge=f["edge"],
                skilled=k["skilled"]["share"], source="Data: simulated.")


def mastodon(f: Mapping, link: str) -> str:
    k = f["kinds"]
    return ("We tested the test before using it on real traders. "
            "{total} pretend traders, five kinds, through the same "
            "inspection. Pure luck passed {fair} of the time. A real "
            "{edge}-point edge passed {skilled}.\n\n"
            "Data: simulated. No real person is involved.\n\n"
            "Full article: {link}\nCode: {repo}\n\n"
            "#Statistics #OpenData").format(
                total=_n(f["total"]), fair=k["fair"]["share"], edge=f["edge"],
                skilled=k["skilled"]["share"], link=link, repo=posts.REPO)


def telegram(f: Mapping, link: str) -> str:
    k = f["kinds"]
    worst = f["worst"]
    return (
        "Can the inspection tell a coin-flipper from a skilled trader?\n\n"
        "Before saying anything about real traders, we tested the test. We "
        "built five kinds of pretend traders from a random number generator "
        "and put them through the same inspection real records go through. "
        "{each} of each kind, {total} in all.\n\n"
        "What came out, the share that passed:\n"
        "- {fair}\n- {favourites}\n- {both_sides}\n- {disposition}\n"
        "- {skilled}\n\n"
        "How to read it. Pure luck almost never passes, and a small real edge "
        "usually does. But the test is not perfect: the luck-only kind that "
        "passes most often is \"{worst}\", at {worst_share}. A smaller edge "
        "than {edge} points would be missed more often. Pretend traders are "
        "only some of the ways to mislead a test, so a real record can still "
        "surprise it. The rule we wrote down before running this: nothing is "
        "said about a venue unless every luck-only kind stays under 10% "
        "even at the top of its range. All four did.\n\n"
        "{source}\n"
        "Full Article (Method and data): {link}\n\n"
        "Code, and the plan written before it: {repo}").format(
            each=_n(f["each"]), total=_n(f["total"]),
            fair=_line(f, "fair"), favourites=_line(f, "favourites"),
            both_sides=_line(f, "both_sides"),
            disposition=_line(f, "disposition"), skilled=_line(f, "skilled"),
            worst=_NAMES[worst].split(" (")[0], worst_share=k[worst]["share"],
            edge=f["edge"], source=SOURCE, link=link, repo=posts.REPO)


def devto(f: Mapping, link: str) -> Tuple[str, str]:
    k = f["kinds"]
    title = ("We tested the test: pure luck passed {} of the time, a real "
             "small edge {}").format(k["fair"]["share"], k["skilled"]["share"])
    rows = "".join("| {} | {} | {} to {} |\n".format(
        _NAMES[name].format(edge=f["edge"]),
        "not graded" if k[name]["ungraded"] == f["each"] else k[name]["share"],
        k[name]["low"], k[name]["high"]) for name in null_plan.KINDS)
    body = (
        "Before the directory says anything about real traders, we asked "
        "whether its inspection can tell luck from skill at all. We built "
        "five kinds of pretend traders and put {each} of each through it.\n\n"
        "## What we did\n\n"
        "Every pretend trader is made from prices and a random number "
        "generator, then judged by the same code a real wallet goes through. "
        "No real data and no real person is involved. The plan, with the "
        "kinds and the rule, was written before any of them was inspected.\n\n"
        "## What came out\n\n"
        "| Kind | Passed | 95% range |\n|---|---|---|\n{rows}\n"
        "## How to read it\n\n"
        "The inspection passes pure luck rarely and a real {edge}-point edge "
        "most of the time. It is not perfect: the luck-only kind that passes "
        "most often is \"{worst}\", at {worst_share}. The edge was our "
        "choice, and a smaller one would be missed more often. These five are "
        "only some of the ways to mislead a test, and real records can find "
        "others.\n\n"
        "The rule, written in advance: no result about a venue is published "
        "unless each luck-only kind stays under {ceiling}% at the top of its "
        "range. All four did.\n\n"
        "## Check it yourself\n\n"
        "- The article, with the method and the numbers: {link}\n"
        "- The plan, written before the code: {repo}/blob/main/{plan}\n"
        "- The code and the data: {repo}\n\n"
        "{source}\n").format(
            each=_n(f["each"]), rows=rows, edge=f["edge"],
            worst=_NAMES[f["worst"]].split(" (")[0],
            worst_share=k[f["worst"]]["share"], ceiling=int(CEILING * 100),
            link=link, repo=posts.REPO, plan=PLAN_DOC, source=SOURCE)
    return title, body


def texts(result: Mapping) -> Mapping:
    f = facts(result)
    link = article_url()
    return {"bluesky": bluesky(f), "mastodon": mastodon(f, link),
            "telegram": telegram(f, link), "devto": devto(f, link),
            "facts": f}


def page(result: Mapping, held: Mapping = None) -> str:
    f = facts(result)
    k = f["kinds"]
    esc = html.escape
    said = ""
    if held:
        urls = links.urls(held, ID)
        if urls:
            said = ("<h2>Where it was said</h2><ul>{}</ul>".format("".join(
                '<li><a href="{}">{}</a></li>'.format(esc(u), esc(n.title()))
                for n, u in urls.items())))
    rows = "".join(
        "<tr><td>{}</td><td>{}</td><td>{} to {}</td></tr>".format(
            esc(_NAMES[name].format(edge=f["edge"])),
            "not graded" if k[name]["ungraded"] == f["each"]
            else esc(k[name]["share"]), k[name]["low"], k[name]["high"])
        for name in null_plan.KINDS)
    record = esc(json.dumps(result, indent=1, sort_keys=True))
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<style>{style}</style></head><body>
<p class="note"><a href="../directory.html">The directory</a></p>
<h1>{title}</h1>
<p>{source} A one-off check, written down before it was run.</p>

<h2>The answer</h2>
<p>We built {total} pretend traders, {each} of each of five kinds, and put them
through the same inspection the directory gives real records. Pure luck passed
<b>{fair}</b> of the time. A real small edge ({edge} points more wins than the
price says) passed <b>{skilled}</b>.</p>

<table>
<tr><th>Kind of pretend trader</th><th>Passed</th><th>95% range</th></tr>
{rows}
</table>

<h2>How to read it</h2>
<p>The inspection rarely passes luck and usually passes a real edge of this
size. It is not perfect. Of the four kinds with no skill in them, the one that
passes most is &ldquo;{worst}&rdquo;, at {worst_share}. A smaller edge than
{edge} points would be missed more often, and the size of the edge was our
choice. A trader who sells winners early and sits on losers is never graded at
all, because the inspection refuses a record that left too much open.</p>
<p>The rule written before the run: no result about a venue is published
unless each of the four no-skill kinds stays under {ceiling}% at the top of its
95% range. All four did.</p>

<h2>What this does not say</h2>
<ul>
<li>That these are all the ways a test can be fooled. A real record can find
others.</li>
<li>That a real trader who passes has skill. The inspection gives every record
the kindest case, so a pass is an upper bound.</li>
<li>Anything about any real person. None is in this.</li>
</ul>

<h2>Check it yourself</h2>
<p>The plan: <a href="{repo}/blob/main/{plan}">the pre-registration</a>. The
result exactly as kept in <a href="{repo}/blob/main/{data}">null-benchmark.json</a>,
which holds counts and nothing finer:</p>
<pre>{record}</pre>
{said}
</body></html>
""".format(title=esc(TITLE), style=render.STYLE, source=esc(SOURCE),
           total=_n(f["total"]), each=_n(f["each"]), fair=k["fair"]["share"],
           skilled=k["skilled"]["share"], edge=f["edge"], rows=rows,
           worst=esc(_NAMES[f["worst"]].split(" (")[0]),
           worst_share=k[f["worst"]]["share"], ceiling=int(CEILING * 100),
           repo=posts.REPO, plan=PLAN_DOC, data=DATA_FILE, record=record,
           said=said)


def write(into: Path, held: Mapping = None) -> List[Path]:
    result = load()
    if result is None:
        return []
    held = links.load() if held is None else held
    target = Path(into) / PAGE
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(page(result, held), encoding="utf-8")
    return [target]
