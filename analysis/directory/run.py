"""One scheduled run: listen, fetch, read, count, record.

    python -m analysis.directory.run            # a dry run: nothing is posted
    DIRECTORY_POST=live python -m analysis.directory.run

The work that is not new is not redone here. Collecting the window and asking
for each address's fills and funding is `analysis/real_record/fetch.py`, and
reading one record through the pipeline is `analysis/real_record/study.py`;
this module runs them in order on a temporary folder, keeps **counts**, and
throws the folder away. Raw records never reach the repository, and an
address never reaches an entry (`entries.check` refuses it).

Every transport is injectable, so that everything but the network is tested.
"""
import datetime as dt
import json
import os
import sys
import tempfile
import time
import statistics
from collections import Counter
from pathlib import Path
from typing import Callable, Mapping, Optional

from analysis.directory import entries, plan, traders
from analysis.real_record import fetch, study


def _clean(line: str) -> str:
    """A note from the fetcher, with anything address-shaped taken out."""
    return entries.ADDRESS.sub("<address>", str(line))[:200]


def aggregate(told, taken: int, dropped_thin: int) -> Mapping:
    """Counts across the whole sample, and nothing finer."""
    read = [one for one in told if not one.get("broke")]
    out = {
        "taken": taken,
        "usable": len(told),
        "dropped_thin": dropped_thin,
        "read_end_to_end": len(read),
        "verdicts": dict(Counter(one["verdict"] for one in read)),
        "stages": dict(Counter(one.get("stage") for one in read)),
    }
    out.update(volume(read))
    return out


def volume(read) -> Mapping:
    """How much was read: totals and medians across the records that were read
    end to end, and nothing about any one of them."""
    if not read:
        return {}
    fills = [int(one.get("fills", 0)) for one in read]
    trades = [int(one.get("trades", 0)) for one in read]
    spans = []
    for one in read:
        if one.get("from") and one.get("to"):
            spans.append((dt.date.fromisoformat(one["to"])
                          - dt.date.fromisoformat(one["from"])).days)
    out = {"fills_total": sum(fills), "trades_total": sum(trades),
           "trades_median": int(round(statistics.median(trades)))}
    if spans:
        out["span_days_median"] = int(round(statistics.median(spans)))
    return out


def status_of(counts: Mapping) -> str:
    """Published, a failure of the pipeline, or too few -- by the document."""
    if counts["usable"] < plan.FEWEST_USABLE_TO_PUBLISH:
        return entries.TOO_FEW
    if counts["read_end_to_end"] / counts["usable"] < plan.LEAST_READ_SHARE:
        return entries.PIPELINE_FAILED
    return entries.PUBLISHED


def _entry(source: str, opened: dt.datetime, status: str, **more) -> dict:
    out = {
        "id": "{}-{:%Y%m%dT%H%M}".format(source, opened),
        "source": source, "status": status,
        "opened_at": opened.isoformat(),
        "window_minutes": plan.WINDOW_MINUTES, "coin": plan.COIN,
        "history_days": plan.HISTORY_DAYS,
        "spread": plan.SPREAD, "variants": plan.VARIANTS,
        "taken": 0, "usable": 0, "dropped_thin": 0, "read_end_to_end": 0,
        "verdicts": {}, "stages": {}, "said": [],
    }
    out.update(more)
    return out


