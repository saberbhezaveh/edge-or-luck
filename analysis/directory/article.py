"""One article per run, on the site: the long, checkable version of the story.

The four posts are for a reader who has never heard of the project. This page
is for one who wants to check it: the question, the design, every number, both
charts, the ten lines of the inspection, what the run does not say, the entry
exactly as recorded, and the exact words that were sent to each platform.

Static, no script, built from the entry, the links file and the charts. What it
shows of a post is the text that was saved when the post was made, not a text
recomputed later, so it cannot drift from what was said; a run that has not
been posted shows what would be said and says so.
"""
import json
import re
import shutil
from pathlib import Path
from typing import Iterable, Mapping, Optional

from analysis.directory import charts, entries, links, plan, posts, render, voices, words
from analysis.directory import traders as book

EXTRA = """
pre{white-space:pre-wrap;word-break:break-word;background:#fff;
border:1px solid var(--line);border-radius:6px;padding:.7rem .9rem;
font:13.5px/1.5 ui-monospace,SFMono-Regular,Menlo,monospace;margin:.5rem 0}
img{max-width:100%;height:auto;border:1px solid var(--line);border-radius:6px;
margin:.6rem 0;background:#fff}
.lede{font-size:1.12rem}
"""

SAYABLE = (entries.PUBLISHED, entries.PIPELINE_FAILED)


def sayable(runs: Iterable[Mapping]) -> list:
    return sorted((one for one in runs if one["status"] in SAYABLE),
                  key=lambda one: one["opened_at"])


def _esc(text) -> str:
    return render._esc(text)


def _neighbours(entry: Mapping, runs: Iterable[Mapping]) -> str:
    held = sayable(runs)
    place = next((i for i, one in enumerate(held) if one["id"] == entry["id"]),
                 None)
    if place is None:
        return ""
    out = []
    if place > 0:
        out.append('<a href="{}.html">&larr; the run before</a>'.format(
            _esc(held[place - 1]["id"])))
    out.append('<a href="../directory.html">all runs</a>')
    if place + 1 < len(held):
        out.append('<a href="{}.html">the run after &rarr;</a>'.format(
            _esc(held[place + 1]["id"])))
    return '<p class="note">{}</p>'.format(" &middot; ".join(out))


def _stage_table(entry: Mapping) -> str:
    rows = "".join(
        "<tr><td>{}</td><td class=\"n\">{}</td><td>{}</td></tr>".format(
            _esc(label), count, _esc(meaning))
        for (_, label, count), (_, _, meaning) in zip(
            charts.stage_counts(entry),
            list(words.STAGES) + [("other", "", "A stage this page has no "
                                   "words for.")]))
    return ("<table><thead><tr><th>Where a record stopped</th>"
            "<th class=\"n\">Records</th><th>What it means</th></tr></thead>"
            "<tbody>{}</tbody></table>").format(rows)


def _steps(entry: Mapping) -> str:
    """How this run was made, in the words of its venue."""
    return words.source(entry)["steps"].format(
        minutes=entry["window_minutes"], coin=_esc(entry["coin"]),
        opened=_esc(entry["opened_at"][:16].replace("T", " ")),
        taken=entry["taken"], days=entry["history_days"],
        thin=entry["dropped_thin"], large=entry.get("dropped_large", 0),
        fewest=plan.FEWEST_FILLS, usable=entry["usable"],
        read=entry["read_end_to_end"])


def _linked(escaped: str) -> str:
    """Addresses in an already escaped line become links."""
    return re.sub(r"(https?://[^\s<]+)", r'<a href="\1">\1</a>', escaped)


def _said(entry: Mapping, held: Mapping, runs=None, traders=None) -> str:
    """The words that went to each platform, and where they are."""
    previews = voices.all_texts(entry, runs, traders)
    blocks = []
    for platform in links.PLATFORMS:
        record = links.record(held, entry["id"], platform)
        if record.get("text"):
            text, note = record["text"], "as posted"
        elif platform == "devto":
            text, note = previews["devto"][1], "preview, not posted yet"
        else:
            text, note = previews[platform], "preview, not posted yet"
        if platform == "devto" and not record.get("text"):
            text = "# {}\n\n{}".format(previews["devto"][0], text)
        address = record.get("url")
        where = (' &middot; <a href="{}">the post</a>'.format(_esc(address))
                 if address else "")
        blocks.append("<h3>{} <span class=\"note\">({}){}</span></h3>"
                      "<pre>{}</pre>".format(
                          _esc(voices.PLATFORM_NAMES[platform]), note, where,
                          _esc(text)))
    return "".join(blocks)


def _links(entry: Mapping, held: Mapping) -> str:
    found = links.urls(held, entry["id"])
    if not found:
        return ("<p class=\"note\">Nothing has been posted for this run yet; "
                "the links appear here when it is.</p>")
    return "<ul>{}</ul>".format("".join(
        '<li><a href="{}">{}</a></li>'.format(_esc(found[name]),
                                              _esc(voices.PLATFORM_NAMES[name]))
        for name in links.PLATFORMS if name in found))


