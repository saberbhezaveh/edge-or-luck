"""The sheet as data: what is signed, what is kept, and nothing else.

Two rules, and the tests hold both.

ONE: IT IS BUILT FROM THE SHEET AND NEVER FROM THE RECORD. There is no field
here for a trade, a price, a timestamp of a fill or a row of anybody's file,
because the fields are exactly the fields of `engine.sheet.Sheet` -- which is
what the HTML is rendered from. Whatever reaches this payload is something the
submitter was going to show a stranger anyway.

TWO: IT HOLDS STATE AND NEVER CONCLUSIONS. The verdict, the stage, whether the
record is gradeable and how far it is past its bar are all PROPERTIES of the
sheet, derived from the lines. Storing a derived answer would let a stored
verdict disagree with the lines printed under it, and a signature over the pair
would make the disagreement official.

`from_payload` is the proof of the first rule: a payload that re-renders to the
same HTML, byte for byte, is a payload with the whole sheet in it, and a
payload with nothing but the fields below is a payload with nothing else.
"""
import datetime as dt
from typing import Mapping, Optional

from engine.sheet import Finding, Sheet

#: The keys the signature is over, besides the sheet's own.
ISSUE = ("number", "issued")

#: 2 since `p6d`: `continues` and `trades_root`, which are what make a
#: history possible. They are inside the signature, so a link in a chain
#: cannot be added, removed or redirected after the fact.
VERSION = 2


def as_payload(sheet: Sheet, number: str, issued: dt.date,
               trades_root: str, continues: Optional[str] = None) -> Mapping:
    """The signable, storable form. Dates become text; tuples become lists.

    `trades_root` is the hash chain over the trades (`server/continuity.py`):
    sixty-four characters that let a later report prove it is this record
    grown, and that are not a trade. `continues` is the number of the report
    this one grew out of, or nothing.
    """
    return {
        "version": VERSION,
        "number": str(number),
        "issued": issued.isoformat(),
        "trades_root": str(trades_root),
        "continues": str(continues) if continues else None,
        "market": sheet.market,
        "provenance": sheet.provenance,
        "symbol_count": int(sheet.symbol_count),
        "trade_count": int(sheet.trade_count),
        "first_trade": str(sheet.first_trade),
        "last_trade": str(sheet.last_trade),
        "variants_tried": int(sheet.variants_tried),
        "measured_t": sheet.measured_t,
        "bar": sheet.bar,
        "trades_needed": sheet.trades_needed,
        "sensitive": list(sheet.sensitive),
        "notes": [str(note) for note in sheet.notes],
        "findings": [{"code": f.code, "outcome": f.outcome, "says": f.says,
                      "measured": {k: v for k, v in f.measured.items()}}
                     for f in sheet.findings],
    }


def from_payload(payload: Mapping) -> Sheet:
    """Back to a sheet, so the verification page renders rather than retypes."""
    if int(payload.get("version", 0)) != VERSION:
        raise ValueError(
            "this report was written by version {!r} of the format and this "
            "code reads version {}".format(payload.get("version"), VERSION))
    return Sheet(
        market=payload["market"],
        symbol_count=payload["symbol_count"],
        trade_count=payload["trade_count"],
        first_trade=payload["first_trade"],
        last_trade=payload["last_trade"],
        variants_tried=payload["variants_tried"],
        provenance=payload["provenance"],
        findings=[Finding(f["code"], f["outcome"], f["says"], dict(f["measured"]))
                  for f in payload["findings"]],
        measured_t=payload["measured_t"],
        bar=payload["bar"],
        trades_needed=payload["trades_needed"],
        sensitive=tuple(payload["sensitive"]),
        notes=tuple(payload["notes"]),
    )


__all__ = ["as_payload", "from_payload", "VERSION"]
