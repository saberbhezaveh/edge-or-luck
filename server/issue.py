"""Record in, signed and numbered sheet out. The one thing the server does.

What arrives is a RECORD -- rows under the names in `engine.record.COLUMNS`,
or fills under `engine.mapping.FILL_NEEDED` -- and never a result. Nothing a
caller sends is copied into the sheet: the numbers are measured here, by
`engine.browser.measure_rows`, which is the same call the free page in the
reader's own tab makes. A caller who edits their own verdict and posts it is
posting a field this module does not read.

What leaves is the sheet, its number, the signature over it and the public key
that checks it. What is kept is the same thing. The rows are a local variable
and the end of this function is the end of them.
"""
import datetime as dt
from dataclasses import dataclass, replace
from typing import Mapping, Optional, Sequence

from engine.browser import measure_rows
from engine.mapping import FILLS, ROUND_TRIP
from engine.render import sheet_html
from server.continuity import continues as continues_from
from server.continuity import root_of_trades
from server.keys import public_hex, sign
from server.numbers import tracking_number
from server.payload import as_payload

#: The two shapes a submitted record can have, named the way the page names
#: them, because the page is what decides which one it is sending.
KINDS = (ROUND_TRIP, FILLS)

#: Said on the sheet when a renewal was claimed and the trades do not bear it
#: out. It is a note and not a refusal: the record in front of us is a record
#: and gets its report. What it does not get is somebody else's history.
#:
#: Written carefully, because the honest reading is usually a broker and not a
#: person: an exchange restates a fill, a platform starts exporting a
#: commission column it did not export before, and the earlier trades are no
#: longer the same trades. We cannot tell that apart from an edit, and we do
#: not keep a copy to say where they differ, so the sentence says neither.
DID_NOT_CONTINUE = (
    "This was submitted as a continuation of report {}, and it is not shown as "
    "one. The trades that report was issued on are not the beginning of this "
    "record: something in them has changed, been removed, or arrived late. "
    "That is often the broker rather than the submitter -- a restated fill, or "
    "a commission column that appeared in a later export. We keep no copy of "
    "the earlier trades, so we cannot say which it was or where. This report "
    "stands on its own and the earlier one is untouched.")


@dataclass(frozen=True)
class Issued:
    """A report. Everything a caller gets, and everything the store keeps."""
    number: str
    issued: dt.date
    payload: Mapping
    signature: str
    public_key: str
    html: str


def issue(rows: Sequence[Mapping], *, provenance: str, variants_tried: int,
          key, market: str = "cme_futures", commission: Optional[float] = None,
          spread_bps: Optional[float] = None,
          spread_cents: Optional[float] = None,
          kind: str = ROUND_TRIP, issued: Optional[dt.date] = None,
          number: Optional[str] = None,
          previous: Optional[Mapping] = None) -> Issued:
    """Measure the record here, number it, sign it. No step is optional.

    `number` and `issued` are arguments only so that a test can hold them
    still. Left alone, the number is sixty random bits and the date is today's.

    `previous` is an earlier report's payload, when the submitter says this
    one continues it. The claim is CHECKED and not taken: the trades that
    report was issued on have to be the beginning of this record, which
    `server/continuity.py` can test against sixty-four stored characters
    without our ever having kept a trade.
    """
    if kind not in KINDS:
        raise ValueError(
            "a submitted record is either {} or {}, and this one says "
            "{!r}".format(ROUND_TRIP, FILLS, kind))
    issued = dt.date.today() if issued is None else issued
    number = tracking_number(issued) if number is None else number

    measured = measure_rows(rows, provenance, variants_tried, market,
                            commission, kind, spread_bps,
                            spread_cents=spread_cents)
    sheet, trades = measured.sheet, measured.record.trades
    root = root_of_trades(trades)

    carries = None
    if previous is not None:
        if continues_from(trades, previous["trades_root"],
                          previous["trade_count"]):
            carries = previous["number"]
        else:
            sheet = replace(sheet, notes=tuple(sheet.notes)
                            + (DID_NOT_CONTINUE.format(previous["number"]),))

    payload = as_payload(sheet, number, issued, root, carries)
    return Issued(number=number, issued=issued, payload=payload,
                  signature=sign(key, payload), public_key=public_hex(key),
                  html=sheet_html(sheet, number, issued))


__all__ = ["issue", "Issued", "KINDS", "DID_NOT_CONTINUE"]
