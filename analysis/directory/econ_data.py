"""The BLS series, fetched from the public API and kept as a compact copy.

    python -m analysis.directory.econ_data            # the whole history
    python -m analysis.directory.econ_data --recent   # this year and last

A month is kept as ["YYYY-MM", value]. Annual averages (period M13) are left out.
"""
from __future__ import annotations

import json
import sys
import urllib.request
from datetime import date
from pathlib import Path

from . import econ_plan as P


class Refused(RuntimeError):
    """The API did not answer with data."""


def request(series: list, start: int, end: int, opener=urllib.request.urlopen) -> dict:
    body = json.dumps({"seriesid": series, "startyear": str(start), "endyear": str(end)}).encode()
    req = urllib.request.Request(P.API, data=body, headers={"Content-Type": "application/json",
                                                             "User-Agent": "qoirot-forecasts"})
    with opener(req, timeout=60) as reply:
        return json.loads(reply.read().decode("utf-8"))


def parse(answer: dict) -> dict:
    """series id -> list of ["YYYY-MM", value], oldest first."""
    if answer.get("status") != "REQUEST_SUCCEEDED":
        raise Refused("; ".join(answer.get("message") or ["no message"]))
    out = {}
    for s in answer["Results"]["series"]:
        rows = {}
        for d in s["data"]:
            if not d["period"].startswith("M") or d["period"] == "M13":
                continue
            try:
                value = float(d["value"])
            except ValueError:
                continue                    # "-" marks a month with no figure
            rows["{}-{}".format(d["year"], d["period"][1:])] = value
        out[s["seriesID"]] = [[k, rows[k]] for k in sorted(rows)]
    return out


def merge(old: dict, new: dict) -> dict:
    """New values replace old ones of the same month; nothing else is lost."""
    out = {}
    for sid in set(old) | set(new):
        rows = dict(old.get(sid, []))
        rows.update(dict(new.get(sid, [])))
        out[sid] = [[k, rows[k]] for k in sorted(rows)]
    return out


def history(today: date = None, opener=urllib.request.urlopen) -> dict:
    today = today or date.today()
    ids = list(P.SERIES.values())
    out: dict = {}
    year = P.FIRST_YEAR
    while year <= today.year:
        end = min(year + P.CHUNK_YEARS - 1, today.year)
        out = merge(out, parse(request(ids, year, end, opener)))
        year = end + 1
    return out


def recent(today: date = None, opener=urllib.request.urlopen) -> dict:
    today = today or date.today()
    return parse(request(list(P.SERIES.values()), today.year - 1, today.year, opener))


def load(path: str = None) -> dict:
    return json.loads(Path(path or P.DATA).read_text())


def save(data: dict, path: str = None) -> None:
    p = Path(path or P.DATA)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, separators=(",", ":"), sort_keys=True))


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if "--recent" in argv:
        old = load() if Path(P.DATA).exists() else {}
        data = merge(old, recent())
    else:
        data = history()
    save(data)
    for sid, rows in sorted(data.items()):
        print("{}: {} months, {} to {}, last value {}".format(sid, len(rows), rows[0][0], rows[-1][0], rows[-1][1]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
