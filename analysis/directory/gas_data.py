"""Weekly US Lower 48 working gas in underground storage, from EIA's history file.

    python -m analysis.directory.gas_data

Keeps `data/econ/gas.json`: {"weeks": [["YYYY-MM-DD", billion cubic feet], ...]}, oldest first.
The week ending is the Friday in the file's first column. Same reading as `oil_data`.
"""
from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

from . import gas_plan as P
from . import oil_data as O

Refused = O.Refused


def fetch(opener=urllib.request.urlopen) -> list:
    problems = []
    for url in P.SOURCES:
        req = urllib.request.Request(url, headers={"User-Agent": O.USER_AGENT, "Accept": "*/*"})
        try:
            with opener(req, timeout=120) as reply:
                return O.parse_book(reply.read())
        except Exception as broke:              # noqa: BLE001 - try the next address, say what happened
            problems.append("{}: {}: {}".format(url, type(broke).__name__, broke))
    raise Refused("; ".join(problems))


def check(weeks: list) -> str:
    d = dict(weeks)
    got, prev = d.get(P.CHECK_WEEK), d.get("2026-12-11")
    if got is None or prev is None:
        raise Refused("the check weeks are not in the file")
    return "{}: {} Bcf (EIA said {}), the week before {} (EIA said {}), change {:+d} (EIA said {:+d})".format(
        P.CHECK_WEEK, got, P.CHECK_FIGURE, prev, P.CHECK_PREVIOUS, got - prev, P.CHECK_FIGURE - P.CHECK_PREVIOUS)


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
