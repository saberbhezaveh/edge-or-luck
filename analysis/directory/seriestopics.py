"""The second mini-series: how much did Polymarket's prices know, by topic?

    docs/preregistration-series.md   (Series 2) is the plan.

Two questions and two answers, like the first series, from the same counts by
topic and no other number. "How much the prices knew" is 1 minus the Brier
score over 0.25: 0% is a price that always said 50%, 100% a perfect one. It is a
description with its n, never a ranking and never a verdict on a topic.
"""
import html
from pathlib import Path
from typing import List, Mapping, Optional

from analysis.directory import (calibtopics as T, calibtopics_plan as TP,
                                charts, links, posts, render, series as base,
                                studycharts)

SLUG = "knew"
PAGE = "series/how-much-the-prices-knew.html"
DOC = base.P.DOC
DAYS = (0, 3, 7, 10)
KINDS = ("question-day", "answer-day", "question-week", "answer-week")
LATE_DAYS = 3
FEWEST_IN_GROUP = 100
MARKER = base.MARKER
TITLE = "How much did Polymarket's prices know, a day and a week before?"

#: Fixed now: the guesses for each question, and the words for the change from
#: a week before to a day before (in points of "knew", pooled).
POLL_DAY = ("Under 25%", "25% to 50%", "50% to 75%", "Over 75%")
POLL_WEEK = ("A lot more", "A little more", "About the same", "Less")
A_LOT, ABOUT = 10.0, 2.0

POOLED = "All topics"


def knew(brier_sum: float, n: int) -> Optional[float]:
    return None if not n else 1.0 - (brier_sum / n) / 0.25


def facts(entry: Mapping) -> Mapping:
    """The pooled value and each topic's, at one day and at seven days."""
    rep = T.report(entry)
    if rep["counted_at_one_day_by_groups"] != rep["counted_at_one_day_total"]:
        raise base.Held("the groups do not add up to the total")
    rows = [{"group": POOLED,
             "n": entry["total"]["1"]["counted"],
             "day": knew(entry["total"]["1"]["brier_sum"],
                         entry["total"]["1"]["counted"]),
             "n7": entry["total"]["7"]["counted"],
             "week": knew(entry["total"]["7"]["brier_sum"],
                          entry["total"]["7"]["counted"])}]
    for g in rep["groups"]:
        one, seven = g["tables"]["1"], g["tables"]["7"]
        rows.append({"group": g["group"], "n": one["markets"],
                     "day": knew(one["brier"] * one["markets"], one["markets"])
                     if one["brier"] is not None else None,
                     "n7": seven["markets"],
                     "week": (knew(seven["brier"] * seven["markets"],
                                   seven["markets"])
                              if seven["brier"] is not None else None)})
    rows = [r for r in rows if r["day"] is not None and r["n"] >= FEWEST_IN_GROUP]
    for r in rows:
        if r["week"] is None or r["n7"] < FEWEST_IN_GROUP:
            r["week"] = None
    change = None
    if rows[0]["week"] is not None:
        change = 100 * (rows[0]["day"] - rows[0]["week"])
    return {"from": entry["window_from"][:10], "to": entry["window_to"][:10],
            "markets": entry["total"]["1"]["counted"], "rows": rows,
            "change": change,
            "ready": bool(rows) and rows[0]["group"] == POOLED
            and len(rows) >= 1}


def change_word(points: float) -> str:
    if points >= A_LOT:
        return "A lot more"
    if points >= ABOUT:
        return "A little more"
    if points > -ABOUT:
        return "About the same"
    return "Less"


def pct(x: float) -> str:
    return "{:.0f}%".format(100 * x)


def _scope(f: Mapping) -> str:
    return "{} to {}".format(f["from"], f["to"])


def post_id(number: int, kind: str) -> str:
    return "series-{}{}-{}-{}".format(SLUG, base.R.tag(), number + 1, kind)


def rounds(state: Mapping = None) -> int:
    return base.rounds(state)


def article_url() -> str:
    return "{}/{}".format(posts.site(), base.R.page_name(PAGE))


EXPLAIN = ("A price that always said 50% knew nothing: 0%. A perfect price "
           "knew everything: 100%.")


def _question(kind: str) -> str:
    return ("If a market always said 50%, its price would know nothing (0%). A "
            "perfect price would know everything (100%). How much did "
            "Polymarket's prices know a day before markets closed, over all "
            "topics?" if kind.endswith("day") else
            "Did Polymarket's prices know more a day before markets closed than "
            "a week before?")


