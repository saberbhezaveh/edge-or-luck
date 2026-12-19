"""Fetch the window the pre-registration fixed, once, and store it raw.

    cd ~/trading-ai && .venv/bin/python -m analysis.real_record.fetch

Two stages, because they happen at different times and fail in different ways.

STAGE ONE waits for `plan.WINDOW_STARTS`, subscribes to the venue's public
trades stream for `plan.COIN`, and writes down the wallet addresses that
appear, in the order they first appear. It runs for ten minutes and cannot be
re-run: the window is a moment in time. So it checkpoints every few seconds --
a crash at minute nine must not cost the first eight.

STAGE TWO asks the public info endpoint for each address's fills and funding
payments over `plan.HISTORY_DAYS`, and stores the answers EXACTLY AS THEY
ARRIVE. Nothing is parsed into our own shapes here (amendment 2 of the
document): the venue's field names for a fill were never established from any
source we could read, so the mapping is a separate step that can be fixed and
re-run against these bytes. Refetching because our reader was wrong would be
re-rolling a window we promised to roll once.

WHAT IS NOT ASKED FOR: balances, positions, identity, anything about any
address beyond the fills and funding in the window the document fixed.

Every failure records the status and the body that caused it. The study
before this one (`analysis/pbc/fetch.py`) threw those away and cost a day,
which is the whole of the argument for the shape of `_post` below.
"""
import datetime as dt
import hashlib
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable, Iterable, List, Mapping, Optional, Sequence, Tuple

from analysis.real_record import plan

ROOT = Path(__file__).resolve().parents[2]
HERE = ROOT / "data" / "real_record"

INFO = "https://api.hyperliquid.xyz/info"
SOCKET = "wss://api.hyperliquid.xyz/ws"

#: Seconds between info requests. The endpoint is public and free and we are
#: asking it for a favour. The first run at 0.35 earned 63 rate-limit
#: refusals across 25 addresses and exhausted every retry on one page, so a
#: record came back short because we were refused rather than because it was
#: short. Slower.
PACE = 1.0

#: Attempts per request, and how long to wait after each failure.
TRIES = 5
BACKOFF = (1, 3, 8, 20)

#: A fills page comes back capped; the next page starts after the last fill.
PAGE_SAFETY = 50          # pages, so a bad `time` field cannot loop for ever

#: Days per slice. The second run walked the whole 180 days in both
#: directions and still came home with 15 days of fills for an active address
#: and no rate-limit refusals to blame -- so the cap is on what the venue will
#: serve for ONE range, not on what it holds. `analysis/pbc/fetch.py` hit the
#: same wall and the same answer: ask for the range in slices, so a cap on one
#: slice cannot hide the slice before it.
SLICE_DAYS = 15

MILLISECONDS = 1000


def _now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def _ms(moment: dt.datetime) -> int:
    return int(moment.timestamp() * MILLISECONDS)


# --- the transport, injectable so that everything but the network is tested -


def _post(url: str, payload: Mapping) -> Tuple[int, str]:
    """One request. Returns the status and the body, never an exception.

    The caller decides what a failure means. What it must never have to do is
    guess what went wrong, which is why the body comes back even when the
    status is a refusal.
    """
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url, data=data, method="POST",
        headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=30) as answer:
            return answer.status, answer.read().decode("utf-8")
    except urllib.error.HTTPError as refused:
        try:
            return refused.code, refused.read().decode("utf-8")
        except Exception:                       # noqa: BLE001
            return refused.code, ""
    except Exception as broke:                  # noqa: BLE001
        return 0, "{}: {}".format(type(broke).__name__, broke)


def ask(payload: Mapping, post: Callable = _post, pace: float = PACE,
        sleep: Callable = time.sleep) -> Tuple[Optional[object], List[str]]:
    """The info endpoint, with its reasons kept. `(answer, what went wrong)`."""
    said = []
    for attempt in range(TRIES):
        status, body = post(INFO, payload)
        if status == 200:
            try:
                return json.loads(body), said
            except ValueError:
                said.append("attempt {}: 200 but not JSON: {!r}".format(
                    attempt + 1, body[:200]))
        else:
            said.append("attempt {}: status {} body {!r}".format(
                attempt + 1, status, body[:200]))
        if attempt < len(BACKOFF):
            sleep(BACKOFF[attempt])
    sleep(pace)
    return None, said


# --- stage one: who traded in the window ---------------------------------


