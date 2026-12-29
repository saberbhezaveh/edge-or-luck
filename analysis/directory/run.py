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

from analysis.directory import entries, hip3, plan, polymarket, polymarket_plan, recent, traders
from analysis.real_record import fetch, study


def _clean(line: str) -> str:
    """A note from the fetcher, with anything address-shaped taken out."""
    return entries.ADDRESS.sub("<address>", str(line))[:200]


def _kinds(records) -> str:
    """What the venue's notes were, by kind, so nobody has to guess: how many
    records had a refused request (and which status), a stopped walk, or
    something else. Counts only; no address."""
    import re
    kinds = {}
    for one in records:
        seen = set()
        for line in one["said"]:
            found = re.search(r"status (\d+)", line)
            seen.add("status " + found.group(1) if found else
                     "stopped early" if "stopped" in line else "other")
        for kind in seen:
            kinds[kind] = kinds.get(kind, 0) + 1
    return ", ".join("{}: {}".format(k, kinds[k]) for k in sorted(kinds))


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
    if source == "polymarket":
        return _entry_polymarket(opened, status, **more)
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


def _entry_polymarket(opened: dt.datetime, status: str, **more) -> dict:
    out = {
        "id": "polymarket-{:%Y%m%dT%H%M}".format(opened),
        "source": "polymarket", "status": status,
        "opened_at": opened.isoformat(),
        "window_minutes": polymarket_plan.WINDOW_MINUTES, "coin": "all",
        "history_days": polymarket_plan.HISTORY_DAYS,
        "spread": 0.0, "variants": plan.VARIANTS,
        "taken": 0, "usable": 0, "dropped_thin": 0, "dropped_large": 0,
        "read_end_to_end": 0, "verdicts": {}, "stages": {}, "said": [],
    }
    out.update(more)
    return out


#: The variable that lets a held source be shown and said.
RELEASED_BY = {"polymarket": "POLYMARKET_POST", "hip3": "HIP3_POST"}


def _released(source: str, environ: Mapping = None) -> bool:
    environ = os.environ if environ is None else environ
    return environ.get(RELEASED_BY[source], "").strip().lower() == "live"


def _live_polymarket(environ: Mapping = None) -> bool:
    return _released("polymarket", environ)


def run_polymarket(opened: dt.datetime, *, get: Callable = None,
                   now: Callable = None, sleep: Callable = time.sleep,
                   live: bool = False, passed: list = None) -> dict:
    """The second source: one ten-minute window of the venue's trade feed.
    Returns the entry; saves nothing. Unless `live`, the entry is HELD."""
    now = now or fetch._now
    get = get or polymarket._default_get()
    window_end = opened + dt.timedelta(minutes=polymarket_plan.WINDOW_MINUTES)
    # Read after the window closes, with a minute for the feed to catch up.
    while now() < window_end + dt.timedelta(seconds=polymarket.FEED_LAG_SECONDS):
        sleep(15)
    try:
        wallets = polymarket.wallets_in_window(
            get, opened, polymarket_plan.WINDOW_MINUTES)
    except Exception as broke:                      # noqa: BLE001
        return _entry("polymarket", opened, entries.NOT_RUN, said=[
            _clean("the feed could not be read: {}".format(
                type(broke).__name__))])
    if not wallets:
        return _entry("polymarket", opened, entries.NOT_RUN,
                      said=["no wallet was seen in the window"])
    taken = wallets[:polymarket_plan.ADDRESSES_TAKEN]
    since_at = polymarket.history_since(opened)
    since, until = polymarket.epoch(since_at), polymarket.epoch(opened)
    days = max(1, (opened.replace(tzinfo=None) - since_at).days)

    told, thin, large, troubled = [], 0, 0, 0
    for wallet in taken:
        try:
            held = polymarket.read_wallet(get, wallet, since, until)
        except Exception:                           # noqa: BLE001
            troubled += 1
            told.append({"broke": ["the venue could not be read"], "fills": 0})
            continue
        if held["too_big"]:
            large += 1
            continue
        if held["count"] < polymarket_plan.FEWEST_FILLS:
            thin += 1
            continue
        try:
            markets = polymarket.read_markets(
                get, {row.get("condition_id") for row in held["trades"]
                      if row.get("condition_id")})
            one = polymarket.one_record(
                held["trades"], held["activity"], markets, opened)
        except Exception as broke:                  # noqa: BLE001
            troubled += 1
            one = {"broke": [type(broke).__name__], "fills": held["count"]}
        told.append(one)
        if passed is not None and not one.get("broke") \
                and one.get("verdict") == "proven":
            passed.append({"address": wallet, "told": one})
        del held
    counts = aggregate(told, len(taken), thin + large)
    counts["dropped_thin"], counts["dropped_large"] = thin, large
    said = []
    if troubled:
        said.append("{} of {} wallets came back with a note from the venue".format(
            troubled, len(taken)))
    ungraded = sum(1 for one in told if one.get("left_open_too_much"))
    if ungraded:
        said.append("{} of {} read wallets had more than a tenth of what they "
                    "opened still open, and were not graded".format(
                        ungraded, counts["read_end_to_end"]))
    status = status_of(counts)
    if not live:
        status = entries.HELD
    return _entry("polymarket", opened, status, said=said,
                  **dict(counts, history_days=days))


