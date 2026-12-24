"""A mini-series from the calibration by topic: two questions, two answers.

    docs/preregistration-series.md   is the plan; `series_plan` is its
                                     constants and a test reads both.

    python -m analysis.directory.series     # draw the charts, start the series

The posts are fixed templates filled with counts: nothing is written by a model
when they go out. A post that cannot be said as the plan says (too few markets,
the counts do not add up, no picture) is held, and nothing is posted for it.
"""
import datetime as dt
import html
import json
from pathlib import Path
from typing import List, Mapping, Optional

from analysis.directory import (calibtopics as T, calibtopics_plan as TP, charts,
                                links, posts, render, series_plan as P,
                                seriesround as R, studycharts)
from analysis.directory.null import wilson

ROOT = Path(__file__).resolve().parents[2]
STATE = ROOT / "data" / "directory" / "series.json"
MARKER = P.SOURCE_WORD

TITLE = "At the two ends of the scale: how often were Polymarket's surest and longest-shot prices wrong?"
SOURCE = ("Data: Polymarket's public markets, {from_} to {to}. No account, no "
          "order, no wallet.")

HIGH, LOW = "high", "low"

#: What the queue (`seriesqueue`) needs of every series.
SLUG, DAYS, LATE_DAYS = P.SLUG, P.DAYS, P.LATE_DAYS


class Held(ValueError):
    """The post cannot be said as the plan says; nothing is posted for it."""


# -------------------------------------------------------------------- facts

def _row(name: str, bin_: Mapping, high: bool) -> Optional[Mapping]:
    n, yes = bin_["n"], bin_["yes"]
    if n < P.FEWEST_IN_BIN:
        return None
    mean = bin_["price_sum"] / n
    low, hi = wilson(yes, n, 1.96)
    if high:                                   # the rate that went the other way
        count, rate, lo, up, expected = n - yes, 1 - yes / n, 1 - hi, 1 - low, 1 - mean
        reading = ("more" if lo > expected else "less" if up < expected
                   else "same")
    else:                                      # the rate that happened anyway
        count, rate, lo, up, expected = yes, yes / n, low, hi, mean
        reading = ("more" if lo > expected else "less" if up < expected
                   else "same")
    return {"group": name, "n": n, "count": count, "rate": rate, "low": lo,
            "high": up, "expected": expected, "reading": reading,
            "one_in": (round(n / count) if count else None)}


def facts(entry: Mapping) -> Mapping:
    """The two ends, by topic, from one edition of the counts. Raises `Held`
    when the counts do not add up."""
    rep = T.report(entry)
    if rep["counted_at_one_day_by_groups"] != rep["counted_at_one_day_total"]:
        raise Held("the groups do not add up to the total")
    out = {"from": entry["window_from"][:10], "to": entry["window_to"][:10],
           "markets": entry["total"][P.HORIZON]["counted"],
           "weekly_counted": TP.WEEKLY_FIRST_COUNTED,
           "counted": entry["counted"]}
    for end, bin_no, high in ((HIGH, P.HIGH_BIN, True), (LOW, P.LOW_BIN, False)):
        pooled = _row(P.POOLED, entry["total"][P.HORIZON]["bins"][bin_no], high)
        rows = []
        for g in rep["groups"]:
            row = _row(g["group"], entry_bin(entry, g["group"], bin_no), high)
            if row:
                rows.append(row)
        out[end] = {"pooled": pooled, "groups": rows,
                    "ready": bool(pooled) and len(rows) >= P.FEWEST_GROUPS}
    return out


def entry_bin(entry: Mapping, group: str, bin_no: int) -> Mapping:
    """One bin of a reported group, folding the groups that were folded."""
    rep = T.report(entry)
    if group == TP.OTHER:
        parts = [entry["groups"][n] for n in rep["folded_into_other"]] + [
            entry["groups"][TP.OTHER]]
        return T._fold(parts)[P.HORIZON]["bins"][bin_no]
    return entry["groups"][group][P.HORIZON]["bins"][bin_no]


def edition(state: Mapping = None) -> Optional[Mapping]:
    """The edition of the round in use (the first unless `seriesround.use`)."""
    state = T.load() if state is None else state
    held = state.get("editions") or []
    return held[R.index()] if len(held) > R.index() else None


def rounds(state: Mapping = None) -> int:
    """How many rounds there are to run: one for each edition counted."""
    state = T.load() if state is None else state
    return len(state.get("editions") or [])


