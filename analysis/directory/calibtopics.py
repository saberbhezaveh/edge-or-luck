"""Is a Polymarket price equally calibrated on every topic? Counts, never a name.

    docs/preregistration-calibration-topics.md   is the plan; `calibtopics_plan`
                                                 is its constants and a test
                                                 reads both.

The same markets, eligibility, window rule and two prices as the weekly
calibration (`calib`), with the venue's topic words of the market's event
deciding a group. What is kept is bin counts per group: no market, event or tag
identifier, no question.
"""
import datetime as dt
import json
import time
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Mapping, Optional

from analysis.directory import calib, calib_plan as W
from analysis.directory import calibtopics_plan as P
from analysis.directory import entries

ROOT = Path(__file__).resolve().parents[2]
PATH = ROOT / "data" / "directory" / "calibration" / "topics.json"

Get = Callable[[str, Mapping], object]


def words_of(event: Mapping) -> frozenset:
    """The venue's tag words on an event, lower-cased."""
    out = set()
    for tag in (event or {}).get("tags") or []:
        word = tag.get("label") if isinstance(tag, Mapping) else None
        if isinstance(word, str) and word.strip():
            out.add(word.strip().lower())
    return frozenset(out)


def group_of(words: Iterable[str]) -> str:
    """The first group, in the fixed order, with one of the words; otherwise
    `Other topics`, or `Unlabelled` when there is no word at all."""
    words = set(words)
    if not words:
        return P.UNLABELLED
    for name, own in P.GROUPS:
        if words & set(own):
            return name
    return P.OTHER


def _names() -> List[str]:
    return [g for g, _ in P.GROUPS] + [P.OTHER, P.UNLABELLED]


def _blank() -> dict:
    return {str(h): calib._blank_horizon() for h in W.HORIZONS_DAYS}


def run(get: Get, since: dt.datetime, until: dt.datetime,
        progress: Callable = lambda line: None,
        quick: Optional[Get] = None, pause: Callable = time.sleep,
        read_event: Optional[Callable] = None) -> Mapping:
    """One edition: the counts of the window by group. Nothing is written here."""
    ask = quick or get
    read_event = read_event or (lambda i: get(
        "{}/events/{}".format(W.GAMMA, i), {}))
    listed = calib.list_closed(get, since, until, quick=quick, pause=pause,
                               note=progress)
    progress("{} markets closed in the window above the volume floor".format(
        len(listed)))
    rejected = {r: 0 for r in W.REJECTIONS}
    groups = {name: _blank() for name in _names()}
    total = _blank()
    memo: Dict[object, str] = {}
    counted = 0
    for number, m in enumerate(listed, 1):
        why = calib.classify(m)
        if why:
            rejected[why] += 1
            continue
        counted += 1
        ids = [e.get("id") for e in (m.get("events") or [])
               if isinstance(e, Mapping) and e.get("id") is not None]
        group = P.UNLABELLED
        if ids:
            if ids[0] not in memo:
                try:
                    memo[ids[0]] = group_of(words_of(read_event(ids[0]) or {}))
                except Exception:
                    memo[ids[0]] = P.UNLABELLED
            group = memo[ids[0]]
        token = json.loads(m["clobTokenIds"])[0]
        closed = calib.parse_time(m["closedTime"])
        yes = float(json.loads(m["outcomePrices"])[0]) == 1.0
        for h in W.HORIZONS_DAYS:
            price, miss = calib.price_at(get, token, closed - dt.timedelta(days=h))
            calib.add(groups[group][str(h)], price, miss, yes)
            calib.add(total[str(h)], price, miss, yes)
        if number % 200 == 0:
            progress("{}/{}".format(number, len(listed)))
    entry = {"id": "calibration-topics-" + until.strftime("%Y%m%dT%H%M"),
             "source": P.SOURCE,
             "window_from": since.isoformat(timespec="seconds"),
             "window_to": until.isoformat(timespec="seconds"),
             "listed": len(listed), "rejected": rejected, "counted": counted,
             "events_read": len(memo), "groups": groups, "total": total}
    check(entry)
    return entry


# ------------------------------------------------------------------- report

def _fold(parts: Iterable[Mapping]) -> Mapping:
    """The sum of the bins and counts of several groups, per horizon."""
    out = _blank()
    for part in parts:
        for h, one in part.items():
            t = out[h]
            for i, b in enumerate(one["bins"]):
                t["bins"][i]["n"] += b["n"]
                t["bins"][i]["price_sum"] += b["price_sum"]
                t["bins"][i]["yes"] += b["yes"]
            for key in ("no_price", "stale", "decided", "counted"):
                t[key] += one[key]
            t["brier_sum"] += one["brier_sum"]
    return out


def reading(n: int, price_sum: float, yes: int) -> Mapping:
    """One bin of one group: the weekly rule, with 100 in place of 30."""
    out = dict(calib.reading(n, price_sum, yes))
    if 0 < n < P.FEWEST_IN_BIN:
        out["reading"] = "too_few"
    elif out.get("reading") in ("above", "below") and n < P.FEWEST_IN_BIN:
        out["reading"] = "too_few"
    return out


def report(entry: Mapping) -> Mapping:
    """The groups reported alone (100 or more counted markets at one day, in
    the fixed order), the rest folded into Other topics, the unlabelled as a
    number. Also how many group-bin cells were compared."""
    last = str(W.HORIZONS_DAYS[-1])
    named = [g for g, _ in P.GROUPS]
    alone, folded = [], []
    for name in named:
        held = entry["groups"][name]
        (alone if held[last]["counted"] >= P.FEWEST_IN_GROUP else folded).append(name)
    other_parts = [entry["groups"][n] for n in folded] + [entry["groups"][P.OTHER]]
    other = _fold(other_parts)
    rows = [(name, entry["groups"][name]) for name in alone]
    if other[last]["counted"] >= P.FEWEST_IN_GROUP:
        rows.append((P.OTHER, other))
    shown = []
    cells = 0
    for name, held in rows:
        tables = {}
        for h, one in held.items():
            bins = [reading(b["n"], b["price_sum"], b["yes"])
                    for b in one["bins"]]
            cells += sum(1 for b in bins if b.get("reading") in
                         ("above", "below", "no_difference"))
            n = one["counted"]
            tables[h] = {"bins": bins, "markets": n,
                         "brier": round(one["brier_sum"] / n, 4) if n else None,
                         "brier_ignorance": 0.25}
        shown.append({"group": name, "tables": tables})
    unlabelled = entry["groups"][P.UNLABELLED][last]["counted"]
    summed = sum(entry["groups"][n][last]["counted"] for n in _names())
    return {"groups": shown, "cells_compared": cells,
            "unlabelled": unlabelled,
            "counted_at_one_day_by_groups": summed,
            "counted_at_one_day_total": entry["total"][last]["counted"],
            "folded_into_other": folded,
            "enough_to_post": len(shown) >= P.FEWEST_GROUPS,
            "stood_out": any(
                b.get("reading") in ("above", "below")
                for g in shown for b in g["tables"][last]["bins"])}


# -------------------------------------------------------------------- state

def check(result: Mapping) -> None:
    for where, value in entries._walk(result):
        if isinstance(value, str) and entries.ADDRESS.search(value):
            raise entries.Refused("{}: something shaped like an address".format(
                where))


def load(path: Path = None) -> Mapping:
    path = Path(path) if path else PATH
    if not path.exists():
        return {"editions": []}
    return json.loads(path.read_text(encoding="utf-8"))


def save(state: Mapping, path: Path = None) -> None:
    check(state)
    path = Path(path) if path else PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=1), encoding="utf-8")