def _by_topic(f: Mapping, week: bool) -> str:
    return "; ".join(
        "{}: {}".format(r["group"], pct(r["day"]) if not week else
                        "{} (a week before: {})".format(
                            pct(r["day"]), pct(r["week"]) if r["week"]
                            is not None else "n/a"))
        for r in f["rows"][1:])


def bluesky(kind: str, f: Mapping) -> str:
    if kind.startswith("question"):
        choices = POLL_DAY if kind.endswith("day") else POLL_WEEK
        return ("{} Guess first: {}. Answer Thursday.".format(
            "How much did Polymarket's prices know a day before markets "
            "closed? (0% = always saying 50%, 100% = perfect)" if
            kind.endswith("day") else
            "Did Polymarket's prices know more a day before markets closed "
            "than a week before?", ", ".join(c.lower() for c in choices)))
    p = f["rows"][0]
    if kind == "answer-day":
        return ("Answer: over {:,} Polymarket markets, prices a day before "
                "closing knew {} of the way from a coin flip to perfect. By "
                "topic in the chart; topics differ in difficulty, so this is "
                "not a ranking.").format(p["n"], pct(p["day"]))
    return ("Answer: a week before closing, Polymarket's prices knew {}; a "
            "day before, {}: {}. By topic in the chart. Not a ranking.").format(
                pct(p["week"]), pct(p["day"]),
                change_word(f["change"]).lower())


def mastodon(kind: str, f: Mapping, link: str) -> str:
    if kind.startswith("question"):
        return ("{}\n\nGuess first with the poll. Answer on Thursday. Data: "
                "Polymarket's public markets, {}, {:,} markets.\n\n#OpenData "
                "#Statistics").format(_question(kind), _scope(f), f["markets"])
    p = f["rows"][0]
    if kind == "answer-day":
        return ("Answer: over {:,} Polymarket markets, prices a day before "
                "closing knew {} of the way from a coin flip (0%) to perfect "
                "(100%).\n\nBy topic in the chart. Topics differ in difficulty "
                "and in the mix of markets, so this is not a ranking. Counts "
                "of markets, nothing about any person.\n\n{}\n\n#OpenData "
                "#Statistics").format(p["n"], pct(p["day"]), link)
    return ("Answer: a week before closing, Polymarket's prices knew {}; a day "
            "before, {}. That is {}.\n\nBy topic in the chart. Not a ranking, not "
            "advice.\n\n{}\n\n#OpenData #Statistics").format(
                pct(p["week"]), pct(p["day"]),
                change_word(f["change"]).lower(), link)


def telegram(kind: str, f: Mapping, link: str) -> str:
    if kind.startswith("question"):
        return ("{}\n\nGuess first in the poll below. The answer comes on "
                "Thursday.\n\nData: Polymarket's public markets, {}, {:,} "
                "markets.\nHow it is counted, written before the data: {}"
                ).format(_question(kind), _scope(f), f["markets"], link)
    p = f["rows"][0]
    if kind == "answer-day":
        return ("Answer: over {:,} Polymarket markets, the prices a day before "
                "closing knew {} of the way from a coin flip (0%) to perfect "
                "(100%).\n\nBy topic (the venue's own labels, same markets): "
                "{}.\n\nTopics differ in difficulty and in the mix of "
                "markets, so these numbers are not a ranking and say nothing "
                "about who is better at anything. Counts of markets, nothing "
                "about any person. Not advice.\nAll numbers and the method: {}"
                ).format(p["n"], pct(p["day"]), _by_topic(f, False), link)
    return ("Answer: a week before closing, Polymarket's prices knew {}; a day "
            "before, {}. That is {}.\n\nBy topic (a day before; a week before in "
            "brackets): {}.\n\nTopics differ in difficulty and in the mix of "
            "markets, so these numbers are not a ranking. Counts of markets, "
            "nothing about any person. Not advice.\nAll numbers and the "
            "method: {}").format(pct(p["week"]), pct(p["day"]),
                                 change_word(f["change"]).lower(),
                                 _by_topic(f, True), link)