def run_source(source: str, opened: dt.datetime, workdir: Path, *,
               stream: Callable = None, how: Optional[Mapping] = None,
               now: Callable = fetch._now, sleep: Callable = time.sleep,
               passed: list = None) -> dict:
    """One source, one window. Returns the entry; saves nothing. If `passed`
    is a list, the addresses of the records that passed are appended to it --
    for the watch list, and nowhere else. They never reach the entry."""
    if source != "hyperliquid":
        raise ValueError("no such source: {!r}".format(source))
    stream = fetch._live_stream if stream is None else stream
    how = dict(how or {})
    workdir = Path(workdir)

    got = fetch.collect(stream, starts=opened, minutes=plan.WINDOW_MINUTES,
                        coin=plan.COIN, into=workdir / "addresses.json",
                        now=now, sleep=sleep)
    said = [_clean(one) for one in got.get("said", ())][:5]
    if not got.get("ok"):
        return _entry(source, opened, entries.NOT_RUN, said=said or [
            "no address was seen in the window"])

    taken = list(got["addresses"])[:plan.ADDRESSES_TAKEN]
    manifest = fetch.history(taken, ends=opened, days=plan.HISTORY_DAYS,
                             into=workdir, sleep=sleep, **how)
    kept = [one for one in manifest["records"]
            if one["fills"]["count"] >= plan.FEWEST_FILLS]
    told = []
    for held in kept:
        raw = json.loads((workdir / "{}.json".format(held["address"])).read_text(
            encoding="utf-8"))
        one = study.one_record(raw)
        told.append(one)
        if passed is not None and not one.get("broke") \
                and one.get("verdict") == "proven":
            passed.append({"address": held["address"], "told": one})
        del raw
    counts = aggregate(told, len(taken), len(taken) - len(kept))
    trouble = sum(1 for one in manifest["records"] if one["said"])
    if trouble:
        said.append("{} of {} records came back with a note from the venue".format(
            trouble, len(taken)))
    return _entry(source, opened, status_of(counts), said=said, **counts)


def main(argv=None) -> int:
    """`--no-post` records the run and says nothing; `--post-last` says what
    has not been said yet and runs nothing. Both exist so that a workflow can
    draw the charts and put the page up BETWEEN the two, and a post never
    links to a page that is still the old one."""
    from analysis.directory import charts, post, publish

    argv = sys.argv[1:] if argv is None else list(argv)
    live = post.is_live()
    sayable = (entries.PUBLISHED, entries.PIPELINE_FAILED)

    if "--post-last" in argv:
        return publish.catch_up(entries.load(), live=live)

    opened = fetch._now().replace(microsecond=0)
    key = traders.key_from(os.environ)
    asked = key is not None
    private = traders.private_dir(os.environ)
    if key and private is None:
        # No private repository to keep the sealed addresses in: nothing is
        # followed and nobody joins, rather than putting them in the open.
        print("watch list: no private folder ({}), so nobody is followed and "
              "nobody joins".format("DIRECTORY_PRIVATE_DIR"))
        key = None
    watch = traders.load(private=private) if key else []
    if key:
        got = traders.retest(watch, key, opened)
        print("watch list: {} followed, {} tests taken, {} passed, {} waiting, "
              "{} with trouble".format(got["followed"], got["taken"],
                                        got["passed"], got["waiting"],
                                        got["trouble"]))
        traders.save(watch, private=private)
    elif not asked:
        print("watch list: no {} set, so nobody is followed and nobody "
              "joins".format(plan.WATCH_KEY))
    for source in plan.SOURCES:
        found = []
        with tempfile.TemporaryDirectory() as workdir:
            entry = run_source(source, opened, Path(workdir), passed=found)
        if key:
            entry["watch_joined"] = traders.add(
                watch, found, entry["id"], opened, key)
            print("watch list: {} joined".format(entry["watch_joined"]))
        del found
        print("{}: {} -- {} taken, {} usable, {} read, verdicts {}".format(
            entry["id"], entry["status"], entry["taken"], entry["usable"],
            entry["read_end_to_end"], entry["verdicts"]))
        for line in entry["said"]:
            print("  note:", line)
        entries.append(entry)
        if key:
            traders.save(watch, private=private)
        if "--no-post" not in argv and entry["status"] in sayable:
            runs = entries.load()
            try:
                charts.make(entry, runs)
            except Exception as broke:          # noqa: BLE001
                print("no charts:", type(broke).__name__)
            publish.catch_up(runs, live=live)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