def post_id(number: int, kind: str) -> str:
    return "series-{}{}-{}-{}".format(P.SLUG, R.tag(), number + 1, kind)


# --------------------------------------------------------------------- text

def pct(x: float) -> str:
    return "{:.1f}%".format(100 * x)


def one_in(row: Mapping) -> str:
    return "none" if row["one_in"] is None else "1 in {:,}".format(row["one_in"])


VERDICT = {"more": "more often than the prices said",
           "less": "less often than the prices said",
           "same": "about as often as the prices said"}


def _scope(f: Mapping) -> str:
    return "{} to {}".format(f["from"], f["to"])


def article_url() -> str:
    return "{}/{}".format(posts.site(), R.page_name(P.PAGE))


def bluesky(kind: str, f: Mapping) -> str:
    end = HIGH if kind.endswith(HIGH) else LOW
    pooled = f[end]["pooled"]
    if kind == "question-high":
        return ("When a Polymarket market was 90%+ sure a day before it "
                "closed, how often did it still get it wrong?\n\nGuess first. "
                "Reply with: under 2%, 2-5%, 5-10% or over 10%. Answer "
                "Thursday.")
    if kind == "question-low":
        return ("When a Polymarket market gave something 10% or less a day "
                "before it closed, how often did it happen anyway?\n\nGuess "
                "first. Reply with: under 2%, 2-5%, 5-10% or over 10%. Answer "
                "Thursday.")
    if kind == "answer-high":
        return ("Answer: of {:,} Polymarket markets at 90%+ a day before "
                "closing, {} went the other way: {} ({}). The prices implied "
                "{}. By topic in the chart.").format(
                    pooled["n"], pooled["count"], pct(pooled["rate"]),
                    one_in(pooled), pct(pooled["expected"]))
    return ("Answer: of {:,} Polymarket markets at 10% or less a day before "
            "closing, {} happened anyway: {} ({}). The prices implied {}. By "
            "topic in the chart.").format(
                pooled["n"], pooled["count"], pct(pooled["rate"]),
                one_in(pooled), pct(pooled["expected"]))


def _by_topic(kind: str, f: Mapping) -> str:
    end = HIGH if kind.endswith(HIGH) else LOW
    word = "went the other way" if end == HIGH else "happened anyway"
    if not f[end]["groups"]:
        return "no topic had 100 markets at this end"
    return ("; ".join("{}: {} ({})".format(r["group"], one_in(r), pct(r["rate"]))
                      for r in f[end]["groups"])
            + " [" + word + "]. Topics with fewer than 100 markets here are "
            "not shown")


def _question(kind: str) -> str:
    return ("When a Polymarket market was at least 90% sure a day before it "
            "closed, how often did it still get it wrong?" if kind.endswith(HIGH)
            else "When a Polymarket market gave something 10% or less a day "
            "before it closed, how often did it happen anyway?")


def mastodon(kind: str, f: Mapping, link: str) -> str:
    if kind.startswith("question"):
        return ("{}\n\nGuess first with the poll. Answer on Thursday. Data: "
                "Polymarket's public markets, {}, {:,} markets.\n\n#OpenData "
                "#Statistics").format(_question(kind), _scope(f), f["markets"])
    end = HIGH if kind.endswith(HIGH) else LOW
    p = f[end]["pooled"]
    what = "went the other way" if end == HIGH else "happened anyway"
    return ("Answer: of {:,} Polymarket markets priced {} a day before they "
            "closed, {} {}: {}, about {}. The prices implied {}.\n\nBy topic, "
            "same markets split by the venue's own labels, in the chart. "
            "Counts of markets, nothing about any person. Not advice.\n\n{}"
            "\n\n#OpenData #Statistics").format(
                p["n"], "at 90% or more" if end == HIGH else "at 10% or less",
                p["count"], what, pct(p["rate"]), one_in(p),
                pct(p["expected"]), link)