def devto(kind: str, f: Mapping, link: str):
    p = f["rows"][0]
    week = kind.endswith("week")
    title = ("Did Polymarket's prices know more a day before than a week "
             "before? {}".format(f["to"]) if week else
             "How much did Polymarket's prices know a day before closing? "
             "{}".format(f["to"]))
    table = "\n".join("| {} | {:,} | {} | {} |".format(
        r["group"], r["n"], pct(r["day"]),
        pct(r["week"]) if r["week"] is not None else "n/a") for r in f["rows"])
    body = (
        "{q}\n\nData: Polymarket's public markets, {scope}. Markets that "
        "closed in the window, resolved Yes or No, are not part of a linked "
        "family, and traded at least $10,000: {n:,} of them.\n\n"
        "## How it is measured\n\nThe Brier score is the average squared "
        "distance between a price and what happened (1 for Yes, 0 for No). A "
        "price that always said 50% scores 0.25. \"How much the prices knew\" "
        "is 1 minus the score over 0.25: {explain}\n\n"
        "## The answer\n\n{answer}\n\n| Topic | Markets (a day before) | Knew, a day "
        "before | Knew, a week before |\n|---|---|---|---|\n{table}\n\nTopics are "
        "the venue's own labels, folded into a short list fixed before the data "
        "was read; a topic with fewer than 100 markets is not shown. Topics "
        "differ in difficulty and in the mix of markets (many crypto markets "
        "are short-term and near 50%), so this is a description, not a ranking, "
        "and no range is given because per-market scores are not kept.\n\n"
        "## What this does not say\n\nThat any topic is easy or hard to "
        "predict, that any price is wrong, or anything about a person, a party "
        "or an outlet. Not advice.\n\n## Check it yourself\n\n- All numbers and "
        "the method: {link}\n- The plan, written before the data: "
        "{repo}/blob/main/{doc}\n- The code and the data: {repo}\n").format(
            q=_question(kind), scope=_scope(f), n=f["markets"],
            explain=EXPLAIN,
            answer=("A week before closing the prices knew {}; a day before, "
                    "{}: {}.".format(pct(p["week"]), pct(p["day"]),
                                     change_word(f["change"]).lower())
                    if week else
                    "A day before closing, over all topics the prices knew "
                    "{}.".format(pct(p["day"]))),
            table=table, link=link, repo=posts.REPO, doc=DOC)
    return title, body


# ------------------------------------------------------------------- charts

def chart_path(post_id: str, base_dir: Path = None) -> Path:
    return (charts.CHARTS if base_dir is None else Path(base_dir)) \
        / post_id / "chart.png"


def draw(kind: str, f: Mapping, target: Path) -> Path:
    scope = _scope(f)
    if kind.startswith("question"):
        day = kind.endswith("day")
        return studycharts.draw_series_question(
            target, headline=_question(kind),
            lines=["Guess first. The answer is in Thursday's post."],
            options=list(POLL_DAY if day else POLL_WEEK),
            source="Data: Polymarket's public markets, {}.".format(scope))
    week = kind.endswith("week")
    return studycharts.draw_series_skill(
        target, title="How much did the prices know?",
        subtitle=("A day and a week before closing." if week
                  else "A day before closing."),
        rows=f["rows"], with_week=week,
        foot1="Polymarket, {}; {:,} markets.".format(scope, f["markets"]),
        foot2="Topics differ in difficulty: not a ranking. Counts, never "
              "people. Not advice.")


class Post:
    MARKER = MARKER

    def __init__(self, number: int, f: Mapping):
        self.number, self.kind, self.f = number, KINDS[number], f
        self.ID = post_id(number, self.kind)
        self._url = article_url()
        self.EARLIER = [("Part {}".format(i + 1), post_id(i, KINDS[i]))
                        for i in range(number)]
        question = self.kind.startswith("question")
        self.POLL = ((POLL_DAY if self.kind.endswith("day") else POLL_WEEK)
                     if question else ())
        self.POLL_HOURS = base.P.POLL_HOURS
        self.SKIP = ("devto",) if question else ()

    def ready(self) -> bool:
        if not self.f["ready"]:
            return False
        if self.kind.endswith("week"):
            return self.f["change"] is not None
        return True

    def article_url(self) -> str:
        return self._url

    def make_charts(self, base_dir: Path = None, force: bool = False) -> Path:
        target = chart_path(self.ID, base_dir)
        if force or not target.exists():
            draw(self.kind, self.f, target)
        charts.check_image(target)
        return target

    def images(self, result=None, base_dir: Path = None):
        return [("series", self.make_charts(base_dir).read_bytes(), self.alt())]

    def cover_url(self) -> str:
        return "{}data/directory/charts/{}/chart.png".format(posts.RAW, self.ID)

    def alt(self) -> str:
        if self.kind.startswith("question"):
            return "{} Choices: {}.".format(_question(self.kind),
                                            ", ".join(self.POLL))
        return "{} Pooled: {}. By topic: {}.".format(
            _question(self.kind), pct(self.f["rows"][0]["day"]),
            _by_topic(self.f, self.kind.endswith("week")))

    def texts(self, result=None) -> Mapping:
        link = self._url
        title, body = (devto(self.kind, self.f, link)
                       if self.kind.startswith("answer") else ("", ""))
        return {"bluesky": bluesky(self.kind, self.f),
                "mastodon": mastodon(self.kind, self.f, link),
                "telegram": telegram(self.kind, self.f, link),
                "devto": (title, body)}