def page(entry: Mapping, runs: Iterable[Mapping], held: Mapping = None,
         has_charts: bool = False, traders=None) -> str:
    runs = list(runs)
    held = links.empty() if held is None else held
    read, failed, cleared = posts.numbers(entry)
    when = posts.day(entry)
    failed_run = entry["status"] == entries.PIPELINE_FAILED
    if failed_run:
        title = "The instrument failed, not the traders ({})".format(when)
        lede = ("The instrument could only read <b>{}</b> of <b>{}</b> usable "
                "public records. That is a failure of the pipeline, not a "
                "finding about traders, and it is published as one.").format(
                    read, entry["usable"])
        tiles = ""
    else:
        title = "{} ({})".format(charts.headline(entry), when)
        lede = ("Of <b>{}</b> public records read end to end, <b>{}</b> did "
                "not pass the inspection even at zero spread, and <b>{}</b> "
                "passed it. The first is the firm count. The second is a "
                "ceiling, not a result.").format(read, failed, cleared)
        tiles = ('<div class="big"><div><b>{}</b>read end to end</div>'
                 '<div><b>{}</b>did not pass</div>'
                 '<div><b>{}</b>passed, a ceiling</div></div>').format(
                     read, failed, cleared)
    more = ""
    if not failed_run:
        held_lines = [one for one in (voices.volume_line(entry),
                                      voices.total_line(entry, runs),
                                      voices.watch_line(entry, traders)) if one]
        more = "".join("<p>{}</p>".format(_linked(_esc(one)))
                       for one in held_lines)
    figures = ""
    if has_charts and not failed_run:
        folder = "../charts/{}/".format(entry["id"])
        figures = (
            '<img src="{f}stages.png" width="1200" height="675" alt="{a1}">'
            '<img src="{f}trend.png" width="1200" height="675" alt="{a2}">'
        ).format(f=_esc(folder), a1=_esc(charts.alt_stages(entry)),
                 a2=_esc(charts.alt_trend(charts.trend_points(
                     runs, upto=entry))))
    record = json.dumps(entry, indent=1, sort_keys=True)
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<style>{style}{extra}</style></head><body>
{neighbours}
<h1>{title}</h1>
<p class="note">Directory run <code>{run_id}</code>, opened {opened} UTC.
Counts only; nobody is named.</p>

<div class="box"><p class="lede">{lede}</p></div>
{tiles}
{figures}

{more}
<h2>The question</h2>
<p>Anybody can show a good-looking track record. How much of what is publicly
visible could be told apart from luck, if it were put through the same
inspection a submitted record gets? This run asks that of one slice of one
venue, and counts the answers. It says nothing about any single trader.</p>

<h2>How this run was made</h2>
<ol>
{steps}
</ol>
<p>The plan was written before the code, and before any data was fetched for
it: <a href="{repo}/blob/main/{plan_doc}">the
pre-registration</a>.</p>

<h2>What came out</h2>
{stage_table}
<p>"Did not pass" is one number but not one reason. The stages say where each
record stopped.</p>

<h2>The ten lines of the inspection</h2>
{lines}

<h2>What this run does not say</h2>
<ul>
<li><b>It does not say who is good or bad.</b> {not_done}</li>
<li>{zero} {assumptions}
So "did not pass" is the firm count and "passed" is a ceiling.</li>
<li><b>The sample is a slice of activity, not of skill.</b> An address that
trades more often is likelier to appear in ten minutes.</li>
<li><b>One venue, one window.</b> Nothing here says anything about stocks,
forex, or any other week.</li>
<li><b>A small sample.</b> Read the series, not one run.</li>
</ul>

<h2>Check it yourself</h2>
<p>This is the entry exactly as recorded in
<a href="{repo}/blob/main/data/directory/entries.json">entries.json</a>. It
holds counts and nothing finer, and a check refuses to save one that holds an
address.</p>
<pre>{record}</pre>
<p>The charts are drawn from that entry by <code>python -m
analysis.directory.charts</code>. The code, the data and the plan are in
<a href="{repo}">the repository</a>.</p>

<h2>What was said, and where</h2>
<p>One story, four voices. These are the words that went to each platform.</p>
{links}
{said}

<p class="note"><a href="../directory.html">The directory</a>: all runs, how a
run works, and the questions people ask.</p>
</body></html>
""".format(
        title=_esc(title), style=render.STYLE, extra=EXTRA.strip(),
        neighbours=_neighbours(entry, runs), run_id=_esc(entry["id"]),
        opened=_esc(entry["opened_at"][:16].replace("T", " ")), lede=lede,
        tiles=tiles, figures=figures, minutes=entry["window_minutes"],
        steps=_steps(entry), plan_doc=words.source(entry)["plan_doc"],
        zero=words.source(entry)["zero"], repo=posts.REPO, stage_table=(_stage_table(entry)
                                      if not failed_run else ""),
        lines=render._lines(), not_done=_esc(words.source(entry).get("not_done", plan.NOT_DONE)),
        assumptions=_esc(words.source(entry).get("assumptions", plan.ASSUMPTIONS)), record=_esc(record),
        links=_links(entry, held), said=_said(entry, held, runs, traders), more=more)


def write(into: Path, runs: Iterable[Mapping] = None, held: Mapping = None,
          charts_base: Optional[Path] = None, traders=None) -> list:
    """Write `posts/<id>.html` for every run that is said, and copy that run's
    charts beside the site. Returns the paths of the pages."""
    runs = entries.load() if runs is None else list(runs)
    held = links.load() if held is None else held
    given = None if traders is None else list(traders)
    base = charts.CHARTS if charts_base is None else Path(charts_base)
    into = Path(into)
    out = []
    for entry in sayable(runs):
        source = base / entry["id"]
        has = all((source / "{}.png".format(name)).exists()
                  for name in charts.NAMES)
        if has:
            target = into / "charts" / entry["id"]
            target.mkdir(parents=True, exist_ok=True)
            for name in charts.NAMES:
                shutil.copy(source / "{}.png".format(name),
                            target / "{}.png".format(name))
        path = into / "posts" / "{}.html".format(entry["id"])
        path.parent.mkdir(parents=True, exist_ok=True)
        if given is not None:
            watch = given
        else:                        # the list of the venue this run was on
            venue = book.venue_of(entry.get("source"))
            watch = book.load(venue=venue) if venue else []
        path.write_text(page(entry, runs, held, has, watch), encoding="utf-8")
        out.append(path)
    return out
