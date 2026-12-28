"""Weekly US total gasoline stocks, from EIA's history file.

    python -m analysis.directory.gasoline_data

Keeps `data/econ/gasoline.json`: {"weeks": [["YYYY-MM-DD", thousand barrels], ...]}, oldest first.
The week ending is the Friday in the file's first column. Same reading as `oil_data`.
"""
from __future__ import annotations

import json
import sys
import urllib.request
from pathlib import Path

from . import gasoline_plan as P
from . import oil_data as O

Refused = O.Refused


def fetch(opener=urllib.request.urlopen) -> list:
    req = urllib.request.Request(P.SOURCE, headers={"User-Agent": O.USER_AGENT, "Accept": "*/*"})
    with opener(req, timeout=120) as reply:
        return O.parse_book(reply.read())


def check(weeks: list) -> str:
    d = dict(weeks)
    got, prev = d.get(P.CHECK_WEEK), d.get(P.CHECK_PREVIOUS_WEEK)
    if got is None or prev is None:
        raise Refused("the check weeks are not in the file")
    if abs(got - P.CHECK_FIGURE) > P.CHECK_TOLERANCE or abs((got - prev) - P.CHECK_CHANGE) > P.CHECK_CHANGE_TOLERANCE:
        raise Refused("the check failed: {} {} (EIA said about {}), change {:+d} (EIA said {:+d})".format(
            P.CHECK_WEEK, got, P.CHECK_FIGURE, got - prev, P.CHECK_CHANGE))
    return "{}: {} thousand barrels (EIA said about {}), change {:+d} (EIA said {:+d})".format(
        P.CHECK_WEEK, got, P.CHECK_FIGURE, got - prev, P.CHECK_CHANGE)


def load(path: str = None) -> list:
    return json.loads(Path(path or P.DATA).read_text())["weeks"]


def save(weeks: list, path: str = None) -> None:
    p = Path(path or P.DATA)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps({"weeks": weeks}, separators=(",", ":")))


def main(argv=None) -> int:
    weeks = fetch()
    save(weeks)                                 # kept first, so a failed check can still be looked at
    print("{} weeks, {} to {}, last figure {}".format(len(weeks), weeks[0][0], weeks[-1][0], weeks[-1][1]))
    print(check(weeks))
    return 0


if __name__ == "__main__":
    sys.exit(main())
