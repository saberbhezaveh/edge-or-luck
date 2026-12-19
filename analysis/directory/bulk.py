"""The whole of Hyperliquid, month by month: counts, never a wallet.

    docs/preregistration-directory-bulk.md   is the plan; `bulk_plan` is its
                                             constants and a test reads both.

A month's fills are copied once from the archive to local disk (nine columns
only), split into buckets by a hash of the address so that no bucket is larger
than memory, and then every wallet is read through the same pipeline the
weekly directory uses. What survives is a set of counts. The one thing that is
kept in memory between two months is a dict of address -> passed, so that the
persistence question can be asked; it is never written anywhere.
"""
import datetime as dt
import hashlib
import itertools
import multiprocessing
import os
import shutil
import time
from collections import Counter
from pathlib import Path
from typing import Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from analysis.directory import bulk_plan as P
from analysis.directory import entries
from analysis.directory.null import wilson
from analysis.real_record import read, study

BUCKETS = 128
PERPETUAL = read.PERPETUAL


# ---------------------------------------------------------------- calendar

def last_complete_month(today: dt.date) -> str:
    first = today.replace(day=1)
    return (first - dt.timedelta(days=1)).strftime("%Y-%m")


def months_through(last: str, first: str = P.FIRST_MONTH) -> List[str]:
    out, year, month = [], int(first[:4]), int(first[5:])
    end = (int(last[:4]), int(last[5:]))
    while (year, month) <= end:
        out.append("{:04d}-{:02d}".format(year, month))
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return out


def previous(month: str) -> str:
    year, number = int(month[:4]), int(month[5:])
    return "{:04d}-{:02d}".format(*((year - 1, 12) if number == 1
                                    else (year, number - 1)))


def days_of(month: str) -> List[dt.date]:
    day = dt.date(int(month[:4]), int(month[5:]), 1)
    out = []
    while day.month == int(month[5:]):
        out.append(day)
        day += dt.timedelta(days=1)
    return out


def is_first_saturday(today: dt.date) -> bool:
    return today.weekday() == 5 and today.day <= 7


def day_url(day: dt.date) -> str:
    return P.DAY_FILE.format(day=day.isoformat())


# ------------------------------------------------------------------- source

def connect(remote: bool = True, memory_limit: str = "6GB"):
    """A DuckDB connection. Remote ones read the archive with the AWS keys in
    the environment (requester pays) and never print them."""
    import duckdb
    con = duckdb.connect()
    con.execute("SET TimeZone='UTC'")
    con.execute("SET memory_limit='{}'".format(memory_limit))
    if remote:
        con.execute("INSTALL httpfs")
        con.execute("LOAD httpfs")
        con.execute("CREATE SECRET (TYPE s3, PROVIDER credential_chain, "
                    "REGION '{}')".format(P.REGION))
        con.execute("SET s3_requester_pays=true")
    return con


def _list(urls: Sequence[str]) -> str:
    return "[" + ", ".join("'{}'".format(u) for u in urls) + "]"


def present(con, days: Sequence[dt.date],
            url: Callable = day_url) -> Tuple[List[str], List[dt.date]]:
    """Which days' files exist: (urls, missing days)."""
    have, missing = [], []
    for day in days:
        try:
            con.execute("SELECT count(*) FROM parquet_metadata('{}')".format(
                url(day))).fetchall()
            have.append(url(day))
        except Exception:                           # noqa: BLE001
            missing.append(day)
    return have, missing


def bytes_to_read(con, urls: Sequence[str]) -> int:
    """What the nine columns weigh, compressed, from the files' footers."""
    cols = ", ".join("'{}'".format(c) for c in P.COLUMNS)
    got = con.execute(
        "SELECT coalesce(sum(total_compressed_size), 0) FROM parquet_metadata("
        "{}) WHERE path_in_schema IN ({})".format(_list(urls), cols)).fetchone()
    return int(got[0])


def _perpetual_sql() -> str:
    return ", ".join("'{}'".format(d) for d in PERPETUAL)


