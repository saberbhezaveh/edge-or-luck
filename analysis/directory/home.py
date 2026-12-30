"""The front page, the list of every article, and the menu on every page.

Built from data, like the directory: what the front page says is what the
entries and the studies hold. No address of any existing page changes here;
this only adds `index.html` (the front page), `articles.html`, and a menu line
at the top of the pages that already exist. The record-inspection tool that
used to be the front page is now `inspect.html`.
"""
import html
from pathlib import Path
from typing import Iterable, List, Mapping

from analysis.directory import (bulkstudy, calibstudy, coinflip, entries, logo, posts, render,
                                studies, words)

PLATFORMS = (
    ("Telegram", "https://t.me/qoirot_research"),
    ("Mastodon", "https://mastodon.social/@qarbeq"),
    ("Bluesky", "https://bsky.app/profile/qoirot.bsky.social"),
    ("Dev.to", "https://dev.to/qoirot"),
    ("YouTube", "https://www.youtube.com/@qoirot"),
)

#: Pages that already carry their own menu, and must not get a second one.
_OWN = ("index.html", "articles.html")
_MARK = "<!-- site-menu -->"

_MENU = (("Home", "index.html"), ("Inspect a record", "inspect.html"),
         ("Directory", "directory.html"), ("Forecasts", "forecasts.html"),
         ("Articles", "articles.html"), ("RSS", "forecasts.xml"))



def _esc(text) -> str:
    return html.escape(str(text))


def menu(active: str = "", up: str = "") -> str:
    """The menu line. `up` is the way back to the root ('' or '../')."""
    links = "".join(
        '<a href="{}{}"{}>{}</a>'.format(
            up, target, ' class="on"' if target == active else "", label)
        for label, target in _MENU)
    links += '<a href="https://www.youtube.com/@qoirot">Videos</a>'
    links += '<a href="{}">Code</a>'.format(posts.REPO)
    return ('{mark}<nav class="site"><span class="brand" role="img" aria-label="QOIROT">{logo}</span>'
            '{links}</nav>').format(mark=_MARK, links=links, logo=logo.SVG)


MENU_STYLE = """
nav.site{display:flex;flex-wrap:wrap;gap:.2rem 1.1rem;align-items:center;
margin:-1rem 0 1.2rem;padding:.7rem 0;border-bottom:1px solid #d0d4da;
font:600 .95rem system-ui,-apple-system,sans-serif}
nav.site a{color:#1b1f24;text-decoration:none}
nav.site a:hover,nav.site a.on{color:#1a4f8b}
nav.site a.on{border-bottom:2px solid #1a4f8b}
nav.site .brand{margin-right:.8rem;line-height:0;cursor:default}
nav.site .brand svg{height:1.9rem;width:auto;display:block}
""".strip()


def add_menu(into: Path) -> List[Path]:
    """Put the menu at the top of every generated page that has none. Only
    adds; running it twice changes nothing."""
    done = []
    root = Path(into)
    for path in sorted(root.rglob("*.html")):
        rel = path.relative_to(root)
        if rel.as_posix() in _OWN or "pyodide" in rel.parts:
            continue
        text = path.read_text(encoding="utf-8")
        if _MARK in text or "<body>" not in text:
            continue
        up = "../" * (len(rel.parts) - 1)
        text = text.replace("<style>", "<style>" + MENU_STYLE, 1).replace(
            "<body>", "<body>" + menu(active_for(rel.as_posix()), up), 1)
        path.write_text(text, encoding="utf-8")
        done.append(path)
    return done


FEED_LINK = ('<link rel="alternate" type="application/rss+xml" title="QOIROT: forecasts and studies" '
             'href="https://qoirot.com/forecasts.xml">')


def add_feed_link(into: Path) -> List[Path]:
    """The standard way a reader finds a feed: a <link rel="alternate"> in the <head> of every page."""
    done = []
    root = Path(into)
    for path in sorted(root.rglob("*.html")):
        if "pyodide" in path.relative_to(root).parts:
            continue
        text = path.read_text(encoding="utf-8")
        if "application/rss+xml" in text or "</head>" not in text:
            continue
        path.write_text(text.replace("</head>", FEED_LINK + "</head>", 1), encoding="utf-8")
        done.append(path)
    return done


def active_for(rel: str) -> str:
    if rel in ("inspect.html", "door-one.html"):
        return "inspect.html"
    if rel == "forecasts.html" or rel.startswith(("football", "nfl", "season")):
        return "forecasts.html"
    if rel == "directory.html" or rel.startswith(("traders", "posts/")):
        return "directory.html"
    return ""


# --- what the entries say ------------------------------------------------------


def _said(runs: Iterable[Mapping]) -> List[Mapping]:
    out = [one for one in runs if one["status"] == entries.PUBLISHED]
    return sorted(out, key=lambda one: one["opened_at"], reverse=True)


