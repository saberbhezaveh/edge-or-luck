"""Polymarket calibration, said: one edition per week.

The words are a fixed template filled with the counts the weekly calibration
kept (`data/directory/calibration/state.json`, planned in
`docs/preregistration-calibration-weekly.md`). Nothing writes text at run time
and a number that does not add up stops the page and the posts. No market
identifier, person or wallet exists in the data this is built from.

Nothing is shown or said until the owner has released the first edition: the
file `data/directory/calibration/released.json` names the first week that may be
shown. That week and every later week are then said automatically, one edition
each, when the week was counted (status `published`, which needs enough markets).

It has the same shape as `bulkstudy.py`, so `publish_study` can say it.
"""
import html
import json
from pathlib import Path
from typing import List, Mapping, Optional, Tuple

from analysis.directory import (calib, calib_plan as P, charts, entries, links,
                                posts, render, studycharts)

ROOT = Path(__file__).resolve().parents[2]
PAGE = "studies/polymarket-calibration.html"
PLAN_DOC = P.DOC
RELEASED = ROOT / "data" / "directory" / "calibration" / "released.json"
TITLE = "Are Polymarket prices fair probabilities?"

#: What every text must say about where the data comes from.
MARKER = "Polymarket"
SOURCE = "Data: Polymarket's public Gamma and Data APIs. No account, no order."

MEANING = {"above": "Yes happened more often than the price said",
           "below": "Yes happened less often than the price said",
           "no_difference": "Yes happened about as often as the price said",
           "too_few": "too few markets to say", "empty": "no markets"}


class Inconsistent(ValueError):
    """The counts do not add up; nothing is written or said."""


def released(path: Path = None) -> Optional[str]:
    """The id of the first week the owner has released, or None."""
    path = Path(path) if path else RELEASED
    if not path.exists():
        return None
    return json.loads(path.read_text(encoding="utf-8")).get("first")


def shown(state: Mapping, first: str = None) -> List[Mapping]:
    """The weeks that may be shown: the released one and every later one."""
    first = released() if first is None else first
    weeks = list(state.get("weeks") or [])
    ids = [w["id"] for w in weeks]
    if not first or first not in ids:
        return []
    return weeks[ids.index(first):]


def load(path: Path = None, released_path: Path = None) -> Optional[Mapping]:
    state = calib.load(path)
    if not shown(state, released(released_path)):
        return None
    return state


def _n(number: int) -> str:
    return "{:,}".format(number)


def _day(text: str) -> str:
    return text[:10]


def _check_week(week: Mapping) -> None:
    if week["listed"] != week["counted"] + sum(week["rejected"].values()):
        raise Inconsistent("{}: listed does not add up".format(week["id"]))
    for h, one in week["horizons"].items():
        parts = one["no_price"] + one["stale"] + one["decided"] + one["counted"]
        if parts != week["counted"]:
            raise Inconsistent("{} at {} days: counts do not add up".format(
                week["id"], h))
        if sum(b["n"] for b in one["bins"]) != one["counted"]:
            raise Inconsistent("{} at {} days: bins do not add up".format(
                week["id"], h))


def _kinds(table: Mapping) -> Mapping:
    count = {k: 0 for k in MEANING}
    for b in table["bins"]:
        count[b["reading"]] += 1
    return count


def facts(state: Mapping, upto: int = None, first: str = None) -> Mapping:
    """The numbers one edition is built from: the week `upto` (the last shown
    when None) and everything shown up to it."""
    weeks = shown(state, first)
    if not weeks:
        raise Inconsistent("no week has been released")
    upto = len(weeks) - 1 if upto is None else upto
    weeks = weeks[:upto + 1]
    for w in weeks:
        _check_week(w)
    week = weeks[-1]
    total = calib.cumulative(weeks)
    tables = {h: calib.table(total[h]) for h in total}
    out = {"id": week["id"], "week": week, "first_edition": len(weeks) == 1,
           "from": _day(weeks[0]["window_from"]), "to": _day(week["window_to"]),
           "week_from": _day(week["window_from"]),
           "listed": sum(w["listed"] for w in weeks),
           "counted": sum(w["counted"] for w in weeks),
           "weeks": len(weeks), "tables": tables, "total": total,
           "kinds": {h: _kinds(t) for h, t in tables.items()},
           "weeks_all": weeks}
    for h in tables:
        if tables[h]["brier"] is None:
            raise Inconsistent("no market was counted at {} days".format(h))
    return out


def edition_id(week_id: str) -> str:
    return "study-polymarket-" + week_id


def article_url() -> str:
    return "{}/{}".format(posts.site(), PAGE)


def _scope(f: Mapping) -> str:
    if f["first_edition"]:
        return "from {} to {}".format(f["from"], f["to"])
    return "this week ({} to {})".format(f["week_from"], f["to"])


