"""One study of insiders' open-market trades, from the SEC's data sets.

Written in `docs/preregistration-form4-study.md`. Everything but the download
is injectable and tested. NO NAME, ADDRESS, TITLE, TICKER OR COMPANY IS KEPT:
the CIK that groups a person's rows lives in memory and is never written.
"""
import collections
import csv
import datetime as dt
import io
import json
import os
import statistics
import sys
import time
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from typing import Callable, Dict, Iterable, List, Mapping, Optional, Tuple

from analysis.directory import form4_plan as plan
from engine.browser import measure_rows
from engine.mapping import ROUND_TRIP
from engine.pairing import BUY, FIFO, SELL, Fill, pair, too_much_left_open
from engine.record import LIVE

ROOT = Path(__file__).resolve().parents[2]
BASES = (
    "https://www.sec.gov/files/structureddata/data/insider-transactions-data-sets/",
    "https://www.sec.gov/files/datastandardsinnovation/data/insider-transactions-data-sets/",
    "https://www.sec.gov/dera/data/form-345/",
)


def contact(environ: Mapping = None) -> str:
    one = (os.environ if environ is None else environ).get(
        "SEC_USER_AGENT", "").strip()
    if "@" not in one:
        raise SystemExit("SEC_USER_AGENT is not set (it must name a contact)")
    return one


def download(name: str, ua: str, opener: Callable = urllib.request.urlopen,
             sleep: Callable = time.sleep) -> Optional[bytes]:
    for base in BASES:
        request = urllib.request.Request(base + name, headers={"User-Agent": ua})
        try:
            with opener(request, timeout=120) as reply:
                return reply.read()
        except Exception:                           # noqa: BLE001
            sleep(plan.PAUSE_SECONDS)
    return None


def quarters(today: dt.date = None) -> Iterable[Tuple[int, int]]:
    today = today or dt.date.today()
    year, number = today.year, (today.month - 1) // 3 + 1
    for _ in range(plan.QUARTERS + 4):
        yield year, number
        number -= 1
        if number == 0:
            year, number = year - 1, 4


def _table(archive: zipfile.ZipFile, name: str):
    for one in archive.namelist():
        if one.upper().startswith(name):
            with archive.open(one) as raw:
                yield from csv.DictReader(io.TextIOWrapper(raw, "utf-8"),
                                          delimiter="\t")
            return


def day(text: str) -> Optional[dt.date]:
    for form in ("%d-%b-%Y", "%Y-%m-%d", "%m/%d/%Y"):
        try:
            return dt.datetime.strptime(str(text).strip(), form).date()
        except ValueError:
            continue
    return None


def rows_of(data: bytes) -> Iterable[Tuple[str, str, dt.date, str, float, float]]:
    """`(person, key, date, code, shares, price)` for each qualifying row of one
    quarter's file. A person is the first reporting owner of a filing; the key
    is issuer and security title, and is made of nothing that is kept."""
    archive = zipfile.ZipFile(io.BytesIO(data))
    issuer, form = {}, {}
    for row in _table(archive, "SUBMISSION"):
        issuer[row["ACCESSION_NUMBER"]] = row.get("ISSUERCIK", "")
        form[row["ACCESSION_NUMBER"]] = row.get("DOCUMENT_TYPE", "")
    person = {}
    for row in _table(archive, "REPORTINGOWNER"):
        person.setdefault(row["ACCESSION_NUMBER"], row.get("RPTOWNERCIK", ""))
    for row in _table(archive, "NONDERIV_TRANS"):
        a = row["ACCESSION_NUMBER"]
        code = row.get("TRANS_CODE", "")
        if code not in plan.CODES or form.get(a) != plan.FORM or a not in person:
            continue
        try:
            shares = float(row["TRANS_SHARES"])
            price = float(row["TRANS_PRICEPERSHARE"])
        except (TypeError, ValueError, KeyError):
            continue
        when = day(row.get("TRANS_DATE", ""))
        if shares <= 0 or price <= 0 or when is None:
            continue
        yield (person[a], "{}|{}".format(issuer.get(a, ""),
                                         row.get("SECURITY_TITLE", "")),
               when, code, shares, price)


