"""Weekly US commercial crude oil stocks (excluding the SPR), from EIA's history file.

    python -m analysis.directory.oil_data

Keeps `data/econ/oil.json`: {"weeks": [["YYYY-MM-DD", thousand barrels], ...]}, oldest first.
The week ending is the Friday in the file's first column.
"""
from __future__ import annotations

import json
import sys
import urllib.request
from datetime import date, timedelta
from pathlib import Path
from typing import Iterable

from . import oil_plan as P

USER_AGENT = "QOIROT research (https://github.com/saberbhezaveh/edge-or-luck)"
EXCEL_EPOCH = date(1899, 12, 30)


class Refused(RuntimeError):
    """The file did not come, or is not the file we plan on."""


def parse_rows(rows: Iterable) -> list:
    """(date serial or date, value) pairs: keep the rows whose first cell is a date and second a number."""
    out = {}
    for first, second in rows:
        if isinstance(first, (int, float)) and not isinstance(first, bool):
            day = EXCEL_EPOCH + timedelta(days=int(first))
        elif isinstance(first, date):
            day = first
        else:
            continue
        if isinstance(second, bool) or not isinstance(second, (int, float)):
            continue
        out[day.isoformat()] = int(round(second))
    weeks = [[k, out[k]] for k in sorted(out)]
    if len(weeks) < 100 or any(date.fromisoformat(k).weekday() != 4 for k, _ in weeks):
        raise Refused("the file is not a weekly series ending on Fridays")
    return weeks


def parse_book(content: bytes) -> list:
    import xlrd
    book = xlrd.open_workbook(file_contents=content)
    names = [n for n in book.sheet_names() if n.lower() == "data 1"]
    sheet = book.sheet_by_name(names[0]) if names else book.sheet_by_index(1)
    return parse_rows((sheet.cell_value(r, 0), sheet.cell_value(r, 1)) for r in range(sheet.nrows))


def fetch(opener=urllib.request.urlopen) -> list:
    req = urllib.request.Request(P.SOURCE, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    with opener(req, timeout=120) as reply:
        return parse_book(reply.read())


def check(weeks: list) -> str:
    got = dict(weeks).get(P.CHECK_WEEK)
    if got is None:
        raise Refused("the check week {} is not in the file".format(P.CHECK_WEEK))
    return "{}: {} thousand barrels (EIA said {}, difference {:+d})".format(
        P.CHECK_WEEK, got, P.CHECK_FIGURE, got - P.CHECK_FIGURE)


def load(path: str = None) -> list:
    return json.loads(Path(path or P.DATA).read_text())["weeks"]


def save(weeks: list, path: str = None) -> None:
    p = Path(path or P.DATA)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"weeks": weeks}, separators=(",", ":")))


def main(argv=None) -> int:
    weeks = fetch()
    save(weeks)
    print("{} weeks, {} to {}, last figure {}".format(len(weeks), weeks[0][0], weeks[-1][0], weeks[-1][1]))
    print(check(weeks))
    return 0


if __name__ == "__main__":
    sys.exit(main())
