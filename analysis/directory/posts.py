"""What every text is checked against, and where the addresses are.

The words themselves are in `voices.py`; this module is the part that does not
change with the platform: the addresses, the counts a text is built from, and
`sane`, the gate in front of every send. A text that fails it is not posted
and the run is still recorded.
"""
import datetime as dt
import os
import re
from typing import Callable, List, Mapping, Tuple

from analysis.directory import entries, words

#: The public page. Overridable, because the address of a deployment is not a
#: property of the code.
DEFAULT_URL = "https://flat-sky-673e.qebraq-general.workers.dev/directory.html"
REPO = "https://github.com/saberbhezaveh/edge-or-luck"
RAW = "https://raw.githubusercontent.com/saberbhezaveh/edge-or-luck/main/"

BLUESKY_LIMIT = 300
MASTODON_LIMIT = 500
TELEGRAM_LIMIT = 4096
DEVTO_LIMIT = 100000

#: Mastodon counts every address as 23 characters, however long it is.
_LINK = re.compile(r"https?://\S+")


def url() -> str:
    """The directory page."""
    return os.environ.get("DIRECTORY_URL", "").strip() or DEFAULT_URL


def site() -> str:
    """The site's root, without a trailing slash."""
    here = url()
    return here[:-len("directory.html")].rstrip("/") if here.endswith(
        "directory.html") else here.rstrip("/")


def traders_url(stem: str = "traders") -> str:
    """The watch list (Hyperliquid's by default; `stem` names another)."""
    return "{}/{}.html".format(site(), stem)


def trader_url(number: int, stem: str = "traders") -> str:
    return "{}/{}/{}.html".format(site(), stem, number)


def article_url(entry: Mapping) -> str:
    return "{}/posts/{}.html".format(site(), entry["id"])


def image_url(entry: Mapping, name: str) -> str:
    """Where a chart can be fetched from by a platform that wants an address
    rather than a file: the repository itself, so it does not depend on the
    site having been put up first."""
    return "{}data/directory/charts/{}/{}.png".format(RAW, entry["id"], name)


def mastodon_length(text: str) -> int:
    return len(_LINK.sub("x" * 23, text))


def day(entry: Mapping) -> str:
    return dt.datetime.fromisoformat(entry["opened_at"]).strftime("%-d %B %Y")


def numbers(entry: Mapping) -> Tuple[int, int, int]:
    """(read, did not clear, cleared at zero spread)."""
    verdicts = entry.get("verdicts") or {}
    return (entry["read_end_to_end"], verdicts.get("not_proven", 0),
            verdicts.get("proven", 0))


def sane(entry: Mapping, text: str, limit: int,
         length: Callable = len) -> List[str]:
    """Everything that should stop a send. Empty means it may go."""
    wrong = []
    try:
        entries.check(entry)
    except entries.Refused as refused:
        wrong.append("the entry fails its own check: {}".format(refused))
    if entry.get("status") not in (entries.PUBLISHED, entries.PIPELINE_FAILED):
        wrong.append("a run with status {!r} is not posted".format(
            entry.get("status")))
    read, failed, cleared = numbers(entry)
    if entry.get("status") == entries.PUBLISHED and failed + cleared != read:
        wrong.append("{} + {} is not {}".format(failed, cleared, read))
    if min(read, failed, cleared) < 0:
        wrong.append("a count is negative")
    if entries.ADDRESS.search(text):
        wrong.append("the text contains something shaped like an address")
    if (entry.get("status") == entries.PUBLISHED
            and words.source(entry)["name"] not in text):
        wrong.append("the text does not say where the data comes from")
    if length(text) > limit:
        wrong.append("the text is {} characters and the limit is {}".format(
            length(text), limit))
    return wrong
