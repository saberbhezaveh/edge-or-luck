"""The watch list as pages: one for the list, one for each Trader.

Static, no script, built from `data/directory/traders.json`, which cannot hold
an address (`traders.check`). A page says what a Trader is, its score and what
the score means, and the dates and results of its taken tests -- and nothing
that would pick the wallet out on the venue: no address, no size, no profit.
"""
import html
from pathlib import Path
from typing import Iterable, Mapping

from analysis.directory import plan, posts, profile, render, traders as book


def _esc(text) -> str:
    return html.escape(str(text), quote=True)


def _day(text: str) -> str:
    return str(text)[:10]


SCORE_MEANING = (
    "The score is out of {out}. It is how sure we can be that this Trader's "
    "passing was not luck: the lower end of a 95% range for the share of its "
    "tests that it passed, so a short record cannot outrank a long one. It is "
    "not a measure of profit, and nothing about money is shown here. The "
    "list is not a list of the best traders and nobody should trade on it: "
    "the more Traders are followed, the likelier it is that one passes "
    "several times by luck alone.").format(out=plan.SCORE_OUT_OF)


def _head(title: str, body: str) -> str:
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{title}</title>
<style>{style}</style></head><body>
{body}
<p class="note">Method: <a href="{repo}/blob/main/docs/preregistration-directory.md">the
pre-registration</a>, section "The watch list", committed before the code.
Everything is in <a href="{repo}">the repository</a>.</p>
</body></html>
""".format(title=_esc(title), style=render.STYLE, body=body, repo=posts.REPO)


def _how(one: Mapping) -> str:
    passed, taken = book.tally(one)
    if not taken:
        return "waiting for its first test"
    return "passed {} of {}".format(passed, taken)


MOVE_NOTE = (
    "Percentages are of the price move of each round trip, in the direction "
    "the wallet traded, before any cost: the kindest reading, not an account's "
    "return, and not a dollar figure. Sizes and market counts are bands, and "
    "a hold time is a median, so that no single trade can be read from this "
    "page. Nothing here is advice.")


NEVER_SHOWN = (
    ("The wallet address",
     "Every trade on these venues is public, so an address is enough to look "
     "up everything a wallet has ever done, and to follow, copy or bother "
     "whoever is behind it. The people behind these wallets did not ask to be "
     "on a list, and we do not know who they are. The list is about whether "
     "passing the inspection was luck, and that needs a record, not an owner."),
    ("Dollar amounts, profit or loss in money",
     "Exact sums are a fingerprint: matched against the public ledger they "
     "point to one wallet. Money is also not what the score measures. A record "
     "can pass with small sizes, and a large gain can still be luck. So the "
     "page gives percentages of each price move, before any cost, and a band "
     "for size."),
    ("Exact times, market names and single trades",
     "A single trade with its time and market is as good as an address: it can "
     "be searched for. So the page shows only totals over each week's test, "
     "bands for size and number of markets, and a median hold time."),
    ("What to buy, or whom to copy",
     "Nothing here is advice. The more records are followed, the likelier one "
     "passes several tests by luck alone, so a high score is what the list is "
     "expected to contain whether or not there is skill. It is not a list of "
     "the best traders."),
)


def _never_shown() -> str:
    return ("<h2>What this page does not show, and why</h2>"
            + "".join("<p><b>{}.</b> {}</p>".format(_esc(a), _esc(b))
                      for a, b in NEVER_SHOWN))


def _pct(value: float) -> str:
    return "{:+.1f}%".format(value)


def _profile_cells(p: Mapping) -> str:
    if not p:
        return "<td colspan=\"5\" class=\"note\">not recorded</td>"
    return ("<td class=\"n\">{}</td><td class=\"n\">{:.0f}%</td>"
            "<td class=\"n\">{}</td><td class=\"n\">{}</td><td>{}</td>").format(
                p["trades"], 100.0 * p["wins"] / p["trades"],
                _pct(p["sum_move_pct"]), _esc(profile.hold_words(p["median_hold_h"])),
                _esc(p["size_band"]))


def _curve(points: list) -> str:
    """The running sum of the trades' % moves at the end of each test: a small
    inline picture, no script, no dates beyond the tests' own."""
    if len(points) < 2:
        return ""
    width, height, pad = 520, 140, 14
    low, high = min(0.0, min(points)), max(0.0, max(points))
    span = (high - low) or 1.0
    step = (width - 2 * pad) / (len(points) - 1)
    xy = [(pad + i * step, pad + (high - v) / span * (height - 2 * pad))
          for i, v in enumerate(points)]
    zero = pad + (high - 0.0) / span * (height - 2 * pad)
    line = " ".join("{:.1f},{:.1f}".format(x, y) for x, y in xy)
    return ('<svg viewBox="0 0 {w} {h}" role="img" aria-label="Running sum of '
            'the trades\' percentage moves at the end of each test" '
            'style="max-width:100%;height:auto">'
            '<line x1="{p}" x2="{r}" y1="{z:.1f}" y2="{z:.1f}" stroke="#bbb" '
            'stroke-dasharray="4 3"/>'
            '<polyline points="{line}" fill="none" stroke="#237ae0" '
            'stroke-width="2.5"/></svg>').format(
                w=width, h=height, p=pad, r=width - pad, z=zero, line=line)


