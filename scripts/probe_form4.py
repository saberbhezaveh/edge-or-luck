"""One look at the SEC's quarterly Insider Transactions Data Sets, to see
whether insiders' open-market purchases and sales can make records the
inspection can read. Run by hand from GitHub (workflow `probe-form4`); stores
nothing. COUNTS ONLY: no name, no address, no company is printed, because this
log is public.

The SEC asks every automated client to say who it is and how to reach it, and
to stay under ten requests a second. The contact comes from the repository
secret SEC_USER_AGENT; the script refuses to run without one.
"""
import collections
import csv
import datetime as dt
import io
import os
import sys
import time
import urllib.error
import urllib.request
import zipfile

QUARTERS = 12                    # three years back from the newest available
BASES = (
    "https://www.sec.gov/files/structureddata/data/insider-transactions-data-sets/",
    "https://www.sec.gov/files/datastandardsinnovation/data/insider-transactions-data-sets/",
    "https://www.sec.gov/dera/data/form-345/",
)
PAUSE = 1.0                      # seconds between requests; the limit is 10 a second


def agent() -> str:
    one = os.environ.get("SEC_USER_AGENT", "").strip()
    if "@" not in one:
        sys.exit("SEC_USER_AGENT is not set (it must name a contact address)")
    return one


def fetch(name: str, ua: str):
    for base in BASES:
        request = urllib.request.Request(base + name, headers={"User-Agent": ua})
        try:
            with urllib.request.urlopen(request, timeout=120) as reply:
                return reply.read(), base
        except urllib.error.HTTPError as refused:
            last = refused.code
        except Exception as broke:               # noqa: BLE001
            last = type(broke).__name__
        time.sleep(PAUSE)
    print("  {}: not found ({})".format(name, last))
    return None, None


def table(archive: zipfile.ZipFile, name: str):
    for one in archive.namelist():
        if one.upper().startswith(name):
            with archive.open(one) as raw:
                yield from csv.DictReader(io.TextIOWrapper(raw, "utf-8"),
                                          delimiter="\t")
            return


def day(text: str):
    for form in ("%d-%b-%Y", "%Y-%m-%d", "%m/%d/%Y"):
        try:
            return dt.datetime.strptime(text.strip(), form).date()
        except ValueError:
            continue
    return None


def quarters():
    today = dt.date.today()
    year, number = today.year, (today.month - 1) // 3 + 1
    for _ in range(QUARTERS + 2):
        yield year, number
        number -= 1
        if number == 0:
            year, number = year - 1, 4


def main():
    ua = agent()
    fills = collections.defaultdict(list)       # (owner, issuer, title) -> rows
    seen = 0
    shape = None
    for year, number in quarters():
        if seen >= QUARTERS:
            break
        name = "{}q{}_form345.zip".format(year, number)
        data, base = fetch(name, ua)
        if data is None:
            continue
        seen += 1
        archive = zipfile.ZipFile(io.BytesIO(data))
        issuer, kind = {}, {}
        for row in table(archive, "SUBMISSION"):
            issuer[row["ACCESSION_NUMBER"]] = row.get("ISSUERCIK", "")
            kind[row["ACCESSION_NUMBER"]] = row.get("DOCUMENT_TYPE", "")
        owner = {}
        for row in table(archive, "REPORTINGOWNER"):
            owner.setdefault(row["ACCESSION_NUMBER"], row.get("RPTOWNERCIK", ""))
        codes = collections.Counter()
        for row in table(archive, "NONDERIV_TRANS"):
            a = row["ACCESSION_NUMBER"]
            code = row.get("TRANS_CODE", "")
            codes[code] += 1
            if code not in ("P", "S") or kind.get(a) not in ("4", "4/A"):
                continue
            try:
                shares = float(row["TRANS_SHARES"])
                price = float(row["TRANS_PRICEPERSHARE"])
            except (TypeError, ValueError):
                continue
            when = day(row.get("TRANS_DATE", ""))
            if shape is None:
                shape = row.get("TRANS_DATE", "")
            if shares <= 0 or price <= 0 or when is None or a not in owner:
                continue
            fills[(owner[a], issuer.get(a, ""), row.get("SECURITY_TITLE", ""))
                  ].append((when, code, shares, price))
        print("  {} (from {}): codes {}".format(
            name, base.split("/")[-3] if base else "?",
            dict(codes.most_common(6))))
        time.sleep(PAUSE)
    print("\nquarters read:", seen, "; example date as written:", shape)

    per_owner = collections.Counter()
    trips = collections.Counter()
    both = set()
    for (who, _, _), rows in fills.items():
        rows.sort()
        per_owner[who] += len(rows)
        lots = collections.deque()
        for when, code, shares, price in rows:
            if code == "P":
                lots.append([shares, price])
                continue
            left = shares
            while left > 0 and lots:
                take = min(left, lots[0][0])
                trips[who] += 1
                both.add(who)
                lots[0][0] -= take
                left -= take
                if lots[0][0] <= 1e-9:
                    lots.popleft()
    print("insiders with any open-market purchase or sale:", len(per_owner))
    for floor in (10, 50, 100, 200):
        print("  with at least {:3d} open-market fills: {}".format(
            floor, sum(1 for n in per_owner.values() if n >= floor)))
    print("insiders with at least one closed round trip (FIFO):", len(both))
    for floor in (10, 25, 50, 100):
        print("  with at least {:3d} closed round trips: {}".format(
            floor, sum(1 for n in trips.values() if n >= floor)))


if __name__ == "__main__":
    main()
