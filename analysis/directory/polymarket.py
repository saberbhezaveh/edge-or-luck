"""The directory's second source: public Polymarket wallets, read end to end.

Written in `docs/preregistration-directory-polymarket.md`. The shape is the
Hyperliquid source's: listen for ten minutes, take the first 25 distinct
wallets, read each one's public history, put every record through the same
inspection, keep counts. What differs is the venue:

* the window is read from the venue's own trade feed after it closes, not from
  a socket;
* a position is a purchase of an outcome token that is sold, or settles at
  nought, a half or one -- built by `analysis.pbc.positions`, which already did
  this for the calibration study;
* the trading fee is taken as zero, the kindest case, as the spread is on the
  other venue;
* the feed carries a display name, a pseudonym, a biography and a picture. They
  are discarded the moment a row arrives (`scrub`) and exist nowhere else.

Every transport is injectable, so that everything but the network is tested.
"""
import datetime as dt
import json
import time
from typing import Callable, List, Mapping, Optional, Sequence, Tuple

from analysis.directory import polymarket_plan as plan
from analysis.pbc import design, positions
from analysis.pbc.study import passed as sheet_passed
from engine.checks import inspect
from engine.markets.prediction import PolymarketCost
from engine.pairing import FIFO, pair, too_much_left_open
from engine.record import LIVE, Unusable, read

#: The stage of a wallet that is not graded for what it left open.
LEFT_OPEN_STAGE = "left_open"

DATA_API = "https://data-api.polymarket.com"
GAMMA = "https://gamma-api.polymarket.com"

FEED_LAG_SECONDS = 60           # after the window closes, before it is read
PAGE = 1000                    # the venue's own largest page
PAGES_SAFETY = 400             # so a bad cursor cannot loop for ever
CONDITIONS_PER_GAMMA = 100     # the venue's cap on /markets?condition_ids=

#: The only fields of a row that are kept. A profile (name, pseudonym, biography,
#: picture) is not among them, and nothing else ever is.
KEEP = ("proxy_wallet", "timestamp", "condition_id", "token_id", "side", "size",
        "price", "type")

Get = Callable[[str, Mapping], object]


def scrub(row: Mapping) -> dict:
    """The row without any of the person it came from."""
    return {key: row[key] for key in KEEP if key in row}


def _default_get() -> Get:
    from analysis.pbc import fetch
    return fetch.get


def _walk(get: Get, url: str, params: Mapping, keep: int = None):
    """Rows of a cursor feed, page by page, with the same filters each time,
    scrubbed on arrival. Stops after `keep` rows if given."""
    page = get(url, dict(params, limit=PAGE))
    seen = 0
    for _ in range(PAGES_SAFETY):
        rows = [scrub(one) for one in (page.get("data") or [])]
        yield rows
        seen += len(rows)
        cursor = (page.get("pagination") or {}).get("next_cursor")
        if not cursor or not rows or (keep is not None and seen > keep):
            return
        page = get(url, dict(params, cursor=cursor))


def epoch(moment: dt.datetime) -> int:
    return int(moment.replace(tzinfo=dt.timezone.utc).timestamp()
               if moment.tzinfo is None else moment.timestamp())


# --- who traded in the window ---------------------------------------------------


def wallets_in_window(get: Get, opened: dt.datetime, minutes: int) -> List[str]:
    """The distinct wallets that traded between `opened` and `opened + minutes`,
    in order of first appearance, lower-cased. Read from the feed after the
    window has closed, newest first, until a page is wholly older than it."""
    start = epoch(opened)
    end = start + minutes * 60
    taken: List[Mapping] = []
    for rows in _walk(get, DATA_API + "/v2/trades",
                      {"taker_only": "false", "filter_amount": 0}):
        stamps = [int(one["timestamp"]) for one in rows if "timestamp" in one]
        taken.extend(one for one in rows if start <= int(one.get("timestamp", 0)) <= end)
        descending = all(a >= b for a, b in zip(stamps, stamps[1:]))
        if stamps and descending and max(stamps) < start:
            break
    # The feed runs newest first, so oldest first is the reverse; a stable sort
    # on the stamp keeps the feed's own order within one second.
    ordered = sorted(reversed(taken), key=lambda one: int(one["timestamp"]))
    seen, out = set(), []
    for one in ordered:
        wallet = str(one.get("proxy_wallet", "")).lower()
        if wallet and wallet not in seen:
            seen.add(wallet)
            out.append(wallet)
    return out


