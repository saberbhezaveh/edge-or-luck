"""One-off studies: their words, their page, and nothing that is not a count.

The first is the Form 4 study (`docs/preregistration-form4-study.md`). The
words are a fixed template filled with the numbers the study kept; nothing
writes text at run time, and a number that does not add up stops the page and
the posts.
"""
import html
import json
from pathlib import Path
from typing import List, Mapping, Optional, Tuple

from analysis.directory import entries, form4_plan, links, posts, render

ROOT = Path(__file__).resolve().parents[2]
FORM4_ID = "study-form4"
ID = FORM4_ID
MARKER = "SEC Form 4"
FORM4_PAGE = "studies/form4.html"
PLAN_DOC = "docs/preregistration-form4-study.md"
DATA_FILE = "data/directory/form4-study.json"
TITLE = "Company insiders' stock trades: could they be told apart from luck?"

#: What every text of this study says about where the data comes from.
SOURCE = "Data: SEC Form 4 filings (Insider Transactions Data Sets, sec.gov)."


class Inconsistent(ValueError):
    """The result does not add up; nothing is written or said."""


def load(path: Path = None) -> Optional[Mapping]:
    path = Path(path) if path else ROOT / DATA_FILE
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def facts(result: Mapping) -> Mapping:
    """The numbers a text is built from, after checking they add up."""
    population = int(result["population"])
    ungraded = int(result["not_graded_for_open_volume"])
    graded = population - ungraded
    verdicts = result.get("verdicts") or {}
    stages = result.get("stages") or {}
    passed = int(verdicts.get("proven", 0))
    if graded < 0 or sum(verdicts.values()) != graded \
            or sum(stages.values()) != graded:
        raise Inconsistent("{} graded, but {} verdicts and {} stages".format(
            graded, sum(verdicts.values()), sum(stages.values())))
    return {
        "people": int(result["persons_with_open_market_fills"]),
        "population": population, "ungraded": ungraded, "graded": graded,
        "passed": passed, "failed": graded - passed,
        "below_bar": int(stages.get("cleared_luck_below_bar", 0)),
        "unreadable": int(stages.get("a line could not be read", 0)),
        "too_little": int(stages.get("too_little_data", 0)),
        "sold_more": int(
            result["people_who_sold_more_than_they_bought_on_the_market"]),
        "quarters": len(result["quarters"]),
        "trips_median": int(result["trips_median"]),
        "floor": form4_plan.FEWEST_TRIPS,
    }


def _n(number: int) -> str:
    return "{:,}".format(number)


def article_url() -> str:
    return "{}/{}".format(posts.site(), FORM4_PAGE)


def _stages_line(f: Mapping) -> str:
    parts = []
    if f["below_bar"]:
        parts.append("{} did better than luck but fell short of the bar".format(
            f["below_bar"]))
    if f["unreadable"]:
        parts.append("for {} a line of the inspection could not be read".format(
            f["unreadable"]))
    if f["too_little"]:
        parts.append("{} had too little data".format(f["too_little"]))
    return "; ".join(parts) if parts else "none were left to describe"


def bluesky(f: Mapping) -> str:
    return ("We tested company insiders' open-market stock trades against "
            "luck. {pop} people had {floor}+ completed round trips in {years} "
            "years; {ungraded} still held over a tenth of what they bought, "
            "so could not be graded. {passed} of the other {graded} passed."
            "\n\n{source}\nNobody is named.\n\nFull article · Code").format(
                pop=_n(f["population"]), floor=f["floor"],
                years=f["quarters"] // 4, ungraded=_n(f["ungraded"]),
                passed=f["passed"] if f["passed"] else "None",
                graded=f["graded"], source="Data: SEC Form 4 filings.")


def mastodon(f: Mapping, link: str) -> str:
    return ("We tested company insiders' open-market stock trades against "
            "luck, once. {pop} people had {floor}+ completed round trips; "
            "{ungraded} still held over a tenth of what they bought and were "
            "not graded. {passed} of the other {graded} passed.\n\n"
            "Data: SEC Form 4 filings. Nobody is named.\n\n"
            "Full article: {link}\nCode: {repo}\n\n"
            "#Statistics #Stocks #OpenData").format(
                pop=_n(f["population"]), floor=f["floor"],
                ungraded=_n(f["ungraded"]),
                passed=f["passed"] if f["passed"] else "None",
                graded=f["graded"], link=link, repo=posts.REPO)