def posts_of(state: Mapping = None) -> List[Post]:
    entry = base.edition(state)
    if entry is None:
        return []
    try:
        f = facts(entry)
    except base.Held:
        return []
    return [Post(n, f) for n in range(len(KINDS))]


def page(held: Mapping = None) -> Optional[str]:
    entry = base.edition()
    if entry is None:
        return None
    try:
        f = facts(entry)
    except base.Held:
        return None
    if not f["ready"]:
        return None
    esc = html.escape
    rows = "".join(
        "<tr><td>{}</td><td class=\"n\">{:,}</td><td class=\"n\">{}</td>"
        "<td class=\"n\">{}</td></tr>".format(
            esc(r["group"]), r["n"], pct(r["day"]),
            pct(r["week"]) if r["week"] is not None else "n/a")
        for r in f["rows"])
    items = []
    for number, kind in enumerate(KINDS):
        urls = links.urls(held or {}, post_id(number, kind))
        if urls:
            items.append("<li>{}: {}</li>".format(
                esc(kind.replace("-", " ")),
                ", ".join('<a href="{}">{}</a>'.format(esc(u), esc(n.title()))
                          for n, u in urls.items())))
    said = ("<h2>Where it was said</h2><ul>{}</ul>".format("".join(items))
            if items else "")
    drawn = "".join(
        '<p><img src="../charts/{}/chart.png" alt="{}" width="100%"></p>'.format(
            esc(p_.ID), esc(p_.alt()))
        for p_ in posts_of() if p_.kind.startswith("answer") and p_.ready()
        and chart_path(p_.ID).exists())
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<style>{style}</style></head><body>
<p class="note"><a href="../directory.html">The directory</a></p>
<h1>{title}</h1>
<p>Data: Polymarket's public markets, {scope}: {n:,} Yes/No markets that
resolved fully, were not one of a linked family, and had traded at least
$10,000, split by the topic labels the venue gives them (folded into a short
list fixed before any result was read).</p>
<h2>How it is measured</h2>
<p>The Brier score is the average squared distance between a price and what
happened (1 for Yes, 0 for No). A price that always said 50% scores 0.25. "How
much the prices knew" is 1 minus the score over 0.25: {explain} No range is
given, because per-market scores are not kept; every row shows its number of
markets. This is a description, not a ranking.</p>
{drawn}
<table><thead><tr><th>Topic</th><th class="n">Markets (a day before)</th>
<th class="n">Knew, a day before</th><th class="n">Knew, a week before</th>
</tr></thead><tbody>{rows}</tbody></table>
<h2>What this does not say</h2>
<ul>
<li>That a topic is easy or hard to predict, or that its prices are better or
worse than another's: topics differ in difficulty and in the mix of markets
(many crypto markets are short-term and near 50%).</li>
<li>That any price is wrong, or anything about a person, a party or an outlet.
No market is named.</li>
</ul>
<h2>Check it yourself</h2>
<p>The plan, written before the data:
<a href="{repo}/blob/main/{doc}">the pre-registration</a> and
<a href="{repo}/blob/main/docs/preregistration-calibration-topics.md">the one
for the topics</a>. The counts exactly as kept are in the repository
(<code>data/directory/calibration/topics.json</code>).</p>
{said}
</body></html>
""".format(title=esc(TITLE), style=render.STYLE, scope=esc(_scope(f)),
           n=f["markets"], explain=esc(EXPLAIN), drawn=drawn, rows=rows,
           repo=posts.REPO, doc=DOC, said=said)


def write(into: Path, held: Mapping = None) -> List[Path]:
    text = page(links.load() if held is None else held)
    if text is None:
        return []
    target = Path(into) / base.R.page_name(PAGE)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    for p_ in posts_of():
        made = chart_path(p_.ID)
        if made.exists():
            folder = Path(into) / "charts" / made.parent.name
            folder.mkdir(parents=True, exist_ok=True)
            (folder / made.name).write_bytes(made.read_bytes())
    return [target]


def main(argv=None) -> int:
    everything = posts_of()
    if not everything:
        print("{}: the counts by topic are not there yet".format(SLUG))
        return 0
    for p_ in everything:
        if p_.ready():
            existed = chart_path(p_.ID).exists()
            p_.make_charts()
            print("{}: {}".format(p_.ID, "kept" if existed else "drawn"))
        else:
            print("{}: held".format(p_.ID))
    return 0
