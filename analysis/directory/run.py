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
import sys
import tempfile
import time
from collections import Counter
from pathlib import Path
from typing import Callable, Mapping, Optional

from analysis.directory import entries, plan
from analysis.real_record import fetch, study


def _clean(line: str) -> str:
    """A note from the fetcher, with anything address-shaped taken out."""
    return entries.ADDRESS.sub("<address>", str(line))[:200]


def aggregate(told, taken: int, dropped_thin: int) -> Mapping:
    """Counts across the whole sample, and nothing finer."""
    read = [one for one in told if not one.get("broke")]
    return {
        "taken": taken,
        "usable": len(told),
        "dropped_thin": dropped_thin,
        "read_end_to_end": len(read),
        "verdicts": dict(Counter(one["verdict"] for one in read)),
        "stages": dict(Counter(one.get("stage") for one in read)),
    }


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
               now: Callable = fetch._now, sleep: Callable = time.sleep) -> dict:
    """One source, one window. Returns the entry; saves nothing."""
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
        told.append(study.one_record(raw))
        del raw
    counts = aggregate(told, len(taken), len(taken) - len(kept))
    trouble = sum(1 for one in manifest["records"] if one["said"])
    if trouble:
        said.append("{} of {} records came back with a note from the venue".format(
            trouble, len(taken)))
    return _entry(source, opened, status_of(counts), said=said, **counts)


def main(argv=None) -> int:
    """`--no-post` records the run and says nothing; `--post-last` says the
    last recorded run and runs nothing. Both exist so that a workflow can
    deploy the page BETWEEN the two, and a post never links to a page that is
    still the old one."""
    from analysis.directory import post

    argv = sys.argv[1:] if argv is None else list(argv)
    live = post.is_live()
    sayable = (entries.PUBLISHED, entries.PIPELINE_FAILED)

    if "--post-last" in argv:
        runs = entries.load()
        if not runs:
            print("nothing recorded yet, nothing to say")
            return 0
        last = runs[-1]
        if last["status"] in sayable:
            post.dispatch(last, live=live)
        else:
            print("{}: {} -- not posted".format(last["id"], last["status"]))
        return 0

    opened = fetch._now().replace(microsecond=0)
    for source in plan.SOURCES:
        with tempfile.TemporaryDirectory() as workdir:
            entry = run_source(source, opened, Path(workdir))
        print("{}: {} -- {} taken, {} usable, {} read, verdicts {}".format(
            entry["id"], entry["status"], entry["taken"], entry["usable"],
            entry["read_end_to_end"], entry["verdicts"]))
        for line in entry["said"]:
            print("  note:", line)
        entries.append(entry)
        if "--no-post" not in argv and entry["status"] in sayable:
            post.dispatch(entry, live=live)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
