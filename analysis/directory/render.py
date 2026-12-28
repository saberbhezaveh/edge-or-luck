"""The directory page: static, no script, no request, built from the entries.

`write(into)` is called by `web/build.py`, so the page is rebuilt every time
the site is, and what it says is exactly what `data/directory/entries.json`
holds -- which cannot hold an address (`entries.check`).

The page is meant to be read by someone who has never seen the project. So it
says what a run is, what each line of the inspection looks at, where a record
can stop, what the numbers do and do not claim, and how to check all of it.
The names of the lines come from `engine.sheet.NAMES`, so they cannot drift
from the sheet; the plain-language gloss beside each is written here, and a
test fails if a line is added without one.
"""
import datetime as dt
import html
from pathlib import Path
from typing import Iterable, Mapping

from analysis.directory import entries, plan, posts, words
from engine import sheet as sheet_module

SAYS = {
    entries.PUBLISHED: "published",
    entries.PIPELINE_FAILED: "the instrument could not read most of them",
    entries.TOO_FEW: "too few usable records; nothing posted",
    entries.NOT_RUN: "the window was not run",
    entries.HELD: "recorded, not shown yet",
}

#: Plain words for each line of the inspection. The NAME is the sheet's own.
LINES = (
    ("G1", "gate", "Is it a record at all? Real fills made by a broker or a "
     "venue, not a backtest. Public on-chain fills are real by construction."),
    ("G2", "gate", "Is the result bigger than luck alone produces? If you try "
     "many versions of an idea, the best of them looks good by chance; this "
     "is the size a result has to beat before it is worth discussing."),
    ("G3", "gate", "Does the result hold on both sides? A real effect helps "
     "long and short trades alike. One that helps only one side is usually "
     "just the market's direction wearing a label."),
    ("C1", "check", "Were costs modelled and charged -- fees, funding and "
     "the spread?"),
    ("C2", "check", "After those costs, is the average trade still positive?"),
    ("C3", "check", "Is it better than simply holding the market? A result "
     "can be real and still not worth the effort."),
    ("C4", "check", "Are the trades counted fairly? Trades in one name, or on "
     "one day, move together, and counting them as independent overstates "
     "how much evidence there is."),
    ("C5", "check", "Is it carried by one name? One lucky symbol is not a "
     "strategy."),
    ("A1", "note", "Is the sample big enough to settle an effect of this "
     "size? A short record may be real and still prove nothing."),
    ("A2", "note", "The number of versions tried is self-reported, because "
     "nothing in a record can say how many ideas were thrown away first."),
)

STAGES = words.STAGES

STYLE = """
:root{--ink:#1b1f24;--soft:#4a5360;--line:#d0d4da;--bg:#fafafa;--bad:#8a3b2e;
--good:#2f6b4f;--none:#aeb4bd;--link:#1a4f8b}
*{box-sizing:border-box}
body{font:16px/1.6 system-ui,-apple-system,sans-serif;max-width:60rem;
margin:2rem auto;padding:0 1rem;color:var(--ink);background:var(--bg)}
h1{font-size:1.9rem;margin:.2rem 0}h2{font-size:1.25rem;margin:2.4rem 0 .6rem;
border-bottom:1px solid var(--line);padding-bottom:.3rem}
h3{font-size:1.02rem;margin:1.2rem 0 .3rem}
p{margin:.6rem 0}.note{color:var(--soft);font-size:.92rem}
table{border-collapse:collapse;width:100%;margin:1rem 0;font-size:.95rem}
th,td{border-bottom:1px solid var(--line);padding:.45rem .5rem;text-align:left;
vertical-align:top}
td.n,th.n{text-align:right;font-variant-numeric:tabular-nums}
td:first-child{white-space:nowrap}
details{margin:.4rem 0 .9rem}summary{cursor:pointer}
a{color:var(--link)}
.big{display:flex;gap:1rem;flex-wrap:wrap;margin:1rem 0}
.big div{flex:1 1 11rem;border:1px solid var(--line);border-radius:6px;
padding:.7rem .9rem;background:#fff}
.big b{display:block;font-size:2rem;line-height:1.1;font-variant-numeric:tabular-nums}
.box{border-left:4px solid var(--soft);background:#fff;padding:.6rem .9rem;
margin:1rem 0}
svg{max-width:100%;height:auto}
dt{font-weight:600;margin-top:.8rem}dd{margin:.15rem 0 0 0}
""".strip()