def telegram(f: Mapping, link: str) -> str:
    return (
        "Do company insiders' open-market stock trades show skill, or just "
        "luck?\n\n"
        "We tested it once, on public SEC Form 4 filings from the last "
        "{years} years ({quarters} quarters).\n\n"
        "{people} people reported an open-market purchase or sale. Only {pop} "
        "of them completed at least {floor} buy-then-sell round trips, so "
        "those are the ones the inspection can look at.\n\n"
        "What came out:\n"
        "- {ungraded} of the {pop} still held more than a tenth of what they "
        "had bought, so they were not graded. Their closed trades alone "
        "would flatter them.\n"
        "- {graded} were graded: {stages}.\n"
        "- {passed} passed.\n\n"
        "How to read it. This does not say insiders' trades are uninformed. "
        "It says very few insiders make enough completed trades for this "
        "method to judge them: most buy and hold, and much of what they sell "
        "came as pay, not as a purchase ({sold} people sold more shares than "
        "they bought on the market). We gave every record the kindest cost "
        "the model allows, one cent a share, so a pass would be an upper "
        "bound. Nobody is named, and no name, company or ticker was kept.\n\n"
        "{source}\n"
        "Full Article (Method and data): {link}\n\n"
        "Code, and the plan written before it: {repo}").format(
            years=f["quarters"] // 4, quarters=f["quarters"],
            people=_n(f["people"]), pop=_n(f["population"]), floor=f["floor"],
            ungraded=_n(f["ungraded"]), graded=f["graded"],
            stages=_stages_line(f), passed=f["passed"], sold=_n(f["sold_more"]),
            source=SOURCE, link=link, repo=posts.REPO)


def devto(f: Mapping, link: str) -> Tuple[str, str]:
    title = ("Company insiders' stock trades: {} of {} could not even be "
             "graded").format(_n(f["ungraded"]), _n(f["population"]))
    body = (
        "We asked once whether company insiders' open-market stock trades can "
        "be told apart from luck, using the same inspection the directory "
        "gives every public record. {passed} of the {graded} that could be "
        "graded passed.\n\n"
        "## Where the data comes from\n\n"
        "The SEC's Insider Transactions Data Sets: the structured form of "
        "every Form 4 filing, posted quarterly on sec.gov. We read the "
        "{quarters} newest quarters, {years} years. No account or key is "
        "involved, and no name, address, company or ticker is kept.\n\n"
        "## What we did\n\n"
        "{people} people reported an open-market purchase or sale (codes P "
        "and S; grants, exercises and gifts are not trades). We matched each "
        "person's sales to their purchases, first in first out, and kept "
        "everyone with at least {floor} completed round trips: {pop} people, "
        "with a median of {median} round trips. The spread was taken as one "
        "cent a share, the lowest the cost model allows.\n\n"
        "## What came out\n\n"
        "| | People |\n|---|---|\n"
        "| Completed {floor}+ round trips | {pop} |\n"
        "| Still held over a tenth of what they bought (not graded) | {ungraded} |\n"
        "| Graded | {graded} |\n"
        "| Passed | {passed} |\n\n"
        "Of the {graded} graded, {stages}.\n\n"
        "## How to read it\n\n"
        "This does not say insiders' trades are uninformed. It says very few "
        "insiders make enough completed trades for this method to judge "
        "them: most buy and hold, and much of what they sell came as pay "
        "(grants, exercised options), not as a purchase on the market. "
        "{sold} people sold more shares than they bought there. A pass would "
        "be an upper bound, since the cost was the kindest allowed.\n\n"
        "## Check it yourself\n\n"
        "- The article, with the method and the numbers: {link}\n"
        "- The plan, written before the code: {repo}/blob/main/{plan}\n"
        "- The code and the data: {repo}\n\n"
        "{source}\n").format(
            passed=f["passed"], graded=f["graded"], quarters=f["quarters"],
            years=f["quarters"] // 4, people=_n(f["people"]),
            pop=_n(f["population"]), floor=f["floor"],
            median=f["trips_median"], ungraded=_n(f["ungraded"]),
            stages=_stages_line(f), sold=_n(f["sold_more"]), link=link,
            repo=posts.REPO, plan=PLAN_DOC, source=SOURCE)
    return title, body