def telegram(kind: str, f: Mapping, link: str) -> str:
    if kind.startswith("question"):
        return ("{}\n\nGuess first in the poll below. The answer comes on "
                "Thursday.\n\nData: Polymarket's public markets, {}, {:,} "
                "markets.\nHow it is counted, written before the data: {}"
                ).format(_question(kind), _scope(f), f["markets"], link)
    end = HIGH if kind.endswith(HIGH) else LOW
    p = f[end]["pooled"]
    what = "went the other way" if end == HIGH else "happened anyway"
    verdict = VERDICT[p["reading"]]
    return ("Answer: of {:,} Polymarket markets priced {} a day before they "
            "closed, {} {}: {} of them, about {}.\n\nThe prices implied {}, so "
            "this happened {} (95% range {} to {}).\n\nBy topic "
            "(the venue's own labels, same markets): {}.\n\nCounts of "
            "markets, nothing about any person. Not advice.\nAll numbers and "
            "the method: {}").format(
                p["n"], "at 90% or more" if end == HIGH else "at 10% or less",
                p["count"], what, pct(p["rate"]), one_in(p), pct(p["expected"]),
                verdict, pct(p["low"]), pct(p["high"]), _by_topic(kind, f), link)


def devto(kind: str, f: Mapping, link: str):
    end = HIGH if kind.endswith(HIGH) else LOW
    p = f[end]["pooled"]
    high = end == HIGH
    title = ("Almost certain, how often wrong? Polymarket's 90%+ prices, "
             "{}".format(f["to"]) if high else
             "Long shots: how often did Polymarket's 10% prices happen? "
             "{}".format(f["to"]))
    what = "went the other way" if high else "happened anyway"
    rows = "\n".join("| {} | {:,} | {} | {} | {} |".format(
        r["group"], r["n"], r["count"], pct(r["rate"]), pct(r["expected"]))
        for r in [p] + f[end]["groups"])
    body = (
        "{q}\n\nData: Polymarket's public markets, {scope}. Markets that "
        "closed in the window, resolved Yes or No, are not part of a linked "
        "family, and traded at least $10,000: {n:,} of them. The price is the "
        "Yes price one day before the market closed.\n\n"
        "## The answer\n\nOf {pn:,} markets priced {where}, {c} {what}: {rate}, "
        "about {k}. The prices implied {exp}, so this happened {verdict} "
        "(95% range {lo} to {hi}).\n\n"
        "| Topic | Markets | {col} | Rate | Implied |\n|---|---|---|---|---|\n"
        "{rows}\n\nTopics are the venue's own labels, folded into a short list "
        "fixed before the data was read. A topic with fewer than 100 markets "
        "at this end is not shown (none is shown if none has that many).\n\n"
        "## What this does not say\n\nThat any price is wrong, that a gap "
        "could have been traded (fees, spreads and the market's own movement "
        "are not in it), or anything about a person or an outlet. Not advice.\n\n"
        "## Check it yourself\n\n- All numbers and the method: {link}\n- The "
        "plan, written before the data: {repo}/blob/main/{doc}\n- The code and "
        "the data: {repo}\n").format(
            q=_question(kind), scope=_scope(f), n=f["markets"], pn=p["n"],
            where="at 90% or more" if high else "at 10% or less",
            c=p["count"], what=what, rate=pct(p["rate"]), k=one_in(p),
            exp=pct(p["expected"]),
            verdict=VERDICT[p["reading"]],
            lo=pct(p["low"]), hi=pct(p["high"]),
            col="Went the other way" if high else "Happened anyway", rows=rows,
            link=link, repo=posts.REPO, doc=P.DOC)
    return title, body


# ------------------------------------------------------------------- charts

def chart_path(post_id: str, base: Path = None) -> Path:
    return (charts.CHARTS if base is None else Path(base)) / post_id / "chart.png"


def draw(kind: str, f: Mapping, target: Path) -> Path:
    scope = _scope(f)
    if kind.startswith("question"):
        return studycharts.draw_series_question(
            target, headline=_question(kind),
            lines=["Guess first. The answer is in Thursday's post."],
            options=list(P.POLL),
            source="Data: Polymarket's public markets, {}.".format(scope))
    end = HIGH if kind.endswith(HIGH) else LOW
    rows = [f[end]["pooled"]] + f[end]["groups"]
    high = end == HIGH
    return studycharts.draw_series_rates(
        target,
        title=("Almost certain: how often were they wrong?" if high
               else "Long shots: how often did they happen?"),
        subtitle=("Priced at 90% or more a day before closing." if high
                  else "Priced at 10% or less a day before closing."),
        rows=rows,
        rate_name=("Resolved the other way" if high
                   else "Happened anyway"),
        foot1="Polymarket, {}; {:,} markets.".format(scope, f["markets"]),
        foot2="Counts of markets, never people. Not advice.")


# --------------------------------------------------------------------- posts

