"""Download the calibration study's records, freeze them, and commit the hashes.

    python -m analysis.pbc.fetch            # every stage, resumable
    python -m analysis.pbc.fetch --stage 3  # one stage

It has to be run on a machine that can reach the venue: neither of the shells
this project is usually worked from can (both refuse polymarket.com at the
proxy). It is resumable at every step -- a file is written under a temporary
name and renamed only when complete -- so it can be stopped and started again.

THE STAGES, in the order the pre-registration fixes:

  1. markets   every market scheduled across September 2025, open or closed,
               from the venue's market list (Gamma), tags included.
  2. frame     every trade, maker rows included, in an eligible market,
               stamped in September 2025. The wallets on them are the sample.
  3. wallets   for each wallet: its trades before the cut; then -- only if it
               bought at least 200 distinct tokens before the cut, a condition
               it cannot meet the inclusion rule without -- its trades after,
               and its splits, merges and conversions.
  4. history   every market any wallet traded in, for its category and how it
               resolved.
  5. freeze    a SHA-256 of every file into docs/pbc-data-manifest.json, and a
               git commit of that manifest. `analysis.pbc.study` will not read
               a record until that commit exists.

Nothing here reads a result. Nothing is dropped here for any reason but the two
written down: a market out by category, and a wallet that fails the
necessary condition. Both are counted in the manifest.
"""
import argparse
import datetime as dt
import gzip
import hashlib
import json
import os
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from analysis.pbc import design

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "pbc"
MANIFEST = ROOT / "docs" / "pbc-data-manifest.json"

GAMMA = "https://gamma-api.polymarket.com"
DATA_API = "https://data-api.polymarket.com"

PAGE = 1000
KEYSET_PAGE = 100              # /markets/keyset caps limit at 100
CONDITIONS_PER_FEED = 20       # the venue's own cap on /v2/trades?condition=
CONDITIONS_PER_GAMMA = 100     # and on /markets?condition_ids=
REQUESTS_PER_SECOND = 20       # under every published limit (150-300 per 10 s)
GAMMA_PER_SECOND = 8           # /markets is 300 per 10 s, and Cloudflare queues
                               # rather than refuses, which times a request out
WORKERS = 8


# --- the network -----------------------------------------------------------

class _Pace:
    """One shared pace for every thread, so the limit is the process's."""

    def __init__(self, per_second):
        self.gap = 1.0 / per_second
        self.lock = threading.Lock()
        self.next = 0.0

    def wait(self):
        with self.lock:
            now = time.monotonic()
            at = max(now, self.next)
            self.next = at + self.gap
        if at > now:
            time.sleep(at - now)


PACE = _Pace(REQUESTS_PER_SECOND)
GAMMA_PACE = _Pace(GAMMA_PER_SECOND)
_session = threading.local()


def _pace_for(url):
    return GAMMA_PACE if url.startswith(GAMMA) else PACE


def get(url, params, tries=8):
    """A GET that waits out 429 and 503, as the venue asks, and fails loudly else."""
    import requests

    if not hasattr(_session, "s"):
        _session.s = requests.Session()
    delay = 2.0
    why = []                   # what each attempt died of, so the last error says
    for attempt in range(tries):
        _pace_for(url).wait()
        try:
            reply = _session.s.get(url, params=params, timeout=60)
        except requests.RequestException as error:
            why.append("{}: {}".format(type(error).__name__, error))
            if attempt == tries - 1:
                break
            time.sleep(delay)
            delay = min(delay * 2, 120)
            continue
        if reply.status_code in (429, 500, 502, 503, 504):
            why.append("{} {}".format(reply.status_code, reply.text[:200].strip()))
            wait = reply.headers.get("Retry-After")
            time.sleep(float(wait) if wait and wait.replace(".", "").isdigit() else delay)
            delay = min(delay * 2, 120)
            continue
        if reply.status_code != 200:
            raise RuntimeError("{} {} -> {}: {}".format(url, params, reply.status_code,
                                                        reply.text[:300]))
        return reply.json()
    raise RuntimeError("{} {} kept failing after {} tries:\n  {}".format(
        url, params, tries, "\n  ".join(why)))


def walk(url, params):
    """Every row of a cursor feed, page by page, with the same filters each time."""
    first = dict(params, limit=PAGE)
    page = get(url, first)
    while True:
        rows = page.get("data") or []
        yield rows
        cursor = (page.get("pagination") or {}).get("next_cursor")
        if not cursor or not rows:
            return
        page = get(url, dict(params, cursor=cursor))