def localise(con, urls: Sequence[str], into: Path) -> int:
    """Copy the month, perpetual fills only, nine columns, split by bucket.
    Returns how many fills were not perpetual trades and were left out."""
    shutil.rmtree(into, ignore_errors=True)
    into.mkdir(parents=True)
    out = con.execute(
        "SELECT count(*) FROM read_parquet({}) WHERE direction NOT IN ({})"
        .format(_list(urls), _perpetual_sql())).fetchone()[0]
    con.execute(
        "COPY (SELECT address, coin, CAST(price AS DOUBLE) AS price, "
        "CAST(size AS DOUBLE) AS size, side, "
        "epoch_ms(CAST(timestamp AS TIMESTAMP)) AS t, direction, "
        "CAST(fee AS DOUBLE) AS fee, "
        "CAST(hash(address) % {n} AS INTEGER) AS b "
        "FROM read_parquet({u}) WHERE direction IN ({d})) "
        "TO '{o}' (FORMAT parquet, PARTITION_BY (b), OVERWRITE_OR_IGNORE true)"
        .format(n=BUCKETS, u=_list(urls), d=_perpetual_sql(), o=into))
    return int(out)


# ----------------------------------------------------------------- one month

def _raw(rows) -> List[dict]:
    """Archive rows -> the API's fill shape, which is what the pipeline reads.
    `side` is buy/sell here and B/A there; `direction` is the API's `dir`."""
    return [{"coin": coin, "dir": direction,
             "side": "B" if side == "buy" else "A", "time": t,
             "px": price, "sz": size, "fee": fee}
            for _address, coin, price, size, side, t, direction, fee in rows]


def judge(raw: Sequence[Mapping]) -> Mapping:
    """One wallet through the pipeline. No funding: this archive has none."""
    return study.one_record({"fills": list(raw), "funding": []})


def _small(told: Mapping) -> Mapping:
    return {"broke": bool(told.get("broke")),
            "verdict": told.get("verdict"), "stage": told.get("stage"),
            "fills": told.get("fills", 0), "trades": told.get("trades", 0),
            "from": told.get("from"), "to": told.get("to")}


def _bucket_job(job):
    """One bucket of one month: every wallet in it, through the pipeline.
    Runs in a worker process with its own connection to the local copy."""
    import duckdb
    folder, judge_one, floor, ceiling = job
    judge_one = judge_one or judge
    con = duckdb.connect()
    rows = con.execute(
        "SELECT address, coin, price, size, side, t, direction, fee "
        "FROM read_parquet('{}/*.parquet') ORDER BY address, t"
        .format(folder)).fetchall()
    seen = below = aside = 0
    small, verdicts = [], {}
    for address, group in itertools.groupby(rows, key=lambda r: r[0]):
        fills = list(group)
        seen += 1
        if len(fills) < floor:
            below += 1
            continue
        if len(fills) > ceiling:
            aside += 1
            continue
        told = _small(judge_one(_raw(fills)))
        small.append(told)
        if not told["broke"]:
            verdicts[address] = told["verdict"] == "proven"
    return seen, below, aside, small, verdicts


def workers_wanted() -> int:
    """Four by default (what the hosted runner has), or BULK_WORKERS."""
    return int(os.environ.get("BULK_WORKERS") or 0) or min(
        4, os.cpu_count() or 1)