class Post:
    """One post of the series, in the shape `publish_study` says."""

    MARKER = MARKER

    def __init__(self, number: int, f: Mapping):
        self.number, self.kind, self.f = number, P.KINDS[number], f
        self.ID = post_id(number, self.kind)
        self._url = article_url()
        self.EARLIER = [("Part {}".format(i + 1), post_id(i, P.KINDS[i]))
                        for i in range(number)]
        question = self.kind.startswith("question")
        self.POLL = P.POLL if question else ()
        self.POLL_HOURS = P.POLL_HOURS
        self.SKIP = ("devto",) if question else ()

    def end(self) -> str:
        return HIGH if self.kind.endswith(HIGH) else LOW

    def ready(self) -> bool:
        return bool(self.f[self.end()]["ready"])

    def article_url(self) -> str:
        return self._url

    def make_charts(self, base: Path = None, force: bool = False) -> Path:
        target = chart_path(self.ID, base)
        if force or not target.exists():
            draw(self.kind, self.f, target)
        charts.check_image(target)
        return target

    def images(self, result=None, base: Path = None):
        target = self.make_charts(base)
        return [("series", target.read_bytes(), self.alt())]

    def cover_url(self) -> str:
        return "{}data/directory/charts/{}/chart.png".format(posts.RAW, self.ID)

    def alt(self) -> str:
        if self.kind.startswith("question"):
            return "{} Choices: {}.".format(_question(self.kind),
                                            ", ".join(P.POLL))
        p = self.f[self.end()]["pooled"]
        return ("{} Pooled: {} of {:,} markets, {}; the prices implied {}. "
                "By topic: {}.").format(
                    _question(self.kind), p["count"], p["n"], pct(p["rate"]),
                    pct(p["expected"]), _by_topic(self.kind, self.f))

    def texts(self, result=None) -> Mapping:
        link = self._url
        title, body = (devto(self.kind, self.f, link)
                       if self.kind.startswith("answer") else ("", ""))
        return {"bluesky": bluesky(self.kind, self.f),
                "mastodon": mastodon(self.kind, self.f, link),
                "telegram": telegram(self.kind, self.f, link),
                "devto": (title, body)}


def posts_of(state: Mapping = None) -> List[Post]:
    entry = edition(state)
    if entry is None:
        return []
    try:
        f = facts(entry)
    except Held:
        return []
    return [Post(n, f) for n in range(len(P.KINDS))]


# ----------------------------------------------------------------- schedule

def load_state(path: Path = None) -> dict:
    path = Path(path) if path else STATE
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def save_state(state: Mapping, path: Path = None) -> None:
    path = Path(path) if path else STATE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=1, sort_keys=True), encoding="utf-8")


def start(today: dt.date, state: Mapping, ready: bool,
          slug: str = P.SLUG) -> Mapping:
    """Record the Monday a series starts: today if it is a Monday, else the
    next one. Once recorded it never moves."""
    if state.get(slug, {}).get("start") or not ready:
        return state
    ahead = (7 - today.weekday()) % 7
    return dict(state, **{slug: {"start": (today + dt.timedelta(days=ahead)
                                           ).isoformat()}})


def due(today: dt.date, state: Mapping = None,
        all_posts: List[Post] = None) -> List[Post]:
    """The posts whose day is today or past, and that the plan can say: an
    answer up to LATE_DAYS after its day, a question until the day of its
    answer. A post later than that is never said."""
    state = load_state() if state is None else state
    begun = state.get(P.SLUG, {}).get("start")
    all_posts = posts_of() if all_posts is None else all_posts
    if not begun or not all_posts:
        return []
    day0 = dt.date.fromisoformat(begun)
    out = []
    for post_ in all_posts:
        date = day0 + dt.timedelta(days=P.DAYS[post_.number])
        if post_.kind.startswith("question"):
            last = day0 + dt.timedelta(days=P.DAYS[post_.number + 1] - 1)
        else:
            last = date + dt.timedelta(days=P.LATE_DAYS)
        if date <= today <= last and post_.ready():
            out.append(post_)
    return out


# --------------------------------------------------------------------- page