def _line(f: Mapping, h: str) -> str:
    t, k = f["tables"][h], f["kinds"][h]
    return ("{h} day{s} before close, {n} markets: Brier score {b}; "
            "{same} of 10 price bins were consistent with their price, {up} "
            "above, {down} below.").format(
                h=h, s="" if h == "1" else "s", n=_n(t["markets"]),
                b="{:.3f}".format(t["brier"]), same=k["no_difference"],
                up=k["above"], down=k["below"])


def _head(f: Mapping) -> str:
    if f["first_edition"]:
        return ("{} markets that closed {} to {} were counted.".format(
            _n(f["counted"]), f["from"], f["to"]))
    return ("{} more markets this week, {} in all since {}.".format(
        _n(f["week"]["counted"]), _n(f["counted"]), f["from"]))


def bluesky(f: Mapping) -> str:
    t, k = f["tables"]["1"], f["kinds"]["1"]
    return ("Polymarket prices vs what happened: {n} resolved Yes/No markets "
            "since {first}. At 1 day before close the Brier score is {b} "
            "(0.25 = always saying 50%); {same} of 10 price bins were "
            "consistent with their price, {up} above, {down} below."
            "\n\nData: Polymarket's public APIs.\n\n"
            "Full article · Code").format(
                n=_n(f["counted"]), first=f["from"],
                b="{:.3f}".format(t["brier"]), same=k["no_difference"],
                up=k["above"], down=k["below"])


def mastodon(f: Mapping, link: str) -> str:
    t, k = f["tables"]["1"], f["kinds"]["1"]
    return ("When Polymarket's price said X%, how often did Yes happen? "
            "{n} resolved Yes/No markets since {first}: at 1 day before close "
            "the Brier score is {b} (0.25 = always saying 50%), and {same} of "
            "10 price bins were consistent with their price ({up} above, "
            "{down} below).\n\n"
            "Data: Polymarket's public APIs.\n\n"
            "Full article: {link}\nCode: {repo}\n\n#OpenData #Statistics"
            ).format(n=_n(f["counted"]), first=f["from"],
                     b="{:.3f}".format(t["brier"]), same=k["no_difference"],
                     up=k["above"], down=k["below"], link=link, repo=posts.REPO)


def telegram(f: Mapping, link: str) -> str:
    return (
        "Are Polymarket prices fair probabilities?\n\n"
        "{head} Every market counted is a Yes/No question that resolved "
        "fully, is not one of a linked family of candidates, and traded at "
        "least $10,000. For each we read the Yes price 7 days and 1 day "
        "before it closed and asked how often Yes then happened, in ten "
        "price bins.\n\n"
        "{one}\n{seven}\n\n"
        "How to read it. A bin is called above or below its price only when "
        "the gap is larger than chance explains (a Wilson 95% range) and "
        "the bin holds at least 30 markets; otherwise it is called no "
        "difference or too few. Markets already priced below 1% or above 99% "
        "are left out, counted. This says nothing about profit: fees, spreads "
        "and the market's own movement are not in it, and nobody is named.\n\n"
        "{source}\n"
        "Full Article (Method, every bin and data): {link}\n\n"
        "Code, and the plan written before it: {repo}").format(
            head=_head(f), one=_line(f, "1"), seven=_line(f, "7"),
            source=SOURCE, link=link, repo=posts.REPO)


def _bins_md(table: Mapping) -> str:
    rows = []
    for i, b in enumerate(table["bins"]):
        label = "{:.1f} to {:.1f}".format(i / P.BINS, (i + 1) / P.BINS)
        if b["n"] == 0:
            rows.append("| {} | 0 | | | | empty |\n".format(label))
        else:
            rows.append("| {} | {} | {:.1f}% | {:.1f}% | {:.1f}% to {:.1f}% "
                        "| {} |\n".format(
                            label, _n(b["n"]), 100 * b["mean_price"],
                            100 * b["share"], 100 * b["low"], 100 * b["high"],
                            b["reading"].replace("_", " ")))
    return "".join(rows)


