"""The Forecasts page: every field we forecast, what is open and what is not yet.

Only the fields in `docs/preregistration-forecasts.md`. A field that is not built
says so; nothing is shown as live that is not.
"""
from __future__ import annotations

import html
from pathlib import Path

from . import claims_live, football_live as FL, gasoline_live, oil_live, weekly, weekly_series, visibility

HUB = "forecasts.html"
REPO = "https://github.com/saberbhezaveh/edge-or-luck"

#: (name, what it is, status, link or None). Status "open" or "planned".
FIELDS = (
    ("Football, European leagues", "Match forecasts before kick-off, scored when the match is played.",
     "open", FL.INDEX),
    ("Football, season forecasts", "Who finishes first, in the top four, in the bottom three.",
     "open", "seasons.html"),
    ("NFL", "Game forecasts before kick-off, scored against simple baselines and the betting line.",
     "open", "nfl.html"),
    ("Other sports", "NBA, tennis.", "planned", None),
    ("Other official statistics", "Monthly prices and unemployment were tested and did not pass; others may follow. Never security or crypto prices.",
     "planned", None),
)


SPORTS = ("Football, European leagues", "Football, season forecasts", "NFL", "Other sports")

#: (title, page) of the one-off studies, shown while no forecast of these fields is live.
STUDIES = (("How far did the final polls miss? US races, 2000-2022", "studies/polls-miss.html"),
           ("Can a simple model forecast the direction of US inflation and unemployment?",
            "studies/econ-direction.html"),
           ("Can a simple model tell if US gas storage will beat its usual change?",
            "studies/gas-storage.html"))


def page(kept: list) -> str:
    from . import render
    e = html.escape
    rows = []
    for name, what, page_link, kept_ in (
            ("Jobless claims, weekly", "Will US initial jobless claims be higher than the week before? Every week, from the Department of Labor.",
             "claims.html", claims_live.load()),
            ("Crude oil stocks, weekly", "Will US commercial crude oil stocks be higher than the week before? Barrels, not a price; every week, from EIA.",
             "oil.html", oil_live.load()),
            ("Gasoline stocks, weekly", "Will US total gasoline stocks be higher than the week before? Barrels, not a price; every week, from EIA.",
             "gasoline.html", gasoline_live.load())):
        if kept_:
            rows.append("<tr><td><strong>{}</strong><br><span class=\"note\">{}</span></td>"
                        "<td><a href=\"{}\">Open</a></td></tr>".format(e(name), e(what), page_link))
    for S in weekly_series.SERIES.values():                 # the series run by the shared engine
        if weekly.load(S):
            rows.append("<tr><td><strong>{}, weekly</strong><br><span class=\"note\">{}</span></td>"
                        "<td><a href=\"{}\">Open</a></td></tr>".format(e(S.name), e(S.hub_text), S.index))
    for name, what, status, link in FIELDS:
        if name in SPORTS and not visibility.SPORTS_PUBLIC:
            continue
        if status == "open" and link == "seasons.html":
            state = '<a href="seasons.html">Open</a><br><span class="note">One a week, on Saturdays.</span>'
        elif status == "open" and link == "nfl.html":
            state = '<a href="nfl.html">Open</a>'
        elif status == "open" and link:
            leagues = " · ".join('<a href="{}">{}</a>'.format(FL.league_file(lg), e(n))
                                 for lg, n in FL.LEAGUE_NAMES.items())
            state = '<a href="{}">Open</a><br><span class="note">{}</span>'.format(link, leagues)
        elif name == "Other official statistics":
            state = "Not live"
        else:
            state = "Not started"
        rows.append("<tr><td><strong>{}</strong><br><span class=\"note\">{}</span></td>"
                    "<td>{}</td></tr>".format(e(name), e(what), state))
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Forecasts: skill or luck?</title>
<link rel="alternate" type="application/rss+xml" title="QOIROT: forecasts and studies" href="forecasts.xml">
<style>{style}</style></head><body>
<h1>Forecasts: skill or luck?</h1>
<p>We forecast before the event, keep every forecast as it was, and score it afterwards, against simple baselines.</p>
<table><thead><tr><th>Field</th><th>State</th></tr></thead><tbody>{rows}</tbody></table>
{studies}<p><a href="forecasts.xml">RSS feed</a>: every forecast, result and study, in a reader of your choice.</p>
<p>The rules, written before any result: <a href="{repo}/blob/main/docs/preregistration-forecasts.md">pre-registration</a>. Statistical forecasts, not advice.</p>
</body></html>
""".format(style=render.STYLE, rows="".join(rows), repo=REPO,
           studies="<h2>Studies so far</h2><ul>{}</ul>".format("".join(
               '<li><a href="{}">{}</a></li>'.format(a, e(t)) for t, a in STUDIES)))


def write(into, held=None) -> list:
    into = Path(into)
    path = into / HUB
    path.write_text(page(FL.load()), encoding="utf-8")
    return [path]