def addresses_from(messages: Iterable[Mapping]) -> List[str]:
    """Distinct wallet addresses, in the order they first appear.

    A trade carries both sides. Both are addresses that traded in the window,
    so both are in; taking only one side would be a choice nobody registered.
    """
    seen, out = set(), []
    for message in messages:
        if message.get("channel") != "trades":
            continue
        for trade in message.get("data") or ():
            for address in trade.get("users") or ():
                address = str(address).strip().lower()
                if address and address not in seen:
                    seen.add(address)
                    out.append(address)
    return out


def collect(stream: Callable, starts: dt.datetime = None,
            minutes: int = None, coin: str = None,
            into: Path = None, now: Callable = _now,
            sleep: Callable = time.sleep, coins: Sequence[str] = None) -> Mapping:
    """Wait for the window, listen through it, write the addresses down.

    `stream(url, subscription, until)` yields parsed messages and stops at
    `until`. It is injected so that everything here except the socket itself
    is tested.
    """
    starts = plan.WINDOW_STARTS if starts is None else starts
    minutes = plan.WINDOW_MINUTES if minutes is None else minutes
    coin = plan.COIN if coin is None else coin
    into = (HERE / "addresses.json") if into is None else Path(into)
    ends = starts + dt.timedelta(minutes=minutes)

    waiting = (starts - now()).total_seconds()
    if waiting > 0:
        sleep(waiting)
    if now() >= ends:
        # The document: a missed window is recorded as missed, never moved.
        return {"ok": False, "missed": True, "window": starts.isoformat(),
                "said": ["the window closed before the stream was opened"]}

    subscription = {"method": "subscribe",
                    "subscription": {"type": "trades", "coin": coin}}
    if coins:
        # Several markets on one connection; one subscription for each.
        coin = ", ".join(coins)
        subscription = [{"method": "subscribe",
                         "subscription": {"type": "trades", "coin": one}}
                        for one in coins]
    seen, out, said = set(), [], []
    into.parent.mkdir(parents=True, exist_ok=True)
    last_written = 0.0

    def keep():
        into.write_text(json.dumps(
            {"window": starts.isoformat(), "minutes": minutes, "coin": coin,
             "addresses": out, "said": said}, indent=1), encoding="utf-8")

    try:
        for message in stream(SOCKET, subscription, ends):
            if message.get("channel") == "__trouble__":
                said.append(str(message.get("said")))
                continue
            for address in addresses_from([message]):
                if address not in seen:
                    seen.add(address)
                    out.append(address)
            # Checkpointed, because this window cannot be run again.
            if time.monotonic() - last_written > 5:
                last_written = time.monotonic()
                keep()
    except Exception as broke:                  # noqa: BLE001
        said.append("the stream stopped: {}: {}".format(
            type(broke).__name__, broke))
    keep()
    return {"ok": bool(out), "missed": False, "window": starts.isoformat(),
            "addresses": out, "said": said}


def _live_stream(url: str, subscription: Mapping, until: dt.datetime):
    """The real socket. Nothing above this line knows it exists."""
    import asyncio

    import websockets

    got = []

    async def listen():
        # Everything is caught and nothing is re-raised. `got` is a window
        # that cannot be run again, and a socket that dies at minute nine
        # must not take the first eight with it -- which is exactly what the
        # first version of this function did, because it let the exception
        # out of `asyncio.run` and the buffer went with it.
        try:
            async with websockets.connect(url, open_timeout=30) as socket:
                for one in (subscription if isinstance(subscription, list)
                            else [subscription]):
                    await socket.send(json.dumps(one))
                while _now() < until:
                    left = (until - _now()).total_seconds()
                    if left <= 0:
                        break
                    try:
                        raw = await asyncio.wait_for(socket.recv(), timeout=left)
                    except asyncio.TimeoutError:
                        break
                    try:
                        got.append(json.loads(raw))
                    except ValueError:
                        continue
        except Exception as broke:              # noqa: BLE001
            got.append({"channel": "__trouble__", "said": "{}: {}".format(
                type(broke).__name__, broke)})

    asyncio.run(listen())
    for message in got:
        yield message


# --- stage two: what those addresses did ---------------------------------


def _key(one) -> str:
    """What makes two records the same record.

    A fill carries `tid`, which is the venue's own unique id. A funding
    payment carries nothing of the kind, so the whole thing is its own key.
    Either way the point is that the two passes below can overlap freely.
    """
    if isinstance(one, dict) and one.get("tid") is not None:
        return "tid:{}".format(one["tid"])
    return json.dumps(one, sort_keys=True, separators=(",", ":"))


