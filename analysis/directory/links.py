"""Where each run was said: addresses of posts, and nothing else.

`data/directory/posts.json` holds, for each run and each platform, the address
of the post, the id the platform gave it, the exact words that were sent, and
how many times sending has been tried. It is what lets a post link to the
others, what lets the article show what was actually said, and what lets a
failed platform be tried again next week without saying a thing twice.

It cannot hold an address of the other kind: `check` refuses anything shaped
like a wallet, as the entries file does, and refuses a post address that is not
https.
"""
import json
import re
from pathlib import Path
from typing import Mapping

from analysis.directory import entries

ROOT = Path(__file__).resolve().parents[2]
PATH = ROOT / "data" / "directory" / "posts.json"

#: The order a run is said in. Bluesky is last because it cannot be edited:
#: its reply carries the links to the three that came before.
PLATFORMS = ("telegram", "mastodon", "devto", "bluesky")

KEYS = frozenset({"url", "id", "media", "text", "posted_at", "attempts",
                  "linked", "detail"})
HTTPS = re.compile(r"^https://[^\s]+$")


class Refused(ValueError):
    """The store would have held something it must never hold."""


def empty() -> dict:
    return {"version": 1, "runs": {}}


def check(held: Mapping) -> None:
    for run_id, said in (held.get("runs") or {}).items():
        for platform, record in said.items():
            if platform not in PLATFORMS:
                raise Refused("no such platform: {!r}".format(platform))
            extra = set(record) - KEYS
            if extra:
                raise Refused("keys a post may not have: {}".format(
                    sorted(extra)))
            link = record.get("url")
            if link is not None and not HTTPS.match(link):
                raise Refused("a post address must be https: {!r}".format(link))
            for where, value in entries._walk(record, run_id + "/" + platform):
                if isinstance(value, str) and entries.ADDRESS.search(value):
                    raise Refused("something shaped like an address at "
                                  + where)


def load(path: Path = None) -> dict:
    path = PATH if path is None else Path(path)
    if not path.exists():
        return empty()
    held = json.loads(path.read_text(encoding="utf-8"))
    held.setdefault("runs", {})
    return held


def save(held: Mapping, path: Path = None) -> None:
    path = PATH if path is None else Path(path)
    check(held)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(held, indent=1, sort_keys=True,
                               ensure_ascii=False) + "\n", encoding="utf-8")


def record(held: Mapping, run_id: str, platform: str) -> dict:
    return dict(held.get("runs", {}).get(run_id, {}).get(platform, {}))


def put(held: dict, run_id: str, platform: str, one: Mapping) -> None:
    held.setdefault("runs", {}).setdefault(run_id, {})[platform] = dict(one)


def urls(held: Mapping, run_id: str) -> dict:
    """platform -> address of its post, for the ones that exist."""
    said = held.get("runs", {}).get(run_id, {})
    return {platform: said[platform]["url"] for platform in PLATFORMS
            if platform in said and said[platform].get("url")}