# --- files -------------------------------------------------------------------

def write_lines(path: Path, rows):
    """Atomically: a half-written file is never mistaken for a finished one."""
    path.parent.mkdir(parents=True, exist_ok=True)
    # The temporary name carries this writer's own process and thread, so two
    # writers aiming at the same path never hand each other a half-file -- or
    # rename the same temporary twice, which is a FileNotFoundError, not a
    # corrupt file, and so looks like a bug somewhere else entirely.
    temporary = path.with_name("{}.{}.{}.part".format(path.name, os.getpid(),
                                                      threading.get_ident()))
    with gzip.open(temporary, "wt", encoding="utf-8") as out:
        for row in rows:
            out.write(json.dumps(row, sort_keys=True, separators=(",", ":")))
            out.write("\n")
    os.replace(temporary, path)


def read_lines(path: Path):
    with gzip.open(path, "rt", encoding="utf-8") as handle:
        for line in handle:
            if line.strip():
                yield json.loads(line)


def _say(*parts):
    print(time.strftime("%H:%M:%S"), *parts, flush=True)


# --- stage 1: the markets --------------------------------------------------

def stage_markets():
    path = DATA / "markets_frame.jsonl.gz"
    if path.exists():
        _say("markets: already done")
        return
    for closed in ("true", "false"):
        _walk_market_list(closed)
    seen, rows = set(), []
    for file in sorted((DATA / "markets").glob("*.jsonl.gz")):
        for market in read_lines(file):
            key = market.get("conditionId")
            if key and key not in seen:
                seen.add(key)
                rows.append(market)
    write_lines(path, rows)
    _say("markets: {} distinct markets in the window".format(len(rows)))


MARKET_FILTER = {"include_tag": "true", "end_date_min": "2025-09-01T00:00:00Z"}
AXIS_FLOOR = dt.datetime(2015, 1, 1)                 # before the venue existed
AXIS_CEILING = dt.datetime(2025, 9, 30, 23, 59, 59)  # the frame's last start


def _stamp(when):
    return when.strftime("%Y-%m-%dT%H:%M:%SZ")


