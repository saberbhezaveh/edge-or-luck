"""Is a Polymarket price a fair probability? Counts of markets, never a person.

    docs/preregistration-calibration-weekly.md   is the plan; `calib_plan` is its
                                                 constants and a test reads both.

A week's run lists the markets that closed since the last run's window ended,
keeps the binary, decisive, independent ones above the volume floor, reads the
Yes price 7 days and 1 day before each closed, and adds them to ten bins. What
is kept is the bin counts. No market identifier is kept: the only memory
between runs is the instant where the last window ended.
"""
import datetime as dt
import json
import time
from pathlib import Path
from typing import Callable, Dict, List, Mapping, Optional, Sequence

from analysis.directory import calib_plan as P
from analysis.directory import entries
from analysis.directory.null import wilson

ROOT = Path(__file__).resolve().parents[2]
PATH = ROOT / "data" / "directory" / "calibration" / "state.json"

Get = Callable[[str, Mapping], object]


# --------------------------------------------------------------------- time

def parse_time(text: str) -> dt.datetime:
    """The venue's `closedTime` ("2026-12-19 20:07:38.291008+00") in UTC."""
    fixed = text.strip().replace(" ", "T")
    if fixed.endswith("+00"):
        fixed += ":00"
    if fixed.endswith("Z"):
        fixed = fixed[:-1] + "+00:00"
    moment = dt.datetime.fromisoformat(fixed)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=dt.timezone.utc)
    return moment.astimezone(dt.timezone.utc)


def _stamp(moment: dt.datetime) -> int:
    return int(moment.timestamp())


# ------------------------------------------------------------------ listing

def classify(market: Mapping) -> Optional[str]:
    """None if the market counts, else the first condition it fails."""
    if market.get("umaResolutionStatus") != "resolved":
        return "not_resolved"
    try:
        outcomes = json.loads(market.get("outcomes") or "[]")
        prices = [float(x) for x in json.loads(market.get("outcomePrices") or "[]")]
    except (ValueError, TypeError):
        return "not_yes_no"
    if outcomes != ["Yes", "No"] or len(prices) != 2:
        return "not_yes_no"
    if sorted(prices) != [0.0, 1.0]:
        return "not_decisive"
    if market.get("negRisk"):
        return "negrisk"
    return None


PAGE_SIZES = (50, 30, 25, 20, 12, 10, 5)   # the far-future tail, when one fails
GIVE_UP_AFTER = 6                           # full rounds of every size, 30 s apart
PAGE = 100                                  # rows per page in a day's window
OFFSET_LIMIT = 2000                         # the venue refuses offsets near 2,100


def _tough(ask: Get, url: str, params: Mapping, pause: Callable,
           note: Callable):
    """One request, asked again after 30 seconds when the venue refuses it,
    six times in all, and only then given up (the run keeps nothing)."""
    for attempt in range(1, GIVE_UP_AFTER + 1):
        try:
            return ask(url, params) or {}
        except RuntimeError as error:
            note("refused ({} so far): {}".format(
                attempt, str(error).splitlines()[-1][:80]))
            if attempt == GIVE_UP_AFTER:
                raise
            pause(30)


def _iso(moment: dt.datetime) -> str:
    return moment.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _read_span(ask, start, end, pause, note) -> List[Mapping]:
    """Every market whose scheduled end falls in [start, end), read by offset
    in a fixed order. A span with more rows than the venue's offset allows is
    cut in two and each half read again."""
    rows = []
    for offset in range(0, OFFSET_LIMIT, PAGE):
        got = _tough(ask, P.GAMMA + "/markets",
                     {"closed": "true", "volume_num_min": P.VOLUME_FLOOR,
                      "order": "id", "ascending": "true", "limit": PAGE,
                      "offset": offset, "end_date_min": _iso(start),
                      "end_date_max": _iso(end)}, pause, note)
        page = got if isinstance(got, list) else []
        rows.extend(page)
        if len(page) < PAGE:
            return rows
    if end - start <= dt.timedelta(minutes=1):
        raise RuntimeError("more than {} markets end in one minute".format(
            OFFSET_LIMIT))
    middle = start + (end - start) / 2
    return (_read_span(ask, start, middle, pause, note)
            + _read_span(ask, middle, end, pause, note))


