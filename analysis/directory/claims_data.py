"""Weekly initial claims (not seasonally adjusted), summed over the 53 jurisdictions.

    python -m analysis.directory.claims_data

Reads the ETA 539 file of the Department of Labor and keeps `data/econ/claims.json`:
{"weeks": [["YYYY-MM-DD", claims], ...]}, oldest first, only the weeks in which all
53 jurisdictions are present. The week ending is the file's `rptdate`, claims `c3`.
"""
from __future__ import annotations

import csv
import json
import sys
import urllib.request
from pathlib import Path
from typing import Iterable

from . import claims_plan as P


USER_AGENT = "QOIROT research (https://github.com/saberbhezaveh/edge-or-luck)"   # who we are; the site answers it


class Refused(RuntimeError):
    """The file did not come, or is not the file we plan on."""


def parse(lines: Iterable[str]) -> list:
    reader = csv.DictReader(lines)
    if not reader.fieldnames or not {"st", "rptdate", "c3"} <= set(reader.fieldnames):
        raise Refused("the file does not have the columns st, rptdate, c3")
    seen: dict = {}
    total: dict = {}
    for row in reader:
        try:
            value = int(row["c3"])
        except (TypeError, ValueError):
            continue
        week = row["rptdate"]
        seen.setdefault(week, set()).add(row["st"])
        total[week] = total.get(week, 0) + value
    return [[w, total[w]] for w in sorted(total) if len(seen[w]) == P.JURISDICTIONS]


def fetch(opener=urllib.request.urlopen) -> list:
    req = urllib.request.Request(P.SOURCE, headers={"User-Agent": USER_AGENT, "Accept": "text/csv,*/*"})
    with opener(req, timeout=120) as reply:
        text = reply.read().decode("utf-8-sig")
    return parse(text.splitlines())


def check(weeks: list) -> str:
    """The sum against the figure DOL printed for the check week."""
    got = dict(weeks).get(P.CHECK_WEEK)
    if got is None:
        raise Refused("the check week {} is not in the file".format(P.CHECK_WEEK))
    return "{}: {} (DOL advance figure {}, difference {:+.2%})".format(
        P.CHECK_WEEK, got, P.CHECK_FIGURE, got / P.CHECK_FIGURE - 1)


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