def devto(f: Mapping, link: str) -> Tuple[str, str]:
    t1 = f["tables"]["1"]
    title = ("Polymarket prices vs what happened: Brier score {b} at 1 day "
             "before close").format(b="{:.3f}".format(t1["brier"]))
    head = ("| Price bin | Markets | Average price | Yes share | 95% range "
            "| Reading |\n|---|---|---|---|---|---|\n")
    body = (
        "When Polymarket's price said X%, how often did Yes happen? "
        "{head}\n\n"
        "## What we did\n\n"
        "Every Polymarket market that closed {scope}, was a Yes/No question "
        "that resolved fully (a final price of exactly 1 and 0), was not one "
        "of a linked family of candidates, and had traded at least $10,000. "
        "For each we read the Yes price 7 days and 1 day before it closed "
        "and put it in one of ten price bins, then counted how often Yes "
        "happened. The plan was written before the first run.\n\n"
        "## 1 day before close\n\n{one}\n\n{h}{bins1}\n"
        "## 7 days before close\n\n{seven}\n\n{h}{bins7}\n"
        "## How to read it\n\n"
        "The Brier score is the average squared miss; 0.25 is what always "
        "saying 50% scores, and lower is better. A bin is called above or "
        "below its price only when the gap is larger than a Wilson 95% range "
        "explains and the bin holds at least 30 markets. Markets already "
        "priced below 1% or above 99% are left out and counted, and so are "
        "markets with no price that early. This says nothing about profit: "
        "fees, spreads and the market's own movement are not in it. Only "
        "Yes/No markets of at least $10,000 are in it, so it says nothing "
        "about small markets, score families, or markets that resolved 50-50."
        "\n\nNo market is named and no identifier is kept: only the counts.\n\n"
        "## Check it yourself\n\n"
        "- The article, with the method and every number: {link}\n"
        "- The plan, written before the code: {repo}/blob/main/{plan}\n"
        "- The code and the counts: {repo}\n\n"
        "{source}\n").format(
            head=_head(f), scope=_scope(f), one=_line(f, "1"),
            seven=_line(f, "7"), h=head,
            bins1=_bins_md(f["tables"]["1"]), bins7=_bins_md(f["tables"]["7"]),
            link=link, repo=posts.REPO, plan=PLAN_DOC, source=SOURCE)
    return title, body


class Edition:
    """One week's words, in the shape `publish_study` says."""

    MARKER = MARKER

    def __init__(self, state: Mapping, upto: int, first: str = None):
        self.state, self.upto, self.first = state, upto, first
        self.ID = edition_id(shown(state, first)[upto]["id"])

    def article_url(self) -> str:
        return article_url()

    def make_charts(self, base: Path = None, force: bool = False) -> Path:
        return make_chart(self.state, self.upto, self.first, base, force)

    def images(self, result: Mapping = None, base: Path = None):
        f = facts(self.state, self.upto, self.first)
        target = self.make_charts(base)
        return [("reliability", target.read_bytes(), alt(f))]

    def cover_url(self) -> str:
        return "{}data/directory/charts/{}/reliability.png".format(
            posts.RAW, self.ID)

    def texts(self, result: Mapping = None) -> Mapping:
        f = facts(self.state, self.upto, self.first)
        link = article_url()
        return {"bluesky": bluesky(f), "mastodon": mastodon(f, link),
                "telegram": telegram(f, link), "devto": devto(f, link),
                "facts": f}


def chart_path(week_id: str, base: Path = None) -> Path:
    return ((charts.CHARTS if base is None else Path(base))
            / edition_id(week_id) / "reliability.png")


def make_chart(state: Mapping, upto: int = None, first: str = None,
               base: Path = None, force: bool = False) -> Path:
    """The running chart as of one week: drawn if missing, never redrawn."""
    f = facts(state, upto, first)
    target = chart_path(f["id"], base)
    if force or not target.exists():
        studycharts.draw_reliability(f["tables"], target, first=f["from"],
                                     last=f["to"], markets=f["counted"])
    charts.check_image(target)
    return target


def _kept(state: Mapping):
    """The chart of the latest week if the calibration run has drawn it."""
    one = chart_path(facts(state, None, released())["id"])
    return one if one.exists() else None


def alt(f: Mapping) -> str:
    parts = []
    for h in ("1", "7"):
        t, k = f["tables"][h], f["kinds"][h]
        parts.append("{} day{} before close: {} markets, {} of 10 price bins "
                     "consistent with their price, {} above, {} below".format(
                         h, "" if h == "1" else "s", _n(t["markets"]),
                         k["no_difference"], k["above"], k["below"]))
    return ("Two charts of the average price in each of ten price bins "
            "against how often Yes happened, for Polymarket markets that "
            "closed {} to {}. {}.".format(f["from"], f["to"], "; ".join(parts)))


def editions(state: Mapping, first: str = None) -> List[Edition]:
    """The editions to say, oldest first: one for each shown week that was
    counted (enough markets), none for a week with too few."""
    out = []
    for i, week in enumerate(shown(state, first)):
        if week["status"] == entries.PUBLISHED:
            out.append(Edition(state, i, first))
    return out