def _date(text: str) -> str:
    return dt.datetime.fromisoformat(text).strftime("%-d %B %Y")


def _esc(text) -> str:
    return html.escape(str(text))


def _row(entry: Mapping) -> str:
    verdicts = entry.get("verdicts") or {}
    day = _esc(entry["opened_at"][:10])
    if entry["status"] in (entries.PUBLISHED, entries.PIPELINE_FAILED):
        # The article for this run: the long, checkable version.
        day = '<a href="posts/{}.html">{}</a>'.format(_esc(entry["id"]), day)
    cells = [day, _esc(entry["source"]),
             _esc(SAYS.get(entry["status"], entry["status"]))]
    numbers = [entry["taken"], entry["usable"], entry["read_end_to_end"],
               verdicts.get("not_proven", 0), verdicts.get("proven", 0)]
    out = "".join("<td>{}</td>".format(one) for one in cells)
    out += "".join('<td class="n">{}</td>'.format(one) for one in numbers)
    return "<tr>{}</tr>".format(out)


def _detail(entry: Mapping) -> str:
    stages = entry.get("stages") or {}
    known = {key: label for key, label, _ in STAGES}
    lines = "".join(
        "<li>{}: {}</li>".format(_esc(known.get(name, str(name).replace("_", " "))),
                                 count)
        for name, count in sorted(stages.items(), key=lambda one: str(one[0]))
    ) or "<li>none were read</li>"
    said = "".join('<li class="note">{}</li>'.format(_esc(one))
                   for one in entry.get("said") or ())
    sample = ("<p class=\"note\">{taken} distinct {who} were taken from a "
              "{minutes}-minute window opening at {opened} UTC. {thin} had "
              "fewer than {fewest} fills and were set aside, leaving {usable}; "
              "{read} of those were read end to end. History asked for: {days} "
              "days. Spread assumed: {spread}. Versions assumed: {variants}."
              "</p>").format(
                  taken=entry["taken"], minutes=entry["window_minutes"],
                  opened=_esc(entry["opened_at"][:16].replace("T", " ")),
                  thin=entry["dropped_thin"], fewest=plan.FEWEST_FILLS,
                  who="wallets" if entry["source"] == "polymarket" else "addresses",
                  usable=entry["usable"], read=entry["read_end_to_end"],
                  days=entry["history_days"], spread=entry["spread"],
                  variants=entry["variants"])
    return ("<details><summary>{} &middot; the sample, and where each record "
            "stopped</summary>{}<ul>{}{}</ul></details>").format(
                _esc(_date(entry["opened_at"])), sample, lines, said)


def _latest(runs) -> str:
    said = [one for one in runs if one["status"] in
            (entries.PUBLISHED, entries.PIPELINE_FAILED)]
    if not said:
        return ("<p>No run has been recorded yet. The first is due {}. Until "
                "then this page holds only the method and the first look "
                "below.</p>").format(_esc(plan.CADENCE))
    last = said[0]
    verdicts = last.get("verdicts") or {}
    boxes = [("Read end to end", last["read_end_to_end"]),
             ("Did not pass", verdicts.get("not_proven", 0)),
             ("Passed (upper bound)", verdicts.get("proven", 0))]
    tiles = "".join("<div><b>{}</b>{}</div>".format(n, _esc(label))
                    for label, n in boxes)
    if last["status"] == entries.PIPELINE_FAILED:
        lead = ("<p><b>This run is a failure of the instrument, not a finding "
                "about traders.</b> It could read only {} of {} usable "
                "records.</p>").format(last["read_end_to_end"], last["usable"])
    else:
        lead = ("<p>On {}, {} public records on " + _esc(words.SOURCES.get(last["source"], {}).get("name", last["source"]))
                + " were read end to end. {} did not "
                "pass the inspection even at zero spread, the kindest "
                "possible pricing. {} passed it, which is only an upper bound: "
                "passing at zero spread does not show a record passes at the "
                "spread it really paid.</p>").format(
                    _esc(_date(last["opened_at"])), last["read_end_to_end"],
                    verdicts.get("not_proven", 0), verdicts.get("proven", 0))
    return lead + '<div class="big">{}</div>'.format(tiles)


