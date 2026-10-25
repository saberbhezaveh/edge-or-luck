"""A record's reports, oldest first, with every link checked.

`p6d`. One report says what was true on one day. The thing worth showing a
buyer is the SEQUENCE: that this record has been inspected four times over
fourteen months and what the verdict did. A verdict that went from NOT PASSED
to PASSED as the record grew is the honest shape of somebody who was early
rather than wrong; one that went the other way is worth seeing too, and is
exactly what a seller would rather you did not.

The chain is walked in both directions and every step is checked:

* **backwards** by the `continues` inside each signed payload, so a link
  cannot be added, removed or redirected after the report was issued;
* **forwards** by a file beside the report saying which number grew out of it.
  That file is a HINT and never a proof -- it is not signed, anyone with the
  disk could write one -- so the successor it points at is only shown once its
  own signed payload has been read and found to name this report back.

A report whose signature does not check out is not in the chain at all, and
neither is anything beyond it: a history is only worth as much as its weakest
link, and quietly skipping a bad one would hide exactly the thing a reader
came to see.
"""
from typing import List, Mapping, NamedTuple, Optional

from server.keys import verify
from server.payload import from_payload
from server.store import NotFound, Store

#: A chain longer than this is a loop or a mistake, and either way it is not
#: something to walk until the process runs out of file handles.
MOST = 64


class Issue(NamedTuple):
    """One report in a record's history, as the page prints it."""
    number: str
    issued: str
    verdict: str
    trade_count: int
    last_trade: str
    measured_t: Optional[float]
    bar: Optional[float]
    is_this_one: bool


def _checked(store: Store, number: str) -> Optional[Mapping]:
    try:
        held = store.get(number)
    except NotFound:
        return None
    if not verify(held["public_key"], held["payload"], held["signature"]):
        return None
    return held


def _as_issue(payload: Mapping, here: str) -> Issue:
    return Issue(number=payload["number"], issued=payload["issued"],
                 verdict=from_payload(payload).verdict,
                 trade_count=payload["trade_count"],
                 last_trade=payload["last_trade"],
                 measured_t=payload.get("measured_t"),
                 bar=payload.get("bar"),
                 is_this_one=payload["number"] == here)


def chain(store: Store, number: str) -> List[Issue]:
    """Every report of this record that checks out, oldest first.

    One report with nothing before or after it comes back as a list of one,
    not as an empty list: a history of length one is a history.
    """
    held = _checked(store, number)
    if held is None:
        return []
    here = held["payload"]["number"]

    earlier: List[Mapping] = []
    walking, seen = held["payload"].get("continues"), {here}
    while walking and walking not in seen and len(earlier) < MOST:
        seen.add(walking)
        older = _checked(store, walking)
        if older is None:
            break
        earlier.append(older["payload"])
        walking = older["payload"].get("continues")

    later: List[Mapping] = []
    walking = store.next_after(here)
    while walking and walking not in seen and len(later) < MOST:
        seen.add(walking)
        newer = _checked(store, walking)
        # The hint said this grew out of ours. Its own signed payload has to
        # say so too, or the hint is all there is and that is not enough.
        if newer is None or newer["payload"].get("continues") != (
                later[-1]["number"] if later else here):
            break
        later.append(newer["payload"])
        walking = store.next_after(newer["payload"]["number"])

    ordered = list(reversed(earlier)) + [held["payload"]] + later
    return [_as_issue(payload, here) for payload in ordered]


def latest(history: List[Issue]) -> Optional[Issue]:
    return history[-1] if history else None


__all__ = ["chain", "latest", "Issue", "MOST"]