# --- one wallet's history ---------------------------------------------------------


def history_since(opened: dt.datetime) -> dt.datetime:
    """Where a wallet's history starts: `HISTORY_DAYS` before the window, and
    never before the day the engine's fee schedule took effect."""
    floor = dt.datetime.combine(plan.HISTORY_NOT_BEFORE, dt.time(0, 0))
    naive = opened.replace(tzinfo=None) if opened.tzinfo else opened
    return max(naive - dt.timedelta(days=plan.HISTORY_DAYS), floor)


def read_wallet(get: Get, wallet: str, since: int, until: int) -> Mapping:
    """`{"trades", "activity", "too_big"}`. A wallet with more trades than a
    run can read is not read further: it is set aside for its size."""
    trades: List[Mapping] = []
    big = False
    for rows in _walk(get, DATA_API + "/v2/trades",
                      {"user": wallet, "taker_only": "false",
                       "filter_amount": 0, "start": since, "end": until},
                      keep=plan.MOST_FILLS):
        trades.extend(rows)
        if len(trades) > plan.MOST_FILLS:
            big = True
            break
    if big or len(trades) < plan.FEWEST_FILLS:
        return {"trades": [], "activity": [], "count": len(trades),
                "too_big": big}
    activity: List[Mapping] = []
    for rows in _walk(get, DATA_API + "/v2/activity",
                      {"user": wallet, "type": ",".join(design.UNPRICED_ACTIVITY),
                       "start": since, "end": until, "sort_direction": "ASC"}):
        activity.extend(rows)
    return {"trades": trades, "activity": activity, "count": len(trades),
            "too_big": False}


def read_markets(get: Get, conditions: Sequence[str]) -> dict:
    """How each market is listed and whether it resolved, by condition id."""
    found = {}
    wanted = sorted(set(conditions))
    for i in range(0, len(wanted), CONDITIONS_PER_GAMMA):
        chunk = wanted[i:i + CONDITIONS_PER_GAMMA]
        for closed in ("true", "false"):
            page = get(GAMMA + "/markets", {"condition_ids": chunk,
                                            "closed": closed,
                                            "include_tag": "true",
                                            "limit": CONDITIONS_PER_GAMMA})
            for market in page or []:
                found.setdefault(market.get("conditionId"), market)
    return found


# --- one record, through the same inspection -------------------------------------------


def one_record(trades: Sequence[Mapping], activity: Sequence[Mapping],
               markets: Mapping[str, Mapping], opened: dt.datetime) -> dict:
    """Everything the pipeline says about one wallet's history, and nothing
    about the person. The same keys `study.one_record` returns for the other
    venue, so the counting that follows is the same code."""
    told = {"broke": [], "fills": len(trades)}
    naive = opened.replace(tzinfo=None) if opened.tzinfo else opened
    dropped = positions.Dropped()
    unpriced = set()
    for row in activity:
        if str(row.get("type", "")).upper() in design.UNPRICED_ACTIVITY:
            if row.get("condition_id"):
                unpriced.add(row["condition_id"])
            else:
                dropped.activity_without_a_market += 1
    try:
        fills, condition_of = positions.fills_for(
            list(trades), markets, unpriced, dropped,
            excluded=lambda market: False, until=naive)
    except Exception as broke:                      # noqa: BLE001
        told["broke"].append("{}: {}".format(type(broke).__name__, broke))
        return told
    told.update(judge(fills, condition_of))
    return told