def _read_tail(ask, first_end, since, sizes, pause, note) -> List[Mapping]:
    """Markets scheduled to end at or after `first_end` that have closed, newest
    close first, until the closes are older than `since`. These are few: a market
    closed long before its date. Read with the venue's cursor paging."""
    out, cursor, at = [], None, 0
    for _ in range(2000):
        got, failed = None, 0
        while got is None:
            params = {"closed": "true", "volume_num_min": P.VOLUME_FLOOR,
                      "order": "closedTime", "ascending": "false",
                      "limit": sizes[at], "end_date_min": _iso(first_end)}
            if cursor:
                params["after_cursor"] = cursor
            try:
                got = ask(P.GAMMA + "/markets/keyset", params) or {}
            except RuntimeError as error:
                failed += 1
                note("tail page of {} refused ({} so far): {}".format(
                    sizes[at], failed, str(error).splitlines()[-1][:80]))
                if failed >= GIVE_UP_AFTER * len(sizes):
                    raise
                at = (at + 1) % len(sizes)
                if failed % len(sizes) == 0:
                    pause(30)
        rows = got.get("markets") or []
        out.extend(rows)
        times = [parse_time(m["closedTime"]) for m in rows if m.get("closedTime")]
        cursor = got.get("next_cursor")
        if not rows or not cursor or (times and min(times) < since):
            break
    return out


def list_closed(get: Get, since: dt.datetime, until: dt.datetime,
                sizes: Sequence[int] = PAGE_SIZES, quick: Optional[Get] = None,
                pause: Callable = time.sleep,
                note: Callable = lambda line: None,
                look_back_days: int = P.LOOK_BACK_DAYS,
                look_ahead_days: int = P.LOOK_AHEAD_DAYS) -> List[Mapping]:
    """Markets closed in [since, until), above the volume floor.

    The venue cannot filter by closing time, and the list sorted by closing
    time fails with an internal error deep into the sort. So the list is read
    by scheduled end date instead, one day at a time (a day is short and
    answers every time), from `look_back_days` before `since` to
    `look_ahead_days` after `until`, and markets whose scheduled end is later
    than that (closed long before their date) are read from a short cursor
    list. Each market's own `closedTime` then decides whether it is in the
    window, so the window is the same as before. A market seen twice counts
    once."""
    ask = quick or get
    day = dt.timedelta(days=1)
    start = (since - dt.timedelta(days=look_back_days)).replace(
        hour=0, minute=0, second=0, microsecond=0)
    stop = until + dt.timedelta(days=look_ahead_days)
    rows, seen, out = [], set(), []
    moment = start
    while moment < stop:
        rows += _read_span(ask, moment, min(moment + day, stop), pause, note)
        moment += day
    rows += _read_tail(ask, stop, since, sizes, pause, note)
    for m in rows:
        if not m.get("closedTime") or m.get("id") in seen:
            continue
        if since <= parse_time(m["closedTime"]) < until:
            seen.add(m.get("id"))
            out.append(m)
    return out


# ------------------------------------------------------------------- prices

def price_at(get: Get, token: str, moment: dt.datetime):
    """(price, None) or (None, why): `no_price` before the market existed,
    `stale` when the latest point is older than the plan allows."""
    got = get(P.DATA_API + "/v2/prices-history",
              {"token_id": token, "as_of": _stamp(moment)}) or {}
    points = got.get("data") or []
    if not points:
        return None, "no_price"
    point = points[0]
    if _stamp(moment) - int(point["timestamp"]) > P.STALE_HOURS * 3600:
        return None, "stale"
    return float(point["price"]), None


def _blank_horizon() -> dict:
    return {"bins": [{"n": 0, "price_sum": 0.0, "yes": 0}
                     for _ in range(P.BINS)],
            "no_price": 0, "stale": 0, "decided": 0,
            "counted": 0, "brier_sum": 0.0}


def add(horizon: dict, price: Optional[float], why: Optional[str],
        yes: bool) -> None:
    if why == "no_price":
        horizon["no_price"] += 1
        return
    if why == "stale":
        horizon["stale"] += 1
        return
    if price < P.DECIDED_BELOW or price > P.DECIDED_ABOVE:
        horizon["decided"] += 1
        return
    b = horizon["bins"][min(int(price * P.BINS), P.BINS - 1)]
    b["n"] += 1
    b["price_sum"] += price
    b["yes"] += 1 if yes else 0
    horizon["counted"] += 1
    horizon["brier_sum"] += (price - (1.0 if yes else 0.0)) ** 2


# ---------------------------------------------------------------------- run

