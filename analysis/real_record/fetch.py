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
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable, Iterable, List, Mapping, Optional, Tuple

from analysis.real_record import plan

ROOT = Path(__file__).resolve().parents[2]
HERE = ROOT / "data" / "real_record"

INFO = "https://api.hyperliquid.xyz/info"
SOCKET = "wss://api.hyperliquid.xyz/ws"

#: Seconds between info requests. The endpoint is public and free and we are
#: asking it for a favour; this is slower than it has to be on purpose.
PACE = 0.35

#: Attempts per request, and how long to wait after each failure.
TRIES = 5
BACKOFF = (1, 3, 8, 20)

#: A fills page comes back capped; the next page starts after the last fill.
PAGE_SAFETY = 50          # pages, so a bad `time` field cannot loop for ever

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
            sleep: Callable = time.sleep) -> Mapping:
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
                await socket.send(json.dumps(subscription))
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


def fills_of(address: str, since: int, until: int, **how) -> Tuple[List, List[str]]:
    """Every fill in the window, paged, raw. Our shapes come later."""
    out, said, start = [], [], since
    for page in range(PAGE_SAFETY):
        answer, trouble = ask({"type": "userFillsByTime", "user": address,
                               "startTime": start, "endTime": until}, **how)
        said.extend("page {}: {}".format(page, one) for one in trouble)
        if answer is None:
            break
        if not isinstance(answer, list):
            said.append("page {}: expected a list, got {}".format(
                page, type(answer).__name__))
            break
        out.extend(answer)
        if len(answer) == 0:
            break
        times = [one.get("time") for one in answer if isinstance(one, dict)]
        times = [one for one in times if isinstance(one, (int, float))]
        if not times:
            said.append("page {}: no readable time field, so paging stops here "
                        "rather than guessing".format(page))
            break
        ahead = int(max(times)) + 1
        if ahead <= start:
            break
        start = ahead
    else:
        said.append("stopped after {} pages".format(PAGE_SAFETY))
    return out, said


def funding_of(address: str, since: int, until: int, **how) -> Tuple[List, List[str]]:
    answer, said = ask({"type": "userFunding", "user": address,
                        "startTime": since, "endTime": until}, **how)
    if answer is None:
        return [], said
    if not isinstance(answer, list):
        return [], said + ["expected a list, got {}".format(type(answer).__name__)]
    return answer, said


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
        manifest["records"].append({
            "address": address,
            "fills": len(fills),
            "funding": len(funding),
            "sha256": _digest(raw),
            # Kept, never swallowed: a record that came back short because the
            # endpoint refused us is not a record that is short.
            "said": fill_trouble + funding_trouble,
        })
    (into / "manifest.json").write_text(
        json.dumps(manifest, indent=1, sort_keys=True), encoding="utf-8")
    return manifest


def main(argv=None) -> int:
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

    taken = got["addresses"][:plan.ADDRESSES_TAKEN]
    print("taking the first {}, and asking for {} days of each".format(
        len(taken), plan.HISTORY_DAYS))
    manifest = history(taken)
    kept = [one for one in manifest["records"] if one["fills"] >= plan.FEWEST_FILLS]
    print("{} of {} have at least {} fills; {} dropped".format(
        len(kept), len(manifest["records"]), plan.FEWEST_FILLS,
        len(manifest["records"]) - len(kept)))
    print("written to {}".format(HERE))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
