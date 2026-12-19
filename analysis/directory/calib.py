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


PAGE_SIZES = (50, 30, 25, 20, 12, 10, 5)   # tried in this order when one fails
GIVE_UP_AFTER = 6                           # full rounds of every size, 30 s apart


def list_closed(get: Get, since: dt.datetime, until: dt.datetime,
                sizes: Sequence[int] = PAGE_SIZES, quick: Optional[Get] = None,
                pause: Callable = time.sleep,
                note: Callable = lambda line: None,
                safety: int = 20000) -> List[Mapping]:
    """Markets closed in [since, until), newest first, above the volume floor.
    Read with the venue's cursor paging (`/markets/keyset`): the offset paging
    stops answering after about 2,000 rows. The venue answers some pages with an
    internal error for one page size and not for another, with no pattern that
    holds from one try to the next. When a page fails, the same page is asked
    again at the next size on the list; when every size has failed, the run
    waits 30 seconds and goes round again, six rounds in all, and only then
    stops (keeping nothing). `quick` is a `get` that gives up fast, so that
    changing size is cheap. The list can shift while it is read, so a market
    seen twice counts once."""
    ask = quick or get
    out, seen, cursor, at = [], set(), None, 0
    for _ in range(safety):
        got, failed = None, 0
        while got is None:
            params = {"closed": "true", "volume_num_min": P.VOLUME_FLOOR,
                      "order": "closedTime", "ascending": "false",
                      "limit": sizes[at]}
            if cursor:
                params["after_cursor"] = cursor
            try:
                got = ask(P.GAMMA + "/markets/keyset", params) or {}
            except RuntimeError as error:
                failed += 1
                note("page of {} refused ({} so far): {}".format(
                    sizes[at], failed, str(error).splitlines()[-1][:80]))
                if failed >= GIVE_UP_AFTER * len(sizes):
                    raise
                at = (at + 1) % len(sizes)
                if failed % len(sizes) == 0:
                    pause(30)
        rows = got.get("markets") or []
        if not rows:
            break
        oldest = None
        for m in rows:
            if not m.get("closedTime"):
                continue
            closed = parse_time(m["closedTime"])
            oldest = closed if oldest is None else min(oldest, closed)
            if since <= closed < until and m.get("id") not in seen:
                seen.add(m.get("id"))
                out.append(m)
        if oldest is not None and oldest < since:
            break
        cursor = got.get("next_cursor")
        if not cursor:
            break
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