def _chart(runs) -> str:
    """One bar per run, oldest first: did not pass, passed, not read. SVG, no
    script. Share of the usable records."""
    drawn = [one for one in reversed(runs) if one["usable"] > 0][-26:]
    if not drawn:
        return ""
    width, left, bar, gap, top = 640, 120, 18, 8, 8
    height = top + len(drawn) * (bar + gap) + 28
    inner = width - left - 12
    out = ['<svg viewBox="0 0 {} {}" role="img" aria-labelledby="ct">'.format(
        width, height),
        '<title id="ct">For each run, the share of usable records that did '
        'not pass, passed, or could not be read</title>']
    for number, one in enumerate(drawn):
        y = top + number * (bar + gap)
        usable = one["usable"]
        failed = (one.get("verdicts") or {}).get("not_proven", 0)
        passed = (one.get("verdicts") or {}).get("proven", 0)
        unread = usable - one["read_end_to_end"]
        out.append('<text x="0" y="{}" font-size="12" fill="#4a5360">{}</text>'
                   .format(y + 13, _esc(one["opened_at"][:10])))
        x = left
        for count, colour, label in ((failed, "#8a3b2e", "did not pass"),
                                     (passed, "#2f6b4f", "passed"),
                                     (unread, "#aeb4bd", "not read")):
            w = inner * count / usable
            if w > 0:
                out.append('<rect x="{:.1f}" y="{}" width="{:.1f}" height="{}">'
                           '<title>{} {}</title></rect>'.format(
                               x, y, w, bar, count, label).replace(
                                   "<rect ", '<rect fill="{}" '.format(colour), 1))
                x += w
    y = top + len(drawn) * (bar + gap) + 12
    legend = (("#8a3b2e", "did not pass"), ("#2f6b4f", "passed"),
              ("#aeb4bd", "not read"))
    for number, (colour, label) in enumerate(legend):
        out.append('<rect x="{}" y="{}" width="10" height="10" fill="{}"/>'
                   '<text x="{}" y="{}" font-size="12" fill="#4a5360">{}</text>'
                   .format(left + number * 130, y, colour,
                           left + number * 130 + 14, y + 9, label))
    out.append("</svg>")
    return "".join(out)


def _lines() -> str:
    rows = "".join(
        "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td></tr>".format(
            code, kind, _esc(sheet_module.NAMES[code]), _esc(gloss))
        for code, kind, gloss in LINES)
    return ("<table><thead><tr><th>Line</th><th>Kind</th><th>Name on the "
            "sheet</th><th>In plain words</th></tr></thead><tbody>{}</tbody>"
            "</table>").format(rows)


def _stages() -> str:
    return "<dl>{}</dl>".format("".join(
        "<dt>{}</dt><dd>{}</dd>".format(_esc(label), _esc(says))
        for _, label, says in STAGES))


def _second(runs) -> str:
    """A short section on the second venue, once it has a run on show."""
    if not any(one["source"] == "polymarket" for one in runs):
        return ""
    return ("<h2>A second venue: Polymarket</h2>\n<p>The same inspection, on a "
            "prediction market. Ten minutes of the venue's public trade feed "
            "give the first 25 distinct wallets; each one's public trades are "
            "read from 180 days before the window, never from before 1 "
            "October 2026, with how each market resolved. A wallet with fewer "
            "than {} trades is set aside, and so is one with too many to read "
            "in a run; both are about size. The trading fee is taken as zero. "
            "Display names, pictures and biographies are discarded the moment "
            "they arrive. The plan was written before the code: <a "
            "href=\"{}/blob/main/docs/preregistration-directory-polymarket.md\">"
            "the Polymarket pre-registration</a>. It runs on Wednesdays.</p>\n"
            ).format(plan.FEWEST_FILLS, posts.REPO)


def _other_lists() -> str:
    """Links to the watch lists of other venues, once they have anybody on
    them. A venue that is still held has nobody, so nothing here names it."""
    from analysis.directory import traders as book
    found = [one for one in book.VENUES.values()
             if one.source != "hyperliquid" and book.load(venue=one)]
    if not found:
        return ""
    return " Also: {}.".format(", ".join(
        '<a href="{}.html">{}</a>'.format(one.stem, _esc(one.title.split(": ")[1]))
        for one in found))