def judge(fills: Sequence, names: Mapping = None) -> dict:
    """Fills in, the pipeline's verdict out. The one place a Polymarket record
    is inspected, so that a simulated trader (`null.py`) goes through exactly
    what a real wallet goes through. A wallet that left more than a tenth of
    what it opened still open is not graded: closed positions alone flatter a
    wallet that sells its winners and sits on its losers."""
    names = names or {}
    told = {"broke": []}
    try:
        rows, left_open, opened_volume = pair(fills, FIFO)
        rows = [dict(row, symbol=names.get(row["symbol"], row["symbol"]),
                     category=plan.PRICED_AS) for row in rows]
        if not rows:
            told["broke"].append("nothing in the history closed a position")
            return told
        record = read(rows, provenance=LIVE, variants_tried=1,
                      extras_columns=("category",))
        sheet = inspect(record, PolymarketCost())
    except Unusable as refused:
        told["broke"].append("refused: " + " | ".join(
            str(one) for one in refused.problems[:3]))
        return told
    except Exception as broke:                      # noqa: BLE001
        told["broke"].append("{}: {}".format(type(broke).__name__, broke))
        return told
    told["trades"] = len(record.trades)
    from analysis.directory import profile
    told["profile"] = profile.of(record.trades, prediction=True)
    told["from"] = str(min(t.entry_at for t in record.trades).date())
    told["to"] = str(max(t.exit_at for t in record.trades).date())
    told["left_open_share"] = round(
        left_open / opened_volume, 4) if opened_volume else 0.0
    told["left_open_too_much"] = too_much_left_open(left_open, opened_volume)
    if told["left_open_too_much"]:
        told["verdict"], told["stage"] = "not_proven", LEFT_OPEN_STAGE
    elif sheet_passed(sheet):
        told["verdict"], told["stage"] = "proven", "cleared"
    else:
        told["verdict"], told["stage"] = "not_proven", sheet.stage
    told["lines"] = {one.code: one.outcome for one in sheet.findings}
    return told


# --- the watch list: one stretch of one Bettor ------------------------------------


def from_flat(trades: Sequence[Mapping]) -> List[Mapping]:
    """Drop, per outcome token, every trade before the first purchase of it in
    the stretch. A stretch that starts while a position is already held would
    open with a sale, and the pairing would read it as something it was not."""
    held = set()
    out = []
    for one in sorted(trades, key=lambda row: int(row.get("timestamp", 0))):
        token = one.get("token_id")
        if token not in held:
            if str(one.get("side", "")).upper() != "BUY":
                continue
            held.add(token)
        out.append(one)
    return out


def stretch(get: Get) -> Callable:
    """The reader the watch list uses for Polymarket: `(wallet, since_ms,
    until_ms)` to a taken test, or None if the new data is not enough yet.

    The same inspection a run's wallets get, on the stretch of public trades
    since the last test and nothing before it. A stretch with fewer than the
    fewest trades, or that is too big to read, or that the inspection cannot
    read, or in which more than a tenth of what was opened is still open (not
    graded), is not a test: the Trader waits and nothing counts."""
    from analysis.directory.traders import Trouble

    def read(wallet: str, since_ms: int, until_ms: int):
        since, until = since_ms // 1000, until_ms // 1000
        try:
            held = read_wallet(get, wallet, since, until)
        except Exception:                           # noqa: BLE001
            raise Trouble("the venue could not be read")
        if held["too_big"] or held["count"] < plan.FEWEST_FILLS:
            return None
        trades = from_flat(held["trades"])
        if len(trades) < plan.FEWEST_FILLS:
            return None
        try:
            markets = read_markets(get, {row.get("condition_id")
                                         for row in trades
                                         if row.get("condition_id")})
        except Exception:                           # noqa: BLE001
            raise Trouble("the venue could not be read")
        ended = dt.datetime.fromtimestamp(until, dt.timezone.utc)
        told = one_record(trades, held["activity"], markets, ended)
        if told.get("broke") or "stage" not in told:
            return None
        if told["stage"] == LEFT_OPEN_STAGE:
            return None
        days = (dt.date.fromisoformat(told["to"])
                - dt.date.fromisoformat(told["from"])).days
        return {"passed": told["verdict"] == "proven",
                "trades": int(told["trades"]), "days": int(days),
                "told": told, "fills": len(trades),
                "profile": dict(told.get("profile") or {})}
    return read