def _slices(since: int, until: int, days: int = None):
    """The range, in pieces, newest first so a cut-short run keeps the end."""
    days = SLICE_DAYS if days is None else days
    step = days * 86400 * MILLISECONDS
    end = until
    while end > since:
        start = max(since, end - step)
        yield start, end
        end = start - 1


def _walk_range(kind: str, address: str, since: int, until: int,
                **how) -> Tuple[List, List[str]]:
    """Page a time range in BOTH directions and take the union.

    The first version walked forward from `startTime`, advancing past the last
    record of each page. On real data that returned fifteen days of a
    hundred-and-eighty-day request and then stopped -- and reported a count,
    which read as success. Whether the endpoint answers oldest-first from
    `startTime`, or hands back the most recent slice of the range, or caps the
    total, is not something any source we could read states.

    So this does not model it. It walks forward by `startTime` until a pass
    stops adding anything, then walks backward by `endTime` until the same,
    and unions the two by `_key`. Whichever way the venue answers, one of the
    passes moves; if both stop early, `coverage()` says so instead of a count
    pretending to be an answer.
    """
    found, said = {}, []
    for direction in ("forward", "backward"):
        start, end = since, until
        for page in range(PAGE_SAFETY):
            answer, trouble = ask({"type": kind, "user": address,
                                   "startTime": start, "endTime": end}, **how)
            said.extend("{} page {}: {}".format(direction, page, one)
                        for one in trouble)
            if answer is None:
                break
            if not isinstance(answer, list):
                said.append("{} page {}: expected a list, got {}".format(
                    direction, page, type(answer).__name__))
                break
            for one in answer:
                found.setdefault(_key(one), one)
            if not answer:
                break                    # the range is empty; this pass is done
            times = [one.get("time") for one in answer if isinstance(one, dict)]
            times = [one for one in times if isinstance(one, (int, float))]
            if not times:
                said.append("{} page {}: no readable time field, so this pass "
                            "stops rather than guessing".format(direction, page))
                break
            # A pass ends when its bound stops moving, not when it stops
            # learning: a venue that hands back the newest slice gives the
            # backward pass the SAME page it just gave the forward one, and a
            # "nothing new, stop" rule ended it there -- which is how the
            # first real run came home with fifteen days of a hundred and
            # eighty. The bounds only ever narrow, so this still terminates.
            if direction == "forward":
                ahead = int(max(times)) + 1
                if ahead <= start:
                    break
                start = ahead
            else:
                back = int(min(times)) - 1
                if back >= end:
                    break
                end = back
        else:
            said.append("{}: stopped after {} pages".format(direction, PAGE_SAFETY))
    return list(found.values()), said


def _walk(kind: str, address: str, since: int, until: int,
          **how) -> Tuple[List, List[str]]:
    """The whole range, a slice at a time, so one slice's cap hides nothing."""
    found, said = {}, []
    for start, end in _slices(since, until):
        part, trouble = _walk_range(kind, address, start, end, **how)
        said.extend(trouble)
        for one in part:
            found.setdefault(_key(one), one)
    out = sorted(found.values(),
                 key=lambda one: one.get("time") if isinstance(one, dict) else 0)
    return out, said


def fills_of(address: str, since: int, until: int, **how) -> Tuple[List, List[str]]:
    """Every fill in the window, raw. Our shapes come later."""
    return _walk("userFillsByTime", address, since, until, **how)


def funding_of(address: str, since: int, until: int, **how) -> Tuple[List, List[str]]:
    """Every funding payment in the window.

    This used to be ONE request. The venue caps at 500, and twenty-one of
    twenty-five records came back at exactly 500 -- the oldest 500, ending
    months before the fills we had. In fourteen of them the funding and the
    fills did not overlap at all, so every position would have been unpriced
    and nothing would have said why.
    """
    return _walk("userFunding", address, since, until, **how)