def page(runs: Iterable[Mapping]) -> str:
    # A held run is kept in the data and shown nowhere until it is let go.
    runs = [one for one in runs if one["status"] != entries.HELD]
    runs = sorted(runs, key=lambda one: one["opened_at"], reverse=True)
    if runs:
        table = ("<table><thead><tr><th>Date (UTC)</th><th>Source</th>"
                 "<th>Status</th><th class=\"n\">Taken</th>"
                 "<th class=\"n\">Usable</th><th class=\"n\">Read</th>"
                 "<th class=\"n\">Did not pass</th><th class=\"n\">Passed</th>"
                 "</tr></thead><tbody>{}</tbody></table>").format(
                     "".join(_row(one) for one in runs))
        details = "".join(_detail(one) for one in runs)
    else:
        table = "<p>No run has been recorded yet.</p>"
        details = ""
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Directory: how much of what is public can be told from luck</title>
<style>{style}</style></head><body>
<h1>Directory</h1>
<p class="note">A weekly measurement of public trading records, under stated
assumptions. It names nobody.</p>

<div class="box"><p><b>In one paragraph.</b> Anybody can show a good-looking
track record. The question is how much of one could be told apart from luck.
Every week this page takes the public records of real traders on one venue,
puts them through the same inspection a submitted record gets, and counts how
many pass. It never says who. It says how many, under assumptions it states
openly, and it publishes the count even when the count is embarrassing for the
instrument itself.</p></div>

<p><a href="traders.html">The watch list</a>: records that passed, followed
every week on new data, under pseudonyms.{other_lists}</p>

<h2>The latest run</h2>
{latest}
{chart}

<h2>The first look, October 2026</h2>
<p>Before there was a weekly run there was one look. Twenty-five public
wallets were chosen by a rule written down beforehand, and 180 days of each
were put through the pipeline. The instrument read all 25 end to end, and
<b>none of the 25 passed</b>. Along the way it found what it got wrong:
funding payments were cut off at 500 and nothing said so, fills came back
truncated, and a third of all fills were maker rebates that the engine had been
set to refuse. Those were fixed and are described in
<a href="{repo}/blob/main/docs/real-record-result.md">the write-up</a>. That
look names nobody either.</p>

<h2>All runs</h2>
{table}
{details}

<h2>How a run works</h2>
<ol>
<li><b>Listen.</b> For {minutes} minutes the run listens to the public stream
of {coin} trades on the venue. The window opens when the run starts and is
recorded to the second.</li>
<li><b>Take.</b> The first {taken} distinct addresses to appear, in order of
appearance. There is no leaderboard: a leaderboard picks winners, which is a
fine way to test the happy path and a bad way to find what breaks.</li>
<li><b>Fetch.</b> For each, {days} days of fills and funding payments, both of
which the venue publishes without any login.</li>
<li><b>Set aside.</b> An address with fewer than {fewest} fills is not a
record. This is about size, never about profit, and the number set aside is
shown.</li>
<li><b>Inspect.</b> Each remaining record goes through the same ten lines a
submitted record gets, below.</li>
<li><b>Count.</b> Only counts are kept. The records themselves live in
memory and a temporary folder for the length of the run, and are then thrown
away.</li>
<li><b>Publish.</b> A run with fewer than {few} usable records is not
published. A run in which the instrument could not read at least half of
them is published as a failure of the instrument, not as a finding.</li>
</ol>

<h2>What the inspection looks at</h2>
<p>Ten lines: three gates, five checks and two notes. A record passes only if
every gate and every check clears. The notes never decide a verdict; they say
what a reader should know.</p>
{lines}

<h2>Where a record can stop</h2>
<p>The count of "did not pass" is a single number, but it is not a single
reason. The stages say where each record stopped, so that nobody mistakes the
count for one question about luck.</p>
{stages}