def run(get: Get, opened: dt.datetime, state: Mapping = None,
        progress: Callable = lambda line: None,
        quick: Optional[Get] = None, pause: Callable = time.sleep) -> Mapping:
    """One week: the entry for it. Nothing is written here."""
    state = state or {}
    since = parse_time(state["window_end"]) if state.get("window_end") else (
        opened - dt.timedelta(weeks=P.FIRST_WINDOW_WEEKS))
    listed = list_closed(get, since, opened, quick=quick, pause=pause,
                         note=progress)
    progress("{} markets closed in the window above the volume floor".format(
        len(listed)))
    rejected = {r: 0 for r in P.REJECTIONS}
    horizons = {str(h): _blank_horizon() for h in P.HORIZONS_DAYS}
    counted = 0
    for number, m in enumerate(listed, 1):
        why = classify(m)
        if why:
            rejected[why] += 1
            continue
        counted += 1
        token = json.loads(m["clobTokenIds"])[0]
        closed = parse_time(m["closedTime"])
        yes = float(json.loads(m["outcomePrices"])[0]) == 1.0
        for h in P.HORIZONS_DAYS:
            price, miss = price_at(get, token, closed - dt.timedelta(days=h))
            add(horizons[str(h)], price, miss, yes)
        if number % 200 == 0:
            progress("{}/{}".format(number, len(listed)))
    one = horizons[str(P.HORIZONS_DAYS[-1])]["counted"]
    entry = {"id": "calibration-" + opened.strftime("%Y%m%dT%H%M"),
             "source": P.SOURCE, "opened_at": opened.isoformat(timespec="seconds"),
             "window_from": since.isoformat(timespec="seconds"),
             "window_to": opened.isoformat(timespec="seconds"),
             "listed": len(listed), "rejected": rejected, "counted": counted,
             "horizons": horizons,
             "status": entries.PUBLISHED if one >= P.FEWEST_IN_WEEK
             else entries.TOO_FEW}
    check(entry)
    return entry


# ------------------------------------------------------------------- tables

def cumulative(weeks: Sequence[Mapping]) -> Mapping:
    """The sum of every week's bins and counts, per horizon."""
    total = {str(h): _blank_horizon() for h in P.HORIZONS_DAYS}
    for week in weeks:
        for h, one in week["horizons"].items():
            t = total[h]
            for i, b in enumerate(one["bins"]):
                t["bins"][i]["n"] += b["n"]
                t["bins"][i]["price_sum"] += b["price_sum"]
                t["bins"][i]["yes"] += b["yes"]
            for key in ("no_price", "stale", "decided", "counted"):
                t[key] += one[key]
            t["brier_sum"] += one["brier_sum"]
    return total


def reading(n: int, price_sum: float, yes: int) -> Mapping:
    """One bin, by the rule of the document: above, below, or no difference."""
    if n == 0:
        return {"n": 0, "reading": "empty"}
    mean = price_sum / n
    low, high = wilson(yes, n, P.WILSON_Z)
    out = {"n": n, "mean_price": round(mean, 4), "share": round(yes / n, 4),
           "low": round(low, 4), "high": round(high, 4),
           "gap": round(yes / n - mean, 4)}
    if n < P.FEWEST_IN_BIN:
        out["reading"] = "too_few"
    elif low > mean:
        out["reading"] = "above"
    elif high < mean:
        out["reading"] = "below"
    else:
        out["reading"] = "no_difference"
    return out


def table(horizon: Mapping) -> Mapping:
    bins = [reading(b["n"], b["price_sum"], b["yes"]) for b in horizon["bins"]]
    n = horizon["counted"]
    return {"bins": bins, "markets": n,
            "brier": round(horizon["brier_sum"] / n, 4) if n else None,
            "brier_ignorance": 0.25, "no_price": horizon["no_price"],
            "stale": horizon["stale"], "decided": horizon["decided"]}


# -------------------------------------------------------------------- state

def check(result: Mapping) -> None:
    for where, value in entries._walk(result):
        if isinstance(value, str) and entries.ADDRESS.search(value):
            raise entries.Refused("{}: something shaped like an address".format(
                where))


def load(path: Path = None) -> Mapping:
    path = Path(path) if path else PATH
    if not path.exists():
        return {"window_end": None, "weeks": []}
    return json.loads(path.read_text(encoding="utf-8"))


def save(state: Mapping, path: Path = None) -> None:
    check(state)
    path = Path(path) if path else PATH
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(state, indent=1), encoding="utf-8")


def record(state: Mapping, entry: Mapping) -> Mapping:
    """The state after this week: the window ends where this one did."""
    return {"window_end": entry["window_to"],
            "weeks": list(state.get("weeks", [])) + [entry]}