def texts(result: Mapping) -> Mapping:
    f = facts(result)
    link = article_url()
    return {"bluesky": bluesky(f), "mastodon": mastodon(f, link),
            "telegram": telegram(f, link), "devto": devto(f, link),
            "facts": f}


def page(result: Mapping, held: Mapping = None) -> str:
    f = facts(result)
    esc = html.escape
    said = ""
    if held:
        urls = links.urls(held, FORM4_ID)
        if urls:
            said = ("<h2>Where it was said</h2><ul>{}</ul>".format("".join(
                '<li><a href="{}">{}</a></li>'.format(esc(u), esc(n.title()))
                for n, u in urls.items())))
    record = esc(json.dumps(result, indent=1, sort_keys=True))
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<style>{style}</style></head><body>
<p class="note"><a href="../directory.html">The directory</a></p>
<h1>{title}</h1>
<p>{source} A one-off study, written down before it was run.</p>

<h2>The answer</h2>
<p>{people} people reported an open-market purchase or sale in the last
{years} years. Only <b>{pop}</b> of them completed at least {floor} buy-then-sell
round trips. <b>{ungraded}</b> of those still held more than a tenth of what
they had bought, so they could not be graded. Of the other <b>{graded}</b>,
<b>{passed}</b> passed: {stages}.</p>
<p>That is not a finding about insiders' skill. It is a finding about how
little of it the method can see: most insiders buy and hold, and much of what
they sell came as pay, not as a purchase. {sold} people sold more shares than
they bought on the market.</p>

<h2>How it was made</h2>
<ol>
<li><b>Read.</b> The {quarters} newest quarterly files of the SEC's Insider
Transactions Data Sets. Only Form 4, only purchases (code P) and sales (code
S) with a price.</li>
<li><b>Match.</b> Each person's sales against their earlier purchases, first in
first out, per company and security. A sale with no purchase to close (shares
that came as a grant) opens nothing and is never taken as a short.</li>
<li><b>Take.</b> Everyone with at least {floor} completed round trips. Nobody is
chosen among them. The median is {median} round trips.</li>
<li><b>Inspect.</b> The directory's own inspection, US equities, both legs
crossing the spread, one version tried, a spread of one cent a share, the
lowest the cost model allows. A thinly traded stock costs more, so this is the
kindest case.</li>
<li><b>Count.</b> A person who left more than a tenth of what they bought still
open is not graded. Only counts are kept: names, addresses, titles, tickers and
company names are dropped as they are read.</li>
</ol>
<p>The plan was written before the code and before any insider was inspected:
<a href="{repo}/blob/main/{plan}">the pre-registration</a>.</p>

<h2>What this does not say</h2>
<ul>
<li>That insiders' trades are uninformed. For most of them there is too little
to tell.</li>
<li>That open-market trades are everything an insider did with the stock. Grants,
options and pre-arranged sales are not here, and a position hedged elsewhere
looks like what it is not.</li>
<li>That a joint filing is split among its owners: it is counted for the first
one listed.</li>
</ul>

<h2>Check it yourself</h2>
<p>This is the result exactly as kept in
<a href="{repo}/blob/main/{data}">form4-study.json</a>. It holds counts and
nothing finer.</p>
<pre>{record}</pre>
{said}
</body></html>
""".format(title=esc(TITLE), style=render.STYLE, source=esc(SOURCE),
           people=_n(f["people"]), years=f["quarters"] // 4,
           pop=_n(f["population"]), floor=f["floor"],
           ungraded=_n(f["ungraded"]), graded=f["graded"], passed=f["passed"],
           stages=esc(_stages_line(f)), sold=_n(f["sold_more"]),
           quarters=f["quarters"], median=f["trips_median"], repo=posts.REPO,
           plan=PLAN_DOC, data=DATA_FILE, record=record, said=said)


def write(into: Path, held: Mapping = None) -> List[Path]:
    """`studies/form4.html`, if the study has been run."""
    from analysis.directory import coinflip, econstudy, gasstudy, pollstudy
    held = links.load() if held is None else held
    done = coinflip.write(into, held) + pollstudy.write(into, held) + econstudy.write(into, held) + gasstudy.write(into, held)
    result = load()
    if result is None:
        return done
    target = Path(into) / FORM4_PAGE
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(page(result, held), encoding="utf-8")
    return [target] + done
