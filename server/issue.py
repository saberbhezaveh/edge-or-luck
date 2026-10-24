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
from dataclasses import dataclass
from typing import Mapping, Optional, Sequence

from engine.browser import measure_rows
from engine.mapping import FILLS, ROUND_TRIP
from engine.render import sheet_html
from server.keys import public_hex, sign
from server.numbers import tracking_number
from server.payload import as_payload

#: The two shapes a submitted record can have, named the way the page names
#: them, because the page is what decides which one it is sending.
KINDS = (ROUND_TRIP, FILLS)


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
          kind: str = ROUND_TRIP, issued: Optional[dt.date] = None,
          number: Optional[str] = None) -> Issued:
    """Measure the record here, number it, sign it. No step is optional.

    `number` and `issued` are arguments only so that a test can hold them
    still. Left alone, the number is sixty random bits and the date is today's.
    """
    if kind not in KINDS:
        raise ValueError(
            "a submitted record is either {} or {}, and this one says "
            "{!r}".format(ROUND_TRIP, FILLS, kind))
    issued = dt.date.today() if issued is None else issued
    number = tracking_number(issued) if number is None else number

    measured = measure_rows(rows, provenance, variants_tried, market,
                            commission, kind)
    payload = as_payload(measured.sheet, number, issued)
    return Issued(number=number, issued=issued, payload=payload,
                  signature=sign(key, payload), public_key=public_hex(key),
                  html=sheet_html(measured.sheet, number, issued))


__all__ = ["issue", "Issued", "KINDS"]