def coverage(records: List, since: int, until: int) -> Mapping:
    """How much of what we asked for we actually got.

    The thing the first run lacked. A count reads as an answer: "15,508 fills"
    looks like a complete history and was fifteen days of a hundred and eighty.
    A span cannot be read that way.
    """
    times = [one.get("time") for one in records if isinstance(one, dict)]
    times = [one for one in times if isinstance(one, (int, float))]
    asked = (until - since) / MILLISECONDS / 86400.0
    if not times:
        return {"count": 0, "days": 0.0, "asked_days": round(asked, 1),
                "covered": 0.0, "first": None, "last": None}
    got = (max(times) - min(times)) / MILLISECONDS / 86400.0
    return {"count": len(records), "days": round(got, 1),
            "asked_days": round(asked, 1),
            "covered": round(got / asked, 3) if asked else 0.0,
            "first": int(min(times)), "last": int(max(times))}


def _digest(thing) -> str:
    return hashlib.sha256(json.dumps(thing, sort_keys=True,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()


def history(addresses: Iterable[str], ends: dt.datetime = None,
            days: int = None, into: Path = None, **how) -> Mapping:
    """Fills and funding for each address, stored raw and hashed."""
    ends = (plan.WINDOW_STARTS if ends is None else ends)
    days = plan.HISTORY_DAYS if days is None else days
    into = (HERE if into is None else Path(into))
    into.mkdir(parents=True, exist_ok=True)
    since, until = _ms(ends - dt.timedelta(days=days)), _ms(ends)

    manifest = {"window": ends.isoformat(), "days": days,
                "from_commit": plan.FROM_COMMIT, "records": []}
    for address in addresses:
        fills, fill_trouble = fills_of(address, since, until, **how)
        funding, funding_trouble = funding_of(address, since, until, **how)
        raw = {"address": address, "since": since, "until": until,
               "fills": fills, "funding": funding}
        (into / "{}.json".format(address)).write_text(
            json.dumps(raw, sort_keys=True), encoding="utf-8")
        on_fills = coverage(fills, since, until)
        on_funding = coverage(funding, since, until)
        manifest["records"].append({
            "address": address,
            "fills": on_fills,
            "funding": on_funding,
            # The question that decides whether this record can be priced at
            # all: a position can only be charged funding it was open for.
            "they_overlap": bool(
                on_fills["first"] is not None and on_funding["first"] is not None
                and on_fills["first"] <= on_funding["last"]
                and on_funding["first"] <= on_fills["last"]),
            "sha256": _digest(raw),
            # Kept, never swallowed: a record that came back short because the
            # endpoint refused us is not a record that is short.
            "said": fill_trouble + funding_trouble,
        })
    (into / "manifest.json").write_text(
        json.dumps(manifest, indent=1, sort_keys=True), encoding="utf-8")
    return manifest


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    if "--history" in argv:
        # Stage two again, on the addresses the window already chose. The
        # selection is not re-run and cannot be: it is read off disk.
        held = json.loads((HERE / "addresses.json").read_text(encoding="utf-8"))
        print("re-asking for the history of the addresses chosen at {}".format(
            held["window"]))
        return _stage_two(held["addresses"])

    print("window: {} for {} minutes on {}".format(
        plan.WINDOW_STARTS.isoformat(), plan.WINDOW_MINUTES, plan.COIN))
    waiting = (plan.WINDOW_STARTS - _now()).total_seconds()
    if waiting > 0:
        print("waiting {:.0f} minutes. Leave this running.".format(waiting / 60))
    got = collect(_live_stream)
    if got.get("missed"):
        print("MISSED: {}".format(" ".join(got["said"])))
        return 2
    print("{} addresses traded in the window".format(len(got["addresses"])))
    for line in got.get("said", ()):
        print("  note:", line)

    return _stage_two(got["addresses"])


def _stage_two(addresses) -> int:
    taken = list(addresses)[:plan.ADDRESSES_TAKEN]
    print("taking the first {}, and asking for {} days of each".format(
        len(taken), plan.HISTORY_DAYS))
    manifest = history(taken)
    kept = [one for one in manifest["records"]
            if one["fills"]["count"] >= plan.FEWEST_FILLS]
    print("{} of {} have at least {} fills; {} dropped".format(
        len(kept), len(manifest["records"]), plan.FEWEST_FILLS,
        len(manifest["records"]) - len(kept)))
    # A count is not coverage, which is the lesson of the first run.
    thin = [one for one in manifest["records"] if one["fills"]["covered"] < 0.9]
    apart = [one for one in manifest["records"] if not one["they_overlap"]]
    print("{} of {} cover less than 90% of the days asked for".format(
        len(thin), len(manifest["records"])))
    print("{} of {} have fills and funding that do not overlap at all".format(
        len(apart), len(manifest["records"])))
    print("written to {}".format(HERE))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