def analyse_month(con, month: str, workdir: Path, *, urls: Sequence[str] = None,
                  judge_one: Callable = judge,
                  progress: Callable = lambda line: None,
                  workers: int = None
                  ) -> Tuple[Mapping, Dict[str, bool]]:
    """(counts for the month, {address: passed} for wallets read end to end).
    The dict is for the persistence test and lives in memory only."""
    from analysis.directory import run
    days = days_of(month)
    missing: List[dt.date] = []
    if urls is None:
        urls, missing = present(con, days)
    stats = {"month": month, "days": len(days), "days_missing": len(missing)}
    if missing or not urls:
        stats["status"] = "incomplete"
        return stats, {}
    started = time.monotonic()
    into = Path(workdir) / month
    not_perp = localise(con, urls, into)
    progress("{} copied in {:.0f} s".format(month, time.monotonic() - started))
    folders = [into / "b={}".format(b) for b in range(BUCKETS)
               if (into / "b={}".format(b)).exists()]
    workers = workers or workers_wanted()
    # A function that is not the module's own cannot be sent to a worker, so a
    # test's stand-in runs here, one bucket after another.
    jobs = [(str(f), None if judge_one is judge else judge_one,
             P.FEWEST_FILLS, P.SET_ASIDE_ABOVE) for f in folders]
    seen = below = aside = 0
    small, verdicts = [], {}
    if workers > 1 and judge_one is judge:
        pool = multiprocessing.get_context("spawn").Pool(workers)
        results = pool.imap_unordered(_bucket_job, jobs)
    else:
        pool, results = None, map(_bucket_job, jobs)
    try:
        for number, got in enumerate(results, 1):
            a, b, c, one, held = got
            seen, below, aside = seen + a, below + b, aside + c
            small += one
            verdicts.update(held)
            if number % 4 == 0 or number == len(jobs):
                progress("{} bucket {}/{}: {} wallets so far, {:.0f} min".format(
                    month, number, len(jobs), seen,
                    (time.monotonic() - started) / 60))
    finally:
        if pool is not None:
            pool.close()
            pool.join()
    shutil.rmtree(into, ignore_errors=True)
    read_ok = [one for one in small if not one["broke"]]
    stats.update({
        "status": "counted", "wallets_seen": seen, "below_floor": below,
        "set_aside": aside, "readable": len(small),
        "read_end_to_end": len(read_ok),
        "not_read": len(small) - len(read_ok),
        "not_perpetual_fills": not_perp,
        "verdicts": dict(Counter(one["verdict"] for one in read_ok)),
        "stages": dict(Counter(one["stage"] for one in read_ok)),
        "spread": P.SPREAD, "variants": P.VARIANTS})
    stats.update(run.volume(read_ok))
    return stats, verdicts


# -------------------------------------------------------------- persistence

def persistence(a_n: int, a_k: int, b_n: int, b_k: int) -> Mapping:
    """A: of those who passed in the first month, how many passed in the second
    (a_k of a_n). B: the same for those who did not (b_k of b_n). The sentence
    is chosen by the rule of the document and by nothing else."""
    out = {"passers": a_n, "passers_again": a_k,
           "others": b_n, "others_passed": b_k}
    if a_n < P.FEWEST_PASSERS or b_n == 0:
        out["reading"] = "too_few"
        return out
    a_low, a_high = wilson(a_k, a_n, P.WILSON_Z)
    b_low, b_high = wilson(b_k, b_n, P.WILSON_Z)
    out.update({"a_low": round(a_low, 4), "a_high": round(a_high, 4),
                "b_low": round(b_low, 4), "b_high": round(b_high, 4)})
    if a_low > b_high:
        out["reading"] = "higher"
    elif a_high < b_low:
        out["reading"] = "lower"
    else:
        out["reading"] = "no_difference"
    return out


def pair(first: Mapping[str, bool], second: Mapping[str, bool]) -> Mapping:
    """The persistence counts for two consecutive months."""
    both = [w for w in first if w in second]
    a = [w for w in both if first[w]]
    b = [w for w in both if not first[w]]
    return persistence(len(a), sum(second[w] for w in a),
                       len(b), sum(second[w] for w in b))


def pooled(pairs: Sequence[Mapping]) -> Mapping:
    """Disjoint pairs only (the 1st with the 2nd month, the 3rd with the 4th,
    and so on), so that no wallet-month is used twice."""
    disjoint = list(pairs)[::2]
    return persistence(sum(p["passers"] for p in disjoint),
                       sum(p["passers_again"] for p in disjoint),
                       sum(p["others"] for p in disjoint),
                       sum(p["others_passed"] for p in disjoint))


# ------------------------------------------------------------- the check

def most_recent_week(con, today: dt.date, look_back: int = 10,
                     url: Callable = day_url) -> List[dt.date]:
    """The seven latest days, ending at the latest day the archive holds."""
    for back in range(1, look_back):
        end = today - dt.timedelta(days=back)
        days = [end - dt.timedelta(days=i) for i in range(6, -1, -1)]
        have, missing = present(con, days, url)
        if not missing:
            return days
    return []


def pick_for_check(con, urls: Sequence[str]) -> List[Tuple[str, int]]:
    """The wallets whose SHA-256 comes first in sorted order, among those with
    at most `CHECK_MOST_FILLS` perpetual fills in the week."""
    rows = con.execute(
        "SELECT address, count(*) FROM read_parquet({}) WHERE direction IN ({}) "
        "GROUP BY address HAVING count(*) <= {}".format(
            _list(urls), _perpetual_sql(), P.CHECK_MOST_FILLS)).fetchall()
    rows.sort(key=lambda r: hashlib.sha256(r[0].encode()).hexdigest())
    return [(a, int(n)) for a, n in rows[:P.CHECK_WALLETS]]