def _table_html(h: str, table: Mapping) -> str:
    esc = html.escape
    rows = []
    for i, b in enumerate(table["bins"]):
        label = "{:.1f} to {:.1f}".format(i / P.BINS, (i + 1) / P.BINS)
        if b["n"] == 0:
            rows.append("<tr><td>{}</td><td>0</td><td></td><td></td><td></td>"
                        "<td>empty</td></tr>".format(label))
        else:
            rows.append(
                "<tr><td>{}</td><td>{}</td><td>{:.1f}%</td><td>{:.1f}%</td>"
                "<td>{:.1f}% to {:.1f}%</td><td>{}</td></tr>".format(
                    label, _n(b["n"]), 100 * b["mean_price"], 100 * b["share"],
                    100 * b["low"], 100 * b["high"],
                    esc(MEANING[b["reading"]])))
    return ("<h3>{h} day{s} before close</h3><p>{n} markets, Brier score {b} "
            "(0.25 is always saying 50%). {nop} had no price that early, {st} "
            "a price older than 12 hours, {dec} were already decided (below "
            "1% or above 99%).</p><table><tr><th>Price bin</th><th>Markets"
            "</th><th>Average price</th><th>Yes share</th><th>95% range</th>"
            "<th>Reading</th></tr>{rows}</table>").format(
                h=h, s="" if h == "1" else "s", n=_n(table["markets"]),
                b="{:.3f}".format(table["brier"]), nop=_n(table["no_price"]),
                st=_n(table["stale"]), dec=_n(table["decided"]),
                rows="".join(rows))


def page(state: Mapping, held: Mapping = None, first: str = None) -> str:
    f = facts(state, None, first)
    esc = html.escape
    said = ""
    items = []
    for ed in editions(state, first):
        urls = links.urls(held or {}, ed.ID)
        if urls:
            items.append("<li>{}: {}</li>".format(
                esc(ed.ID.replace("study-polymarket-calibration-", "")),
                ", ".join('<a href="{}">{}</a>'.format(esc(u), esc(n.title()))
                          for n, u in urls.items())))
    if items:
        said = "<h2>Where it was said</h2><ul>{}</ul>".format("".join(items))
    record = esc(json.dumps({"weeks": f["weeks_all"]}, indent=1,
                            sort_keys=True))
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<style>{style}</style></head><body>
<p class="note"><a href="../directory.html">The directory</a></p>
<h1>{title}</h1>
<p>{source}</p>

<h2>The answer so far</h2>
{picture}<p>{head} The table is kept running: each Tuesday the markets that closed
since the last count are added.</p>
{one}
{seven}

<h2>What was done</h2>
<p>Every Polymarket market that closed in the window, was a Yes/No question
that resolved fully, was not one of a linked family of candidates and had
traded at least $10,000, is counted once. Its Yes price 7 days and 1 day before
it closed goes in one of ten price bins; a bin is called above or below its
price only when it holds at least 30 markets and the gap is larger than a
Wilson 95% range explains. The plan was written before the first run, and no
market identifier is kept.</p>

<h2>What this does not say</h2>
<ul>
<li>That a price is wrong, or that anyone could have made money from a gap:
fees, spreads and the market's own movement are not in it.</li>
<li>Anything about small markets, families of candidates, markets that resolved
50-50, or markets whose answer was already clear.</li>
<li>That a price a week before closing is the price a trader at that moment
would have faced for a market that was about to move.</li>
<li>Markets that closed more than 120 days after their scheduled end date are
not listed (about 0.3 percent in a sample).</li>
</ul>

<h2>Check it yourself</h2>
<p>The plan: <a href="{repo}/blob/main/{plan}">the pre-registration</a>. The
counts exactly as kept, nothing finer:</p>
<pre>{record}</pre>
{said}
</body></html>
""".format(title=esc(TITLE), style=render.STYLE, source=esc(SOURCE),
           head=esc(_head(f)), one=_table_html("1", f["tables"]["1"]),
           seven=_table_html("7", f["tables"]["7"]), repo=posts.REPO,
           plan=PLAN_DOC, record=record, said=said,
           picture=('<p><img src="../charts/{}/reliability.png" alt="{}" '
                    'width="100%"></p>\n'.format(esc(edition_id(f["id"])),
                                                esc(alt(f)))
                    if chart_path(f["id"]).exists() else ""))


def write(into: Path, held: Mapping = None) -> List[Path]:
    state = load()
    if state is None:
        return []
    held = links.load() if held is None else held
    target = Path(into) / PAGE
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(page(state, held), encoding="utf-8")
    made = _kept(state)           # the site build draws nothing; it only copies
    if made is not None:
        out = Path(into) / "charts" / made.parent.name
        out.mkdir(parents=True, exist_ok=True)
        (out / made.name).write_bytes(made.read_bytes())
    return [target]


def main(argv=None) -> int:
    """Draw the chart of every counted week that lacks one."""
    state = load()
    if state is None:
        print("no week has been released; no chart drawn")
        return 0
    for edition in editions(state):
        existed = chart_path(shown(state, edition.first)[edition.upto]["id"]
                             ).exists()
        edition.make_charts()
        print("{}: {}".format(edition.ID, "kept" if existed else "drawn"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