def page(held: Mapping = None) -> Optional[str]:
    entry = edition()
    if entry is None:
        return None
    try:
        f = facts(entry)
    except Held:
        return None
    esc = html.escape
    sections = []
    for end, heading, col in ((HIGH, "Priced at 90% or more: how often did it go "
                               "the other way?", "Went the other way"),
                              (LOW, "Priced at 10% or less: how often did it "
                               "happen anyway?", "Happened anyway")):
        if not f[end]["ready"]:
            sections.append("<h2>{}</h2><p>Fewer than {} markets at this end, "
                            "so it is not shown.</p>".format(
                                esc(heading), P.FEWEST_IN_BIN))
            continue
        rows = "".join(
            "<tr><td>{}</td><td class=\"n\">{:,}</td><td class=\"n\">{}</td>"
            "<td class=\"n\">{}</td><td class=\"n\">{}</td><td class=\"n\">{} to "
            "{}</td></tr>".format(esc(r["group"]), r["n"], r["count"],
                                 pct(r["rate"]), pct(r["expected"]),
                                 pct(r["low"]), pct(r["high"]))
            for r in [f[end]["pooled"]] + f[end]["groups"])
        sections.append(
            "<h2>{}</h2><table><thead><tr><th>Topic</th><th class=\"n\">Markets"
            "</th><th class=\"n\">{}</th><th class=\"n\">Rate</th><th class=\"n\">"
            "Prices implied</th><th class=\"n\">95% range</th></tr></thead>"
            "<tbody>{}</tbody></table>".format(esc(heading), esc(col), rows))
    said = ""
    items = []
    for number, kind in enumerate(P.KINDS):
        pid = post_id(number, kind)
        urls = links.urls(held or {}, pid)
        if urls:
            items.append("<li>{}: {}</li>".format(
                esc(kind.replace("-", " ")),
                ", ".join('<a href="{}">{}</a>'.format(esc(u), esc(n.title()))
                          for n, u in urls.items())))
    if items:
        said = "<h2>Where it was said</h2><ul>{}</ul>".format("".join(items))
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
<p>{source}</p>
<p>{n:,} Polymarket markets are in this count, closed {scope}: Yes/No markets
that resolved fully, were not one of a linked family, and had traded at least
$10,000. The price is the Yes price one day before the market closed. The same
markets as the weekly calibration, split by the topic labels the venue gives
them (folded into a short list fixed before any result was read).</p>
{drawn}{sections}
<h2>What this does not say</h2>
<ul>
<li>That a price is wrong, or that a gap could have been traded: fees,
spreads and the market's own movement are not in it.</li>
<li>Anything about a person, a party or an outlet. No market is named; the
groups are the venue's own topic words.</li>
<li>That a topic is easy or hard to predict: a topic with fewer than {fewest}
markets at an end is not shown (so some topics are missing from each table),
and the topics are compared several at a time, so one of them standing out can
be luck.</li>
</ul>
<h2>Check it yourself</h2>
<p>The plan, written before the data:
<a href="{repo}/blob/main/{doc}">the pre-registration</a> and
<a href="{repo}/blob/main/docs/preregistration-calibration-topics.md">the one
for the topics</a>. The counts exactly as kept, nothing finer, are in the
repository (<code>data/directory/calibration/topics.json</code>).</p>
{said}
</body></html>
""".format(title=esc(TITLE), style=render.STYLE,
           source=esc(SOURCE.format(from_=f["from"], to=f["to"])),
           n=f["markets"], scope=esc(_scope(f)), drawn=drawn,
           sections="".join(sections), fewest=P.FEWEST_IN_BIN, repo=posts.REPO,
           doc=P.DOC, said=said)


def write(into: Path, held: Mapping = None) -> List[Path]:
    text = page(links.load() if held is None else held)
    if text is None:
        return []
    target = Path(into) / R.page_name(P.PAGE)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    out = [target]
    for p_ in posts_of():
        made = chart_path(p_.ID)
        if made.exists():
            folder = Path(into) / "charts" / made.parent.name
            folder.mkdir(parents=True, exist_ok=True)
            (folder / made.name).write_bytes(made.read_bytes())
    return out


def main(argv=None) -> int:
    """Draw the charts of the posts the plan can say. The start is recorded by
    the queue (`seriesqueue`), which decides which series is next."""
    everything = posts_of()
    if not everything:
        print("{}: the counts by topic are not there yet; nothing drawn".format(
            P.SLUG))
        return 0
    for p_ in everything:
        if p_.ready():
            existed = chart_path(p_.ID).exists()
            p_.make_charts()
            print("{}: {}".format(p_.ID, "kept" if existed else "drawn"))
        else:
            print("{}: held (too few markets at that end)".format(p_.ID))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