def run_source(source: str, opened: dt.datetime, workdir: Path, *,
               stream: Callable = None, how: Optional[Mapping] = None,
               now: Callable = fetch._now, sleep: Callable = time.sleep,
               passed: list = None) -> dict:
    """One source, one window. Returns the entry; saves nothing. If `passed`
    is a list, the addresses of the records that passed are appended to it --
    for the watch list, and nowhere else. They never reach the entry."""
    if source == "polymarket":
        return run_polymarket(opened, live=_live_polymarket(), passed=passed)
    if source not in ("hyperliquid", "hip3"):
        raise ValueError("no such source: {!r}".format(source))
    stream = fetch._live_stream if stream is None else stream
    how = dict(how or {})
    workdir = Path(workdir)

    markets = None
    names = {}
    if source == "hip3":
        markets = hip3.busiest(how=how)
        if not markets:
            return _entry(source, opened, entries.NOT_RUN, said=[
                "no builder-deployed market was eligible"])
        names = {"coin": ", ".join(markets)}
    got = fetch.collect(stream, starts=opened, minutes=plan.WINDOW_MINUTES,
                        coin=plan.COIN, into=workdir / "addresses.json",
                        now=now, sleep=sleep, coins=markets)
    said = [_clean(one) for one in got.get("said", ())][:5]
    if not got.get("ok"):
        return _entry(source, opened, entries.NOT_RUN, said=said or [
            "no address was seen in the window"], **names)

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
        said.append("{} of {} records came back with a note from the venue "
                    "({})".format(trouble, len(taken),
                                  _kinds(manifest["records"])))
    status = status_of(counts)
    if source == "hip3" and not _released("hip3"):
        status = entries.HELD
    return _entry(source, opened, status, said=said, **names, **counts)


def _stretch(source: str):
    """How a Trader of this source is read; None is Hyperliquid's own way."""
    if source == "polymarket":
        return polymarket.stretch(polymarket._default_get())
    return None


def not_again(chosen, runs, opened) -> tuple:
    """The sources that have no run recorded in the last hours: a rerun after a failure never records a second
    window (one look is one look), it only says what was left unsaid."""
    out = []
    for source in chosen:
        was = recent.within([one.get("opened_at") for one in runs if one.get("source") == source], opened)
        if was:
            print("{}: already recorded at {}; not recorded again".format(source, was))
        else:
            out.append(source)
    return tuple(out)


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
    chosen = plan.SUNDAY
    if "--source" in argv:
        chosen = (argv[argv.index("--source") + 1],)
    chosen = not_again(chosen, entries.load(), opened)
    if not chosen:
        print("every source was already recorded in the last {} hours; nothing is recorded again".format(
            recent.HOURS))
        return 0
    # Every source that has wallets has its own watch list, followed only once
    # the source itself is released (a held source shows and follows nobody).
    key = traders.key_from(os.environ)
    asked = key is not None
    private = traders.private_dir(os.environ)
    if key and private is None:
        # No private repository to keep the sealed addresses in: nothing is
        # followed and nobody joins, rather than putting them in the open.
        print("watch list: no private folder ({}), so nobody is followed and "
              "nobody joins".format("DIRECTORY_PRIVATE_DIR"))
        key = None
    lists = {}
    for source in chosen:
        venue = traders.venue_of(source)
        if venue is None:
            continue
        if not key:
            if not asked:
                print("watch list ({}): no {} set, so nobody is followed and "
                      "nobody joins".format(source, plan.WATCH_KEY))
            continue
        if source in RELEASED_BY and not _released(source):
            print("watch list ({}): the source is held, so nobody is followed "
                  "and nobody joins".format(source))
            continue
        lists[source] = traders.load(private=private, venue=venue)
        traders.refill(lists[source], key, venue=venue)
        got = traders.retest(lists[source], key, opened, venue=venue,
                             stretch=_stretch(source))
        print("watch list ({}): {} followed, {} tests taken, {} passed, {} "
              "waiting, {} with trouble".format(
                  source, got["followed"], got["taken"], got["passed"],
                  got["waiting"], got["trouble"]))
        traders.save(lists[source], private=private, venue=venue)
    for source in chosen:
        found = []
        with tempfile.TemporaryDirectory() as workdir:
            entry = run_source(source, opened, Path(workdir), passed=found)
        if source in lists:
            entry["watch_joined"] = traders.add(
                lists[source], found, entry["id"], opened, key)
            print("watch list ({}): {} joined".format(
                source, entry["watch_joined"]))
        del found
        print("{}: {} -- {} taken, {} usable, {} read, verdicts {}".format(
            entry["id"], entry["status"], entry["taken"], entry["usable"],
            entry["read_end_to_end"], entry["verdicts"]))
        for line in entry["said"]:
            print("  note:", line)
        entries.append(entry)
        if source in lists:
            traders.save(lists[source], private=private,
                         venue=traders.venue_of(source))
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