def _about(taken: list, found: Mapping) -> str:
    """The lines that say what this Trader trades, from its latest test."""
    latest = next((t["profile"] for t in reversed(taken)
                   if t.get("profile")), found or {})
    if not latest:
        return ""
    return ("<p>What it trades: <b>{cat}</b>. Typical size of a trade: "
            "<b>{size}</b>. Different markets in its latest stretch: "
            "<b>{mk}</b>.</p>").format(cat=_esc(latest["category"]),
                                       size=_esc(latest["size_band"]),
                                       mk=_esc(latest["markets_band"]))


def trader_page(one: Mapping, place, points,
                venue: book.Venue = book.HYPERLIQUID) -> str:
    name = book.label(one, venue)
    found = one.get("found_profile") or {}
    taken = one["tests"]
    head = ("<thead><tr><th>Stretch ended (UTC)</th><th>Result</th>"
            "<th class=\"n\">Round trips</th><th class=\"n\">Win rate</th>"
            "<th class=\"n\">Sum of moves</th><th class=\"n\">Median hold</th>"
            "<th>Typical size</th></tr></thead>")
    rows = ("<tr><td>{}</td><td>found (not scored)</td>{}</tr>".format(
        _esc(_day(one["found_at"])), _profile_cells(found))
        + "".join(
            "<tr><td>{}</td><td>{}</td>{}</tr>".format(
                _esc(_day(test["at"])),
                "passed" if test["passed"] else "did not pass",
                _profile_cells(test.get("profile") or {}))
            for test in taken))
    table = "<table>{}<tbody>{}</tbody></table>".format(head, rows)
    if not taken:
        table += ("<p>No test has been taken yet. A test is taken once there "
                  "is enough new data for the inspection to give an answer; "
                  "until then nothing counts for or against this Trader.</p>")
    running, curve_points = 0.0, []
    for test in taken:
        running += (test.get("profile") or {}).get("sum_move_pct", 0.0)
        curve_points.append(round(running, 1))
    total = profile.combined(
        [t.get("profile") for t in taken])
    totals = ("<p>Over its taken tests: <b>{}</b> round trips, <b>{:.0f}%</b> "
              "of them wins, the moves adding up to <b>{}</b> (before costs)."
              "</p>".format(total["trades"],
                            100.0 * total["wins"] / total["trades"],
                            _pct(total["sum_move_pct"]))) if total else ""
    table = _about(taken, found) + totals + _curve(curve_points) + table + (
        '<p class="note">{}</p>'.format(_esc(MOVE_NOTE)))
    big = ('<div class="big"><div><b>{}</b>score out of {}</div>'
           '<div><b>{}</b>{}</div></div>').format(
               "&ndash;" if points is None else points, plan.SCORE_OUT_OF,
               "&ndash;" if place is None else "#" + str(place),
               "rank" if place is not None else "not ranked yet")
    body = """<p><a href="{back}">&larr; {title}</a></p>
<h1>{name}</h1>
<p class="note">A pseudonym. It stands for one public wallet; the wallet is not
named here or anywhere readable.</p>
{big}
<p>{how}. Found in the run of {found}, where it passed the inspection. Passing
in the run it was drawn in is a discovery, not evidence: it was picked out of a
sample, so it scored nothing then. Everything below is data that did not exist
when it passed.</p>
<h2>Tests</h2>
{table}
<h2>What the score means</h2>
<p>{meaning}</p>
{never}""".format(never=_never_shown(),
        back=_esc(posts.traders_url(venue.stem)), name=_esc(name), big=big,
        how=_esc(_how(one)[0].upper() + _how(one)[1:]),
        found=_esc(_day(one["found_at"])), table=table,
        meaning=_esc(SCORE_MEANING), title=_esc(venue.title))
    return _head("{}: {}".format(name, venue.title.lower()), body)