def market_slices():
    """The start-date axis, a month at a time.

    Walking the whole axis in one cursor is what the venue dies on: twice, at
    the same market, /markets/keyset answered 500 to the same cursor eight
    times running. It is not a rate limit and not ours to fix. A month never
    walks that deep, and a month that fails can be halved until it does not."""
    edges = [AXIS_FLOOR, dt.datetime(2020, 1, 1)]
    while edges[-1] < dt.datetime(2025, 10, 1):
        year, month = edges[-1].year, edges[-1].month
        edges.append(dt.datetime(year + month // 12, month % 12 + 1, 1))
    return [(edges[i], min(edges[i + 1], AXIS_CEILING))
            for i in range(len(edges) - 1)]


def _walk_market_list(closed):
    where = DATA / "markets"
    where.mkdir(parents=True, exist_ok=True)
    state_path = where / "{}.state.json".format(closed)
    state = (json.loads(state_path.read_text()) if state_path.exists()
             else {"done": [], "pages": 0, "rows": 0, "holes": []})
    finished = set(state["done"])
    for lo, hi in market_slices():
        name = "{}..{}".format(_stamp(lo), _stamp(hi))
        if name in finished:
            continue
        _collect_slice(closed, lo, hi, state, where)
        state["done"].append(name)
        state_path.write_text(json.dumps(state, indent=1, sort_keys=True))
        _say("markets: closed={} {} rows through {}".format(closed, state["rows"],
                                                            _stamp(hi)))


def _collect_slice(closed, lo, hi, state, where):
    """One slice, halved as often as it takes. A slice that still fails at an
    hour wide is written down as a hole -- the manifest carries it, so the
    study's count of what was never read is the venue's, not a silence."""
    try:
        _walk_slice(closed, lo, hi, state, where)
    except RuntimeError as error:
        if hi - lo <= dt.timedelta(hours=1):
            state["holes"].append({"closed": closed, "from": _stamp(lo),
                                   "to": _stamp(hi), "why": str(error)[:300]})
            _say("markets: HOLE {}..{} stayed broken an hour wide".format(
                _stamp(lo), _stamp(hi)))
            return
        middle = lo + (hi - lo) / 2
        _say("markets: {}..{} failed, halving".format(_stamp(lo), _stamp(hi)))
        _collect_slice(closed, lo, middle, state, where)
        _collect_slice(closed, middle, hi, state, where)


def _walk_slice(closed, lo, hi, state, where):
    cursor = None
    while True:
        params = dict(MARKET_FILTER, closed=closed, limit=KEYSET_PAGE,
                      start_date_min=_stamp(lo), start_date_max=_stamp(hi))
        if cursor:
            params["after_cursor"] = cursor
        page = get(GAMMA + "/markets/keyset", params)
        batch = page.get("markets") or []
        if batch:
            write_lines(where / "{}_{:06d}.jsonl.gz".format(closed, state["pages"]),
                        batch)
            state["pages"] += 1
            state["rows"] += len(batch)
        # The venue omits next_cursor on the last page, and refuses an offset
        # past 2000 outright -- which is why this walks a cursor at all.
        cursor = page.get("next_cursor")
        if not cursor or not batch:
            return


def eligible_frame_markets():
    rows = list(read_lines(DATA / "markets_frame.jsonl.gz"))
    keep = [m["conditionId"] for m in rows
            if design.in_frame_window(m) and not design.excluded(m)]
    return sorted(set(keep)), len(rows)


# --- stage 2: who traded in September 2025 -------------------------------

def _frame_batch(index, conditions):
    path = DATA / "frame" / "{:06d}.jsonl.gz".format(index)
    if path.exists():
        return
    start, end = design.epoch(design.FRAME_START), design.epoch(design.FRAME_END)
    kept = []
    for rows in walk(DATA_API + "/v2/trades", {
            "condition": ",".join(conditions), "taker_only": "false",
            "filter_amount": 0}):
        stamps = [int(r["timestamp"]) for r in rows]
        kept.extend(r for r in rows if start <= int(r["timestamp"]) <= end)
        # The feed runs newest first. Stop once a whole page is older than the
        # window -- but only if this page really does run newest first, so a
        # feed that turned out to be oldest-first is walked to the end instead.
        descending = all(a >= b for a, b in zip(stamps, stamps[1:]))
        if stamps and descending and max(stamps) < start:
            break
    write_lines(path, kept)


def stage_frame():
    conditions, _ = eligible_frame_markets()
    batches = [conditions[i:i + CONDITIONS_PER_FEED]
               for i in range(0, len(conditions), CONDITIONS_PER_FEED)]
    _say("frame: {} eligible markets in {} batches".format(len(conditions), len(batches)))
    done = [0]

    def one(item):
        _frame_batch(*item)
        done[0] += 1
        if done[0] % 50 == 0:
            _say("frame: {}/{}".format(done[0], len(batches)))

    with ThreadPoolExecutor(WORKERS) as pool:
        list(pool.map(one, enumerate(batches)))


def frame_wallets():
    wallets = set()
    for path in sorted((DATA / "frame").glob("*.jsonl.gz")):
        for row in read_lines(path):
            wallet = str(row.get("proxy_wallet", "")).lower()
            if wallet:
                wallets.add(wallet)
    return sorted(wallets)


# --- stage 3: each wallet's own history ----------------------------------

def _wallet(wallet):
    path = DATA / "wallets" / "{}.jsonl.gz".format(wallet)
    if path.exists():
        return
    cut = design.epoch(design.CUT)
    out = []
    pre = []
    for rows in walk(DATA_API + "/v2/trades", {
            "user": wallet, "taker_only": "false", "filter_amount": 0,
            "start": 1, "end": cut - 1}):
        pre.extend(rows)
    out.extend({"kind": "pre", "row": r} for r in pre)
    bought = {r.get("token_id") for r in pre if str(r.get("side")).upper() == "BUY"}
    if len(bought) < design.BEFORE_AT_LEAST:
        out.append({"kind": "done", "prescreened_out": True,
                    "distinct_tokens_bought_before": len(bought)})
        write_lines(path, out)
        return
    for rows in walk(DATA_API + "/v2/trades", {
            "user": wallet, "taker_only": "false", "filter_amount": 0,
            "start": cut, "end": design.epoch(design.AFTER_END)}):
        out.extend({"kind": "post", "row": r} for r in rows)
    for rows in walk(DATA_API + "/v2/activity", {
            "user": wallet, "type": ",".join(design.UNPRICED_ACTIVITY),
            "start": 1, "end": design.epoch(design.AFTER_END),
            "sort_direction": "ASC"}):
        out.extend({"kind": "activity", "row": r} for r in rows)
    out.append({"kind": "done", "prescreened_out": False,
                "distinct_tokens_bought_before": len(bought)})
    write_lines(path, out)


def stage_wallets():
    wallets = frame_wallets()
    _say("wallets: {} in the frame".format(len(wallets)))
    done = [0]

    def one(wallet):
        _wallet(wallet)
        done[0] += 1
        if done[0] % 200 == 0:
            _say("wallets: {}/{}".format(done[0], len(wallets)))

    with ThreadPoolExecutor(WORKERS) as pool:
        list(pool.map(one, wallets))


# --- stage 4: every market a wallet touched ------------------------------

def stage_history():
    path = DATA / "markets_history.jsonl.gz"
    if path.exists():
        _say("history: already done")
        return
    wanted = set()
    for file in sorted((DATA / "wallets").glob("*.jsonl.gz")):
        for line in read_lines(file):
            if line["kind"] in ("pre", "post", "activity"):
                key = line["row"].get("condition_id")
                if key:
                    wanted.add(key)
    wanted = sorted(wanted)
    _say("history: {} markets".format(len(wanted)))
    found = {}
    for i in range(0, len(wanted), CONDITIONS_PER_GAMMA):
        chunk = wanted[i:i + CONDITIONS_PER_GAMMA]
        for closed in ("true", "false"):
            page = get(GAMMA + "/markets", {"condition_ids": chunk, "closed": closed,
                                            "include_tag": "true",
                                            "limit": CONDITIONS_PER_GAMMA})
            for market in page or []:
                found.setdefault(market.get("conditionId"), market)
        if (i // CONDITIONS_PER_GAMMA) % 50 == 0:
            _say("history: {}/{}".format(i + len(chunk), len(wanted)))
    write_lines(path, [found[k] for k in sorted(found)])


# --- stage 5: freeze -------------------------------------------------------

def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def build_manifest():
    files = sorted(p for p in DATA.rglob("*.jsonl.gz"))
    if any(p.name.endswith(".part") for p in DATA.rglob("*")):
        raise RuntimeError("a .part file is still there: a stage did not finish")
    hashes = {str(p.relative_to(DATA)): sha256(p) for p in files}
    combined = hashlib.sha256(
        "".join("{} {}\n".format(k, v) for k, v in sorted(hashes.items())).encode()
    ).hexdigest()
    holes = []
    for state in sorted((DATA / "markets").glob("*.state.json")):
        holes.extend(json.loads(state.read_text()).get("holes", []))
    conditions, listed = eligible_frame_markets()
    wallets = frame_wallets()
    screened = 0
    for wallet in wallets:
        lines = list(read_lines(DATA / "wallets" / "{}.jsonl.gz".format(wallet)))
        if lines[-1].get("prescreened_out"):
            screened += 1
    return {
        "study": "pbc",
        "registered_in": "docs/preregistration-calibration.md",
        "frozen_at_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "counts": {
            "markets_listed_across_september_2025": listed,
            "markets_eligible_for_the_frame": len(conditions),
            "wallets_in_the_frame": len(wallets),
            "wallets_failing_the_necessary_condition": screened,
            "market_list_windows_the_venue_never_served": len(holes),
        },
        "holes": holes,
        "combined_sha256": combined,
        "files": hashes,
    }


def stage_freeze(commit=True):
    missing = [w for w in frame_wallets()
               if not (DATA / "wallets" / "{}.jsonl.gz".format(w)).exists()]
    if missing:
        raise RuntimeError("{} wallets have no file yet; run stage 3 to the end"
                           .format(len(missing)))
    manifest = build_manifest()
    MANIFEST.write_text(json.dumps(manifest, indent=1, sort_keys=True) + "\n")
    _say("freeze: {} files, combined {}".format(len(manifest["files"]),
                                                manifest["combined_sha256"][:16]))
    if commit:
        subprocess.run(["git", "add", str(MANIFEST.relative_to(ROOT))], cwd=ROOT, check=True)
        subprocess.run(["git", "commit", "-m",
                        "pbc: the records frozen, hashed and committed before any verdict\n\n"
                        "combined sha256 {}. Written by analysis/pbc/fetch.py; "
                        "analysis/pbc/study.py refuses to run before this commit."
                        .format(manifest["combined_sha256"])],
                       cwd=ROOT, check=True)


def probe():
    """A handful of requests, nothing saved: check the venue still answers in the shapes
    this file expects before committing hours to it. Reads no result."""
    page = get(GAMMA + "/markets/keyset",
               dict(MARKET_FILTER, closed="true", limit=100,
                    start_date_min="2025-09-01T00:00:00Z",
                    start_date_max="2025-09-30T23:59:59Z"))
    markets = page.get("markets") or []
    # Stage 1 walks tens of thousands of rows. If the keyset endpoint quietly
    # ignored the two date filters it would be walking the venue's whole history
    # instead of the frame, so check the rows it hands back actually obey them.
    kept = [m for m in markets
            if (m.get("startDate") or "") <= "2025-09-30T23:59:59Z"
            and (m.get("endDate") or "9") >= "2025-09-01T00:00:00Z"]
    _say("probe: keyset honours the date filters: {}/{}".format(len(kept), len(markets)))
    market = markets[0]
    for key in ("conditionId", "startDate", "endDate", "closedTime", "clobTokenIds",
                "outcomePrices", "tags"):
        _say("probe: market has {:14s} {}".format(key, key in market))
    feed = get(DATA_API + "/v2/trades", {"condition": market["conditionId"],
                                         "taker_only": "false", "limit": 5})
    rows = feed.get("data") or []
    _say("probe: market feed rows", len(rows), "cursor" if (feed.get("pagination") or {})
         .get("next_cursor") else "no cursor")
    if rows:
        stamps = [r["timestamp"] for r in rows]
        _say("probe: newest first" if stamps == sorted(stamps, reverse=True) else
             "probe: NOT newest first -- the frame stage will walk every page")
        wallet = rows[0]["proxy_wallet"]
        mine = get(DATA_API + "/v2/trades", {"user": wallet, "taker_only": "false",
                                             "start": 1, "end": design.epoch(design.CUT) - 1,
                                             "limit": 5})
        _say("probe: wallet feed honours start/end:",
             all(int(r["timestamp"]) < design.epoch(design.CUT) for r in mine.get("data") or []))
        act = get(DATA_API + "/v2/activity", {"user": wallet, "type": "SPLIT,MERGE,CONVERSION",
                                              "start": 1, "limit": 5})
        _say("probe: activity, filtered, answers with",
             sorted({r.get("type") for r in act.get("data") or []}))
        # An empty answer to the filtered ask has two readings: the wallet never
        # split or merged, or the filter's spelling is wrong and every wallet
        # will come back empty. Asking the same wallet with no filter at all
        # separates them -- and prints the venue's own spelling of the types.
        loose = get(DATA_API + "/v2/activity", {"user": wallet, "start": 1, "limit": 100})
        seen = sorted({r.get("type") for r in loose.get("data") or []})
        _say("probe: activity, unfiltered, answers with", seen)
        # If the wallet has no split of its own, the two asks above still agree
        # when the filter is broken. So ask for a type the wallet certainly has,
        # alone and in a comma list, and alongside one of the three we want. A
        # filter that drops rows it should keep, or that a single unknown name
        # empties, would zero stage 3 without saying so.
        if seen:
            have = seen[0]
            one = get(DATA_API + "/v2/activity",
                      {"user": wallet, "type": have, "start": 1, "limit": 100})
            _say("probe: activity, type={}, answers with".format(have),
                 sorted({r.get("type") for r in one.get("data") or []}))
            pair = get(DATA_API + "/v2/activity",
                       {"user": wallet, "type": ",".join(seen), "start": 1, "limit": 100})
            _say("probe: activity, type={}, answers with".format(",".join(seen)),
                 sorted({r.get("type") for r in pair.get("data") or []}))
            mixed = get(DATA_API + "/v2/activity",
                        {"user": wallet, "type": have + ",CONVERSION", "start": 1, "limit": 100})
            _say("probe: activity, type={},CONVERSION, answers with".format(have),
                 sorted({r.get("type") for r in mixed.get("data") or []}))


STAGES = {1: stage_markets, 2: stage_frame, 3: stage_wallets, 4: stage_history,
          5: stage_freeze}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--stage", type=int, choices=sorted(STAGES))
    parser.add_argument("--probe", action="store_true",
                        help="a handful of requests to check the venue's shapes; saves nothing")
    args = parser.parse_args(argv)
    if args.probe:
        return probe()
    for number in ([args.stage] if args.stage else sorted(STAGES)):
        _say("stage", number, STAGES[number].__name__)
        STAGES[number]()


if __name__ == "__main__":
    sys.exit(main())