_LABELS = {"hip3": "Hyperliquid, builder-deployed markets"}


def _name(entry: Mapping) -> str:
    return _LABELS.get(entry["source"]) or words.SOURCES.get(
        entry["source"], {}).get("name", entry["source"])


def _line(entry: Mapping) -> str:
    read = entry["read_end_to_end"]
    passed = (entry.get("verdicts") or {}).get("proven", 0)
    return "{} of {} records read passed.".format(passed, read)


def _day(entry: Mapping) -> str:
    return entry["opened_at"][:10]


def _latest(runs: List[Mapping]) -> List[Mapping]:
    seen, out = set(), []
    for one in _said(runs):
        if one["source"] not in seen:
            seen.add(one["source"])
            out.append(one)
    return sorted(out, key=lambda one: one["opened_at"], reverse=True)


def _n(number: int) -> str:
    return "{:,}".format(number)


def _study_cards() -> str:
    cards = []
    result = studies.load()
    if result is not None:
        f = studies.facts(result)
        cards.append((
            "studies/form4.html", "One-off study",
            "Company insiders' stock trades",
            "{} people had enough completed trades to look at. {} could not "
            "be graded; of the other {}, {} passed.".format(
                f["population"], f["ungraded"], f["graded"], f["passed"])))
    bench = coinflip.load()
    if bench is not None:
        f = coinflip.facts(bench)
        cards.append((
            "studies/coin-flip.html", "One-off check",
            "Can the inspection tell luck from skill?",
            "{} pretend traders. Pure luck passed {}; a real {}-point edge "
            "passed {}.".format(f["total"], f["kinds"]["fair"]["share"],
                                f["edge"], f["kinds"]["skilled"]["share"])))
    big = bulkstudy.latest()
    if big is not None:
        f = bulkstudy.facts(big)
        cards.append((
            bulkstudy.PAGE, "Whole venue",
            "Every Hyperliquid wallet, month by month",
            "{} wallet-months, {} to {}: {} passed. Does passing repeat?"
            .format(_n(f["read"]), f["first"], f["last"], f["share"])))
    cal = calibstudy.load()
    if cal is not None:
        f = calibstudy.facts(cal)
        cards.append((
            calibstudy.PAGE, "Weekly, kept running",
            "Are Polymarket prices fair probabilities?",
            "{} markets since {}: Brier score {} at 1 day before close "
            "(0.25 is always saying 50%).".format(
                _n(f["counted"]), f["from"],
                "{:.3f}".format(f["tables"]["1"]["brier"]))))
    return "".join(
        '<a class="card" href="{}"><span class="tag">{}</span><b>{}</b>'
        '<span>{}</span></a>'.format(_esc(h), _esc(t), _esc(title), _esc(body))
        for h, t, title, body in cards)


