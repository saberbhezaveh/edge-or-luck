"""The feed: `forecasts.xml`, an RSS 2.0 file of every forecast, result and study that was said, newest first.

It is built from what was really said (data/directory/posts.json), so it can never hold anything the posts did not.
Only the Forecasts section goes in: the weekly forecasts and their results, and the studies. Sports, watch lists
and the like do not. No account anywhere; a reader subscribes with the address."""
import datetime as dt
import html
import re
from email.utils import format_datetime
from pathlib import Path
from typing import Iterable, List, Mapping, Optional

from . import links

SITE = "https://qoirot.com/"
FILE = "forecasts.xml"
HUB = "forecasts.html"
#: What goes in: the run ids of the weekly forecasts (and results) and the studies.
PREFIXES = ("cpost-", "cresult-", "opost-", "oresult-", "gpost-", "gresult-", "diesel-post-", "diesel-result-",
            "continued-post-", "continued-result-", "study-")
MOST = 100
ADDRESS = re.compile(r"https://qoirot\.com/\S+?\.html")


def items(held: Mapping) -> List[Mapping]:
    """[{id, title, link, when, text}] newest first, from the posts that were said."""
    out = []
    for run_id, platforms in (held.get("runs") or {}).items():
        if not run_id.startswith(PREFIXES):
            continue
        said = [p for p in platforms.values() if p.get("id") and p.get("posted_at") and p.get("text")]
        if not said:
            continue
        first = min(said, key=lambda p: p["posted_at"])
        text = (platforms.get("telegram") or {}).get("text") or first["text"]
        found = ADDRESS.search(text)
        if not found:
            continue
        lines = [l for l in text.splitlines() if found.group(0) not in l]
        out.append({"id": run_id, "title": text.splitlines()[0].strip(), "link": found.group(0),
                    "when": dt.datetime.fromisoformat(first["posted_at"]), "text": "\n".join(lines).strip()})
    return sorted(out, key=lambda i: i["when"], reverse=True)[:MOST]


def xml(held: Mapping) -> str:
    e = html.escape
    rows = items(held)
    built = rows[0]["when"] if rows else dt.datetime(2026, 12, 28, tzinfo=dt.timezone.utc)
    body = "".join(
        "<item><title>{t}</title><link>{l}</link><guid isPermaLink=\"false\">{g}</guid><pubDate>{d}</pubDate>"
        "<description>{x}</description></item>\n".format(
            t=e(i["title"]), l=e(i["link"]), g=e(i["id"]), d=format_datetime(i["when"]), x=e(i["text"]))
        for i in rows)
    return ("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n"
            "<rss version=\"2.0\" xmlns:atom=\"http://www.w3.org/2005/Atom\"><channel>\n"
            "<title>QOIROT: forecasts and studies</title><link>{site}{hub}</link>\n"
            "<atom:link href=\"{site}{file}\" rel=\"self\" type=\"application/rss+xml\"/>\n"
            "<description>Forecasts made before the event, kept as made, scored afterwards, and the studies behind "
            "them. Skill or luck? Statistical forecasts, not advice.</description>\n"
            "<language>en</language><lastBuildDate>{built}</lastBuildDate>\n{body}</channel></rss>\n"
            ).format(site=SITE, hub=HUB, file=FILE, built=format_datetime(built), body=body)


def write(into, held: Optional[Mapping] = None) -> Path:
    held = links.load() if held is None else held
    target = Path(into) / FILE
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(xml(held), encoding="utf-8")
    return target