def fills_of(rows: List[Tuple]) -> List[Fill]:
    """One person's rows as fills, purchases before sales on one date."""
    out = []
    for _, key, when, code, shares, price in sorted(
            rows, key=lambda r: (r[2], 0 if r[3] == "P" else 1)):
        at = dt.datetime.combine(when, dt.time(0, 0))
        out.append(Fill(key, at, BUY if code == "P" else SELL, shares, price))
    return out


def trips_of(fills: List[Fill]) -> Tuple[list, float, float]:
    return pair(fills, FIFO)


def judge(fills: List[Fill]) -> Mapping:
    """The directory's inspection of one person. No identity in or out."""
    rows, left_open, opened = pair(fills, FIFO)
    told = {"trips": len(rows)}
    if not rows:
        told["stage"] = "no_round_trip"
        return told
    try:
        measured = measure_rows(rows, LIVE, 1, "us_equity", None, ROUND_TRIP,
                                None, (left_open, opened),
                                spread_cents=plan.SPREAD_CENTS)
    except Exception as broke:                      # noqa: BLE001
        told["stage"] = "could_not_be_read"
        told["why"] = type(broke).__name__
        return told
    sheet = measured.sheet
    told["span_days"] = (max(r["exit_at"] for r in rows)
                         - min(r["entry_at"] for r in rows)).days
    told["left_open_too_much"] = bool(too_much_left_open(left_open, opened))
    told["verdict"], told["stage"] = sheet.verdict, sheet.stage
    return told


def study(read: Callable[[int, int], Optional[bytes]],
          today: dt.date = None, judge_one: Callable = judge) -> Mapping:
    """`read(year, quarter)` gives a quarter's file or None."""
    people: Dict[str, List[Tuple]] = collections.defaultdict(list)
    used = []
    for year, number in quarters(today):
        if len(used) >= plan.QUARTERS:
            break
        data = read(year, number)
        if data is None:
            continue
        used.append("{}q{}".format(year, number))
        for row in rows_of(data):
            people[row[0]].append(row)
        del data
    trips, orphan_sales = {}, 0
    for who, rows in people.items():
        fills = fills_of(rows)
        closed, _, _ = pair(fills, FIFO)
        trips[who] = len(closed)
        bought = sum(r[4] for r in rows if r[3] == "P")
        sold = sum(r[4] for r in rows if r[3] == "S")
        orphan_sales += max(0.0, sold - bought) > 0
    out = {"quarters": used, "persons_with_open_market_fills": len(people),
           "pools": {str(floor): sum(1 for n in trips.values() if n >= floor)
                     for floor in plan.MOST_TRIPS_FLOORS},
           "people_who_sold_more_than_they_bought_on_the_market": orphan_sales}
    population = [who for who, n in trips.items() if n >= plan.FEWEST_TRIPS]
    verdicts, stages, ungraded, counts, spans = (
        collections.Counter(), collections.Counter(), 0, [], [])
    for who in population:
        told = judge_one(fills_of(people[who]))
        counts.append(told["trips"])
        if told.get("span_days") is not None:
            spans.append(told["span_days"])
        if told.get("left_open_too_much"):
            ungraded += 1
            continue
        stages[told.get("stage")] += 1
        if told.get("verdict"):
            verdicts[told["verdict"]] += 1
    out.update({
        "population": len(population), "not_graded_for_open_volume": ungraded,
        "verdicts": dict(verdicts), "stages": dict(stages),
        "trips_median": int(statistics.median(counts)) if counts else 0,
        "span_days_median": int(statistics.median(spans)) if spans else 0})
    return out


def main(argv=None) -> int:
    ua = contact()
    got = study(lambda y, q: download("{}q{}_form345.zip".format(y, q), ua))
    path = ROOT / plan.OUT
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(got, indent=1, sort_keys=True) + "\n",
                    encoding="utf-8")
    print(json.dumps(got, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