def api_count(ask: Callable, address: str, start_ms: int, end_ms: int) -> int:
    """How many own-dex perpetual fills the venue has for the wallet in the
    window, paging until it runs out."""
    total, cursor = 0, start_ms
    while True:
        got = ask({"type": "userFillsByTime", "user": address,
                   "startTime": cursor, "endTime": end_ms}) or []
        for one in got:
            if ":" not in str(one.get("coin", "")) and one.get("dir") in PERPETUAL:
                total += 1
        if len(got) < 2000:
            return total
        cursor = max(int(one["time"]) for one in got) + 1


def source_check(con, ask: Callable, today: dt.date,
                 url: Callable = day_url) -> Mapping:
    """Counts only: how many of the chosen wallets match the venue's own API."""
    week = most_recent_week(con, today, url=url)
    if not week:
        return {"compared": 0, "matched": 0, "status": "no_week"}
    urls, _ = present(con, week, url)
    start = int(dt.datetime.combine(week[0], dt.time(),
                                    dt.timezone.utc).timestamp() * 1000)
    end = int(dt.datetime.combine(week[-1] + dt.timedelta(days=1), dt.time(),
                                  dt.timezone.utc).timestamp() * 1000) - 1
    chosen = pick_for_check(con, urls)
    matched = sum(api_count(ask, a, start, end) == n for a, n in chosen)
    ok = len(chosen) >= P.CHECK_WALLETS and matched >= P.CHECK_MATCH_AT_LEAST
    return {"compared": len(chosen), "matched": matched,
            "week_from": week[0].isoformat(), "week_to": week[-1].isoformat(),
            "status": "agrees" if ok else "disagrees"}


# --------------------------------------------------------------- the result

def check(result: Mapping) -> None:
    """Refuse a result that holds anything shaped like an address."""
    for where, value in entries._walk(result):
        if isinstance(value, str) and entries.ADDRESS.search(value):
            raise entries.Refused("{}: something shaped like an address".format(
                where))


def chunk_of(months: Sequence[str], judge_one: Callable = judge, *,
             con, workdir: Path, urls_for: Callable = None,
             progress: Callable = lambda line: None) -> Mapping:
    """Months one after another, keeping only the previous month's verdicts, so
    that each consecutive pair gets its persistence counts."""
    done, steps, held, before = [], [], {}, None
    for month in months:
        urls = urls_for(month) if urls_for else None
        stats, verdicts = analyse_month(con, month, workdir, urls=urls,
                                        judge_one=judge_one, progress=progress)
        done.append(stats)
        if before is not None and stats.get("status") == "counted" \
                and before.get("status") == "counted":
            steps.append(dict(pair(held, verdicts), first=before["month"],
                              second=month))
        held, before = verdicts, stats
    check({"months": done, "pairs": steps})
    return {"months": done, "pairs": steps}


def chunks_for(months: Sequence[str], size: int = 3) -> List[Mapping]:
    """Runs of `size` months that share their boundary month, so that every
    consecutive pair is covered by exactly one run."""
    out, i = [], 0
    while i < len(months) - 1:
        part = list(months[i:i + size])
        out.append({"first": part[0], "last": part[-1]})
        i += size - 1
    return out


def assemble(parts: Sequence[Mapping], source: Mapping = None) -> Mapping:
    """One result from the runs of months."""
    months: Dict[str, Mapping] = {}
    steps: Dict[str, Mapping] = {}
    for one in parts:
        for stats in one["months"]:
            months[stats["month"]] = stats
        for step in one["pairs"]:
            steps[step["first"]] = step
    ordered = [months[m] for m in sorted(months)]
    pairs = [steps[m] for m in sorted(steps)]
    result = {"source": P.SOURCE, "credit": P.CREDIT, "months": ordered,
              "pairs": pairs, "pooled": pooled(pairs) if pairs else {},
              "spread": P.SPREAD, "variants": P.VARIANTS}
    if source is not None:
        result["source_check"] = dict(source)
    check(result)
    return result
