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


def event_labels(event: Mapping) -> set:
    """The venue's tag words on an event (a market belongs to an event)."""
    found = set()
    for tag in event.get("tags") or []:
        word = tag.get("label") if isinstance(tag, Mapping) else None
        if isinstance(word, str) and word.strip():
            found.add(word.strip().lower())
    return found


def summarize_events(events: Iterable[Mapping]) -> dict:
    events = list(events)
    count = collections.Counter()
    tagged = with_markets = 0
    keys = collections.Counter()
    for e in events:
        keys.update(e.keys())
        got = event_labels(e)
        count.update(got)
        tagged += bool(got)
        with_markets += bool(e.get("markets"))
    return {"events": len(events), "with_tags": tagged,
            "with_markets_inside": with_markets,
            "keys": sorted(keys), "labels": count.most_common(60)}


def by_label(markets: Iterable[Mapping], read_event, max_events: int = 400) -> dict:
    """For the markets the weekly calibration would count, how many carry each
    topic word of their event. `read_event(id)` returns the event. Words and
    counts only: nothing of a market or an event is returned."""
    from analysis.directory import calib
    held = collections.OrderedDict()
    for m in markets:
        if calib.classify(m):
            continue
        ids = [e.get("id") for e in (m.get("events") or [])
               if isinstance(e, Mapping) and e.get("id") is not None]
        held[m.get("id")] = ids[0] if ids else None
    memo, count = {}, collections.Counter()
    untagged = no_event = not_read = 0
    for market_id, event_id in held.items():
        if event_id is None:
            no_event += 1
            continue
        if event_id not in memo:
            if len(memo) >= max_events:
                not_read += 1
                continue
            memo[event_id] = event_labels(read_event(event_id) or {})
        if not memo[event_id]:
            untagged += 1
        count.update(memo[event_id])
    return {"counted_markets": len(held), "events_read": len(memo),
            "without_event": no_event, "not_read": not_read, "event_without_tags": untagged,
            "labels": count.most_common(80)}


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
    print("market keys:", ", ".join(sorted(set().union(*[set(m) for m in rows]))
                                    if rows else []))
    for word, n in out["labels"]:
        print("{:5d}  {}".format(n, word))
    events = []
    for offset in range(0, 600, 100):
        got = fetch.get(GAMMA + "/events", {
            "closed": "true", "order": "id", "ascending": "false",
            "limit": 100, "offset": offset}, tries=3)
        if not isinstance(got, list) or not got:
            break
        events += got
    seen = summarize_events(events)
    print("EVENTS", json.dumps({k: v for k, v in seen.items()
                                if k not in ("labels", "keys")}))
    print("event keys:", ", ".join(seen["keys"]))
    for word, n in seen["labels"]:
        print("{:5d}  {}".format(n, word))
    print("--- the markets the weekly calibration counts, by topic word ---")
    import datetime as dt
    from analysis.directory import calib
    now = dt.datetime.now(dt.timezone.utc)
    sample = []
    for back in (80, 70, 60, 50, 40, 30, 20, 10):
        start = (now - dt.timedelta(days=back)).replace(
            hour=0, minute=0, second=0, microsecond=0)
        sample += calib._read_span(
            lambda url, params: fetch.get(url, params, tries=3), start,
            start + dt.timedelta(days=1), __import__("time").sleep,
            lambda line: None)
    seen = by_label(sample, lambda i: fetch.get(
        "{}/events/{}".format(GAMMA, i), {}, tries=3))
    print(json.dumps({k: v for k, v in seen.items() if k != "labels"}))
    for word, n in seen["labels"]:
        print("{:5d}  {}".format(n, word))
    return 0


if __name__ == "__main__":
    sys.exit(main())