def page(runs: Iterable[Mapping]) -> str:
    runs = list(runs)
    latest = "".join(
        '<a class="card" href="posts/{id}.html"><span class="tag">{src} '
        '&middot; {day}</span><b>{line}</b>'
        '<span>Read the full article, with the method and the numbers.</span>'
        '</a>'.format(id=_esc(one["id"]), src=_esc(_name(one)),
                      day=_esc(_day(one)), line=_esc(_line(one)))
        for one in _latest(runs)) or '<p class="note">The first results are on their way.</p>'
    studies_html = _study_cards()
    follow = "".join('<a href="{}">{}</a>'.format(_esc(u), _esc(n))
                     for n, u in PLATFORMS)
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>QOIROT: markets make claims. We test them.</title>
<style>{style}{menu_style}
.hero{{padding:1.2rem 0 .6rem}}
.hero h1{{font-size:clamp(2.1rem,6vw,3.2rem);line-height:1.1;margin:.4rem 0 .8rem;letter-spacing:-.02em}}
.hero h1 em{{font-style:normal;color:var(--link)}}
.hero p{{font-size:1.15rem;color:var(--soft);max-width:42rem}}
.go{{display:flex;gap:.8rem;flex-wrap:wrap;margin:1.4rem 0 .6rem}}
.btn{{display:inline-block;padding:.65rem 1.2rem;border-radius:6px;font-weight:600;text-decoration:none;border:1px solid var(--link);color:#fff;background:var(--link)}}
.btn.ghost{{background:#fff;color:var(--link)}}
.grid{{display:grid;grid-template-columns:repeat(auto-fit,minmax(16rem,1fr));gap:1rem;margin:1rem 0}}
a.card{{display:flex;flex-direction:column;gap:.35rem;padding:.8rem 1rem;border:1px solid var(--line);border-radius:6px;background:#fff;color:var(--ink);text-decoration:none}}
a.card:hover{{border-color:var(--link)}}
a.card b{{font-size:1.05rem}}a.card span{{color:var(--soft);font-size:.95rem}}
a.card .tag{{font-size:.78rem;letter-spacing:.06em;text-transform:uppercase;color:var(--link)}}
.steps{{display:grid;grid-template-columns:repeat(auto-fit,minmax(15rem,1fr));gap:1rem;padding:0;list-style:none;counter-reset:s}}
.steps li{{counter-increment:s;border-left:4px solid var(--soft);background:#fff;padding:.6rem .9rem}}
.steps li:before{{content:counter(s);display:block;font-size:1.6rem;font-weight:700;line-height:1.1}}
.follow{{display:flex;gap:1.2rem;flex-wrap:wrap}}
footer{{margin:2.4rem 0 1rem;padding-top:.8rem;border-top:1px solid var(--line);color:var(--soft);font-size:.9rem}}
</style></head><body>
{menu}
<header class="hero">
<h1>Markets make claims. <em>We test them.</em></h1>
<p>QOIROT is a quantitative research project and content series that uses
statistical simulations and public data to test market anomalies, trader skill,
and economic forecasting models.</p>
<div class="go"><a class="btn" href="directory.html">See the weekly results</a>
<a class="btn ghost" href="inspect.html">Inspect your own record</a></div>
</header>
<main>
<h2>Latest results</h2>
<div class="grid">{latest}</div>

<h2>One-off studies</h2>
<div class="grid">{studies}</div>

<h2>How it works</h2>
<ol class="steps">
<li><b>Take.</b> Public records of real traders, picked by a rule written down
before anything runs.</li>
<li><b>Inspect.</b> Each goes through the same ten-line check, given the
kindest cost it could ask for. A pass is an upper bound.</li>
<li><b>Count.</b> Only counts are kept. The result is published whether or not
it flatters the instrument.</li>
</ol>

<h2>More</h2>
<div class="grid">
<a class="card" href="articles.html"><span class="tag">Archive</span><b>Every article</b><span>Each weekly run and each study, newest first.</span></a>
<a class="card" href="inspect.html"><span class="tag">Tool</span><b>Inspect a record</b><span>Upload your own fills. It runs in your browser and nothing is sent.</span></a>
<a class="card" href="door-one.html"><span class="tag">Tool</span><b>How many trades would it take?</b><span>Six questions, no file.</span></a>
</div>

<h2>Follow</h2>
<p class="follow">{follow}</p>
<footer>Nothing here is investment advice, and nobody is named. The code and
the plans written before it are in <a href="{repo}">the repository</a>.</footer>
</main></body></html>
""".format(style=render.STYLE, menu_style=MENU_STYLE, menu=menu("index.html"),
           latest=latest, studies=studies_html or '<p class="note">None yet.</p>',
           follow=follow, repo=posts.REPO)


def articles_page(runs: Iterable[Mapping]) -> str:
    runs = list(runs)
    rows = "".join(
        '<li><a href="posts/{id}.html">{day} &middot; {src}</a> &mdash; '
        '{line}</li>'.format(id=_esc(one["id"]), day=_esc(_day(one)),
                             src=_esc(_name(one)), line=_esc(_line(one)))
        for one in _said(runs)) or "<li>No article yet.</li>"
    one_offs = ['<li><a href="studies/form4.html">Company insiders\' stock '
                'trades: could they be told apart from luck?</a></li>'
                if studies.load() is not None else "",
                '<li><a href="studies/coin-flip.html">{}</a></li>'.format(
                    _esc(coinflip.TITLE)) if coinflip.load() is not None else "",
                '<li><a href="{}">{}</a></li>'.format(
                    bulkstudy.PAGE, _esc(bulkstudy.TITLE))
                if bulkstudy.load() is not None else "",
                '<li><a href="{}">{}</a></li>'.format(
                    calibstudy.PAGE, _esc(calibstudy.TITLE))
                if calibstudy.load() is not None else ""]
    return """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Articles</title>
<style>{style}{menu_style}</style></head><body>
{menu}
<h1>Articles</h1>
<p class="note">Every weekly run and every study, newest first. Each article has
the method, the numbers and where to check them.</p>

<h2>Studies</h2>
<ul>{one_offs}</ul>

<h2>Weekly runs</h2>
<ul>{rows}</ul>
</body></html>
""".format(style=render.STYLE, menu_style=MENU_STYLE, menu=menu("articles.html"),
           one_offs="".join(one_offs), rows=rows)


def write(into: Path, runs: Iterable[Mapping] = None) -> List[Path]:
    """`index.html`, `articles.html`, then the menu on everything else."""
    runs = list(entries.load() if runs is None else runs)
    into = Path(into)
    into.mkdir(parents=True, exist_ok=True)
    out = []
    for name, text in (("index.html", page(runs)),
                       ("articles.html", articles_page(runs))):
        (into / name).write_text(text, encoding="utf-8")
        out.append(into / name)
    return out + add_menu(into) + add_feed_link(into)