<h2>What this does and does not say</h2>
<ul>
<li><b>It does not say who is good or bad.</b> {not_done}</li>
<li><b>The spread is taken as zero.</b> {assumptions}</li>
<li><b>"Did not pass" is the firm count; "passed" is a ceiling.</b> A record
that fails at zero spread would fail at any spread. A record that passes has
not been shown to pass at the spread it paid.</li>
<li><b>The sample is a slice of activity, not of skill.</b> An address that
trades more often is likelier to appear in ten minutes. That selects for
activity, not for profit, and removing it would need a census nobody can
take. It is declared rather than hidden.</li>
<li><b>It is one venue.</b> Nothing here says anything about stocks, forex
or any other venue.</li>
<li><b>It is a small sample.</b> Twenty-five addresses, fewer after the filter.
A single week moves a lot; read the series, not one row.</li>
</ul>

{second}<h2>Questions</h2>
<dl>
<dt>Why is the spread zero?</dt>
<dd>Nobody can be asked what spread they crossed, and the model will not
invent one. Zero makes a record look as good as it can look, so a record that
fails anyway fails under the kindest pricing.</dd>
<dt>Why no names or addresses?</dt>
<dd>These are strangers' records. Reading public data to test software is
ordinary; writing down what a sheet thinks of an identified person is not. The
data file cannot hold an address: a check refuses to save one.</dd>
<dt>Why are so many addresses set aside?</dt>
<dd>Most wallets that trade in a ten-minute window have only a handful of
fills in 180 days. That is not a record, and a sheet on it would say so.</dd>
<dt>What if the instrument cannot read the records?</dt>
<dd>Then the run says so in its first line and counts as a failure of the
instrument. The earlier look found real defects that way, and they were
fixed and written up.</dd>
<dt>Can I check any of this?</dt>
<dd>Yes. The method was written before any code or data existed, and the
dates in the repository's history are the evidence. The page, the data and
the code that produces them are all public.</dd>
<dt>Why weekly?</dt>
<dd>{cadence}. A series with dates is harder to bend than a number measured
once.</dd>
</dl>

<p class="note">Method: <a href="{repo}/blob/main/docs/preregistration-directory.md">the
pre-registration</a>, committed before the code. Data:
<a href="{repo}/blob/main/data/directory/entries.json">entries.json</a>.
Everything is in <a href="{repo}">the repository</a>.</p>
</body></html>
""".format(style=STYLE, latest=_latest(runs), chart=_chart(runs), table=table,
           other_lists=_other_lists(),
           details=details, second=_second(runs), lines=_lines(), stages=_stages(), repo=posts.REPO,
           minutes=plan.WINDOW_MINUTES, coin=_esc(plan.COIN),
           taken=plan.ADDRESSES_TAKEN, days=plan.HISTORY_DAYS,
           fewest=plan.FEWEST_FILLS, few=plan.FEWEST_USABLE_TO_PUBLISH,
           not_done=_esc(plan.NOT_DONE), assumptions=_esc(plan.ASSUMPTIONS),
           cadence=_esc(plan.CADENCE[0].upper() + plan.CADENCE[1:]))


def write(into: Path, runs: Iterable[Mapping] = None, held: Mapping = None,
          charts_base: Path = None, traders: Iterable[Mapping] = None) -> Path:
    """Write `directory.html`, one article per run that is said, and the watch
    list with a page for each Trader, into a folder. Returns the path of the
    directory page."""
    from analysis.directory import (article, feed, bulkstudy, calibstudy, claims_live, gasoline_live, oil_live, weekly, weekly_series, football_live, forecasts_hub, home, nfl_live, season_live,
                                    series, seriestopics, studies, visibility, watch)

    runs = list(entries.load() if runs is None else runs)
    target = Path(into) / "directory.html"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(page(runs), encoding="utf-8")
    article.write(into, runs, held, charts_base, traders)
    studies.write(into, held)
    bulkstudy.write(into, held)
    calibstudy.write(into, held)
    for k in range(series.rounds()):            # one page per round of a series
        with series.R.use(k):
            series.write(into, held)
            seriestopics.write(into, held)
    watch.write(into, traders, runs)
    if visibility.SPORTS_PUBLIC:                # made and kept either way; shown only if public
        football_live.write(into, held)
        season_live.write(into, held)
        nfl_live.write(into, held)
    claims_live.write(into, held)
    oil_live.write(into, held)
    gasoline_live.write(into, held)
    for spec in weekly_series.SERIES.values():
        weekly.write(spec, into, held)
    forecasts_hub.write(into, held)
    feed.write(into, held)
    home.write(into, runs)
    return target
