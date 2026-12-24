"""Which topic labels do Polymarket's closed markets carry, and how often?

    python scripts/probe_topics.py

Reads one page of recently closed markets (the same list the weekly
calibration reads) and prints, for the study by topic: how many markets there
were, in how many the venue gives a `category`, in how many it gives tags
through the market's event, and the venue's own topic labels with how many
markets carry each. It prints labels and counts only: never a question, a
slug, an id, a name or a price. Nothing is stored.

It exists so that the topics of the study are fixed from what the venue
actually labels, before any outcome is compared with any price
(`docs/preregistration-calibration-topics.md`).
"""
import collections
import json
import sys
from pathlib import Path
from typing import Iterable, Mapping

# Run as `python scripts/probe_topics.py`, the folder on the path is `scripts`,
# not the repository: add the repository so that `analysis` can be imported.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

GAMMA = "https://gamma-api.polymarket.com"


def labels(market: Mapping) -> set:
    """The venue's own topic words on a market: its category, and the tags of
    each of its events. Lower case, so that 'Politics' and 'politics' agree."""
    found = set()
    category = market.get("category")
    if isinstance(category, str) and category.strip():
        found.add(category.strip().lower())
    for event in market.get("events") or []:
        if not isinstance(event, Mapping):
            continue
        for tag in event.get("tags") or []:
            word = tag.get("label") if isinstance(tag, Mapping) else None
            if isinstance(word, str) and word.strip():
                found.add(word.strip().lower())
    return found


def summarize(markets: Iterable[Mapping]) -> dict:
    markets = list(markets)
    count = collections.Counter()
    with_category = with_tags = with_any = 0
    for m in markets:
        got = labels(m)
        count.update(got)
        with_category += bool(isinstance(m.get("category"), str)
                              and m["category"].strip())
        with_tags += any(isinstance(e, Mapping) and e.get("tags")
                         for e in (m.get("events") or []))
        with_any += bool(got)
    return {"markets": len(markets), "with_category": with_category,
            "with_event_tags": with_tags, "with_any_label": with_any,
            "labels": count.most_common(60)}


def main() -> int:
    from analysis.pbc import fetch
    rows = []
    for offset in range(0, 600, 100):
        got = fetch.get(GAMMA + "/markets", {
            "closed": "true", "volume_num_min": 10000, "order": "id",
            "ascending": "false", "limit": 100, "offset": offset}, tries=3)
        if not isinstance(got, list) or not got:
            break
        rows += got
    out = summarize(rows)
    print(json.dumps({k: v for k, v in out.items() if k != "labels"}))
    for word, n in out["labels"]:
        print("{:5d}  {}".format(n, word))
    return 0


if __name__ == "__main__":
    sys.exit(main())