def list_page(traders: Iterable[Mapping],
              venue: book.Venue = book.HYPERLIQUID) -> str:
    held = book.ranked(traders)
    if not held:
        body_rows = ("<p>Nobody is on the watch list yet. A record joins when it "
                     "passes the inspection in a weekly run, and is then tested "
                     "again every week on data that did not exist when it "
                     "passed.</p>")
    else:
        rows = "".join(
            "<tr><td class=\"n\">{}</td><td><a href=\"{}\">{}</a></td>"
            "<td class=\"n\">{}</td><td>{}</td><td>{}</td></tr>".format(
                "&ndash;" if place is None else place,
                _esc(posts.trader_url(one["n"], venue.stem)),
                _esc(book.label(one, venue)),
                "&ndash;" if points is None else points,
                _esc(_how(one)), _esc(_day(one["found_at"])))
            for place, one, points in held)
        body_rows = ("<table><thead><tr><th class=\"n\">Rank</th><th>Trader</th>"
                     "<th class=\"n\">Score</th><th>Tests</th><th>Found</th>"
                     "</tr></thead><tbody>{}</tbody></table>".format(rows))
    body = """<h1>{title}</h1>
<p class="note">Records that passed the weekly inspection, followed on new
data. Pseudonyms only: no address, no name.</p>
<div class="box"><p><b>In one paragraph.</b> Passing once can be luck. So every
record that passes is tested again each week, on data that did not exist when it
passed, and its score is how sure we can be that passing was not luck. A Trader
that fails stays on the list, with its record. {meaning}</p></div>
{rows}
{never}
<p><a href="{home}">&larr; The directory</a></p>""".format(
        never=_never_shown(),
        meaning=_esc(SCORE_MEANING), rows=body_rows, home=_esc(posts.url()),
        title=_esc(venue.title))
    return _head(venue.title, body)


def write(into: Path, traders: Iterable[Mapping] = None,
          runs: Iterable[Mapping] = None) -> list:
    """The pages of every watch list: `<stem>.html` and `<stem>/<n>.html` for
    each Trader. Given `traders`, only Hyperliquid's list, as it always was."""
    out = []
    if traders is not None:
        return _write_one(Path(into), list(traders), book.HYPERLIQUID)
    said = {one.get("source") for one in (runs or [])}
    for venue in book.VENUES.values():
        held = book.load(venue=venue)
        # Another venue's pages exist once somebody is on its list, or once a
        # run of that venue has been said (its post links to the list, empty or
        # not). A source that is still held, with no run, shows no page.
        if venue.source == "hyperliquid" or held or venue.source in said:
            out += _write_one(Path(into), held, venue)
    return out


def _write_one(into: Path, held: list, venue: book.Venue) -> list:
    out = [into / "{}.html".format(venue.stem)]
    out[0].parent.mkdir(parents=True, exist_ok=True)
    out[0].write_text(list_page(held, venue), encoding="utf-8")
    places = {one["n"]: (place, points) for place, one, points in book.ranked(held)}
    for one in held:
        place, points = places[one["n"]]
        path = into / venue.stem / "{}.html".format(one["n"])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(trader_page(one, place, points, venue), encoding="utf-8")
        out.append(path)
    return out
