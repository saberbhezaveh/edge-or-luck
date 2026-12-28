"""Fail loudly (a red workflow, which GitHub emails) when a post did not reach a platform after every try.

    python -m analysis.directory.post_health

Looks at the weekly-forecast posts in `data/directory/posts.json`: a post that is on some platform but gave up
(three tries) on another, or that gave up everywhere. A post can be acknowledged, once looked at, by adding its id
to `data/directory/post-health-ignore.txt`.
"""
import sys
from pathlib import Path
from typing import Mapping

from . import links, publish

IGNORE = Path(__file__).resolve().parents[2] / "data" / "directory" / "post-health-ignore.txt"
PREFIXES = ("cpost-", "cresult-", "opost-", "oresult-", "gpost-", "gresult-")
PLATFORMS = ("telegram", "mastodon", "bluesky")


def mine(pid: str) -> bool:
    return pid.startswith(PREFIXES) or "-post-" in pid or "-result-" in pid


def problems(held: Mapping, ignore=()) -> list:
    out = []
    for pid, rec in sorted((held.get("runs") or {}).items()):
        if not mine(pid) or pid in ignore:
            continue
        lost = [p for p in PLATFORMS if not (rec.get(p) or {}).get("id")
                and (rec.get(p) or {}).get("attempts", 0) >= publish.MAX_ATTEMPTS]
        if lost:
            out.append("{}: not on {} after {} tries".format(pid, ", ".join(lost), publish.MAX_ATTEMPTS))
    return out


def ignored(path: Path = IGNORE) -> set:
    if not path.exists():
        return set()
    return {l.strip() for l in path.read_text().splitlines() if l.strip() and not l.startswith("#")}


def main(argv=None) -> int:
    bad = problems(links.load(), ignored())
    if not bad:
        print("every post reached every platform it was tried on")
        return 0
    for line in bad:
        print("PROBLEM " + line)
    return 1


if __name__ == "__main__":
    sys.exit(main())
